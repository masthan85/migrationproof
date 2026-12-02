"""Provider-neutral reasoning interface and bounded Chat Completions transport.

The model proposes data. It never receives executable tool objects or credentials.
"""
from dataclasses import dataclass, field
import json
import math
import os
import time
from typing import Protocol
from urllib.parse import urlparse
from urllib.request import Request, build_opener, HTTPRedirectHandler


class ModelFailure(RuntimeError):
    def __init__(self, message, *, details=None):
        super().__init__(message)
        self.details = details or {}


TOOLS = frozenset({"read", "find", "search", "sql", "patch", "verify", "stop"})
CORRECTABLE_TOOL_RULES = {
    "malformed_json": "Return valid JSON with a single arguments object.",
    "duplicate_argument": "Provide each argument key only once.",
    "missing_required_argument": "Include the required fields for the chosen tool.",
    "incorrect_argument_type": "Match the types in the chosen tool schema.",
    "unexpected_argument": "Use only fields declared in the chosen tool schema.",
    "argument_out_of_bounds": "Use the requested limits and keep inputs short.",
    "invalid_evidence_ids": "Omit evidence_ids or include only IDs from observations.",
}


class ProtocolViolation(ModelFailure):
    """A fixed diagnostic identifier for untrusted model output."""
    def __init__(self, rule, field=None):
        super().__init__(rule)
        self.rule = rule
        self.field = field


def safe_failure_details(error, stage):
    details = {"stage": stage, "error_type": type(error).__name__}
    if isinstance(error, ProtocolViolation):
        details["validation_rule"] = error.rule
        if error.field is not None:
            details["validation_field"] = error.field
    if error.__cause__ is not None:
        details["cause_type"] = type(error.__cause__).__name__
    status = getattr(error, "status_code", getattr(error, "code", None))
    if type(status) is int and 100 <= status <= 599:
        details["http_status"] = status
    allowed_codes = {"INVALID_REQUEST", "UNSUPPORTED_PARAMETER", "MODEL_NOT_FOUND", "INSUFFICIENT_CREDITS",
                     "RELAY_UNAVAILABLE", "RATE_LIMIT", "PROVISIONING", "MODEL_LOADING", "INPUT_TOO_LONG",
                     "RESOURCE_EXHAUSTED", "UPSTREAM_ERROR", "INTERNAL_ERROR", "AUTHENTICATION_ERROR", "unsupported_field",
                     "MODEL_OUTPUT_PARSE_ERROR", "parallel_tool_calls_violated", "invalid_request"}
    code = getattr(error, "code", None)
    if isinstance(code, str) and code in allowed_codes:
        details["provider_code"] = code
    param = getattr(error, "param", None)
    if isinstance(param, str) and param in {"parallel_tool_calls", "tools", "tool_choice", "max_completion_tokens", "model", "messages", "temperature", "top_p", "reasoning_effort"}:
        details["parameter"] = param
    return details


@dataclass(frozen=True)
class Decision:
    action: str
    arguments: dict = field(default_factory=dict)
    evidence_ids: tuple[str, ...] = ()

    @classmethod
    def parse(cls, content):
        value = _argument_object(content)
        if set(value) - {"action", "arguments", "evidence_ids"}:
            raise ProtocolViolation("unexpected_argument")
        if "action" not in value:
            raise ProtocolViolation("missing_required_argument")
        return cls.from_parts(value["action"], value.get("arguments", {}), value.get("evidence_ids", []))

    @classmethod
    def from_parts(cls, action, arguments, evidence):
        if not isinstance(action, str):
            raise ProtocolViolation("incorrect_argument_type")
        if action not in TOOLS:
            raise ProtocolViolation("unsupported_tool")
        if not isinstance(arguments, dict):
            raise ProtocolViolation("incorrect_argument_type")
        if (not isinstance(evidence, list) or len(evidence) > 20
                or any(not isinstance(item, str) or len(item) > 128 for item in evidence)):
            raise ProtocolViolation("invalid_evidence_ids")
        return cls(action, arguments, tuple(evidence))


@dataclass(frozen=True)
class ModelReply:
    decision: Decision
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost: float | None = None
    latency_seconds: float | None = None
    provider_usage: dict = field(default_factory=dict)


class Reasoner(Protocol):
    identity: str

    def decide(self, messages: list[dict], *, max_tokens: int) -> ModelReply: ...


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class ChatModel:
    """Compatible with any explicitly configured Chat Completions JSON endpoint."""

    def __init__(self, endpoint, model, api_key=None, *, timeout=30, opener=None):
        parsed = urlparse(endpoint)
        if (parsed.scheme != "https" and not (
                parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"})):
            raise ValueError("HTTPS or an explicit local endpoint is required")
        if parsed.username or parsed.password or parsed.query or parsed.fragment or not parsed.hostname:
            raise ValueError("Credentials and query strings are forbidden in model URLs")
        if not model or not 0 < timeout <= 180:
            raise ValueError("Invalid model configuration")
        self.endpoint, self.identity, self.timeout = endpoint, model, timeout
        self._key, self._opener = api_key, opener or build_opener(NoRedirect())

    @classmethod
    def from_environment(cls):
        endpoint = os.getenv("MIGRATIONPROOF_MODEL_ENDPOINT")
        model = os.getenv("MIGRATIONPROOF_MODEL")
        if not endpoint or not model:
            raise ModelFailure("reasoning_model_not_configured")
        return cls(endpoint, model, os.getenv("MIGRATIONPROOF_MODEL_API_KEY"), timeout=_configured_timeout())

    def decide(self, messages, *, max_tokens):
        if not 1 <= max_tokens <= 4096:
            raise ValueError("Output token budget exceeded")
        payload = json.dumps({"model": self.identity, "messages": messages,
                              "temperature": 0, "max_tokens": max_tokens}).encode()
        if len(payload) > 160_000:
            raise ModelFailure("model_request_budget_exceeded")
        headers = {"Content-Type": "application/json"}
        if self._key:
            headers["Authorization"] = "Bearer " + self._key
        request = Request(self.endpoint, data=payload, headers=headers, method="POST")
        stage = "request"
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                raw = response.read(65_537)
            stage = "response_validation"
            if len(raw) > 65_536:
                raise ValueError()
            value = json.loads(raw)
            choice = value["choices"][0]
            if choice.get("finish_reason") == "length":
                raise ProtocolViolation("truncated_response")
            if choice.get("finish_reason") == "content_filter":
                raise ProtocolViolation("policy_violation")
            content = choice["message"]["content"]
            stage = "text_decision"
            decision = Decision.parse(content)
            validate_arguments(decision.action, decision.arguments)
            stage = "usage_validation"
            usage = value.get("usage") or {}
            tokens = [usage.get("prompt_tokens"), usage.get("completion_tokens")]
            if any(t is not None and (type(t) is not int or t < 0) for t in tokens):
                raise ValueError()
            cost = usage.get("cost")
            if cost is not None and (type(cost) not in (int, float) or not math.isfinite(cost) or cost < 0):
                raise ValueError()
            return ModelReply(decision, value.get("model") or self.identity, *tokens, cost)
        except Exception as error:
            # Provider exceptions can contain authorization headers or echoed prompts.
            raise ModelFailure("model_request_failed", details=safe_failure_details(error, stage)) from None


def _strict_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ProtocolViolation("duplicate_argument")
        value[key] = item
    return value


def _argument_object(raw):
    if not isinstance(raw, str):
        raise ProtocolViolation("incorrect_argument_type")
    try:
        value = json.loads(raw, object_pairs_hook=_strict_object)
    except (json.JSONDecodeError, RecursionError):
        raise ProtocolViolation("malformed_json") from None
    if not isinstance(value, dict):
        raise ProtocolViolation("incorrect_argument_type")
    return value


def _required_fields(arguments, required, optional=()):
    missing = required - arguments.keys()
    if missing:
        raise ProtocolViolation("missing_required_argument", min(missing))
    if arguments.keys() - required - set(optional):
        raise ProtocolViolation("unexpected_argument")


def validate_arguments(action, arguments):
    """Validate the data contract before the dispatcher checks permissions."""
    if not isinstance(arguments, dict):
        raise ProtocolViolation("incorrect_argument_type")
    required = {"read": {"path"}, "find": {"path", "query"}, "search": {"query"},
                "sql": {"sql"}, "patch": {"edits"}, "verify": set(), "stop": set()}
    optional = {"start_line", "end_line"} if action == "read" else set()
    if action not in required:
        raise ProtocolViolation("unsupported_tool")
    _required_fields(arguments, required[action], optional)
    for key, limit in (("path", 256), ("query", 120 if action == "find" else 8000), ("sql", 8192)):
        if key in arguments:
            if not isinstance(arguments[key], str):
                raise ProtocolViolation("incorrect_argument_type", key)
            if not 0 < len(arguments[key]) <= limit:
                raise ProtocolViolation("argument_out_of_bounds", key)
    if action == "read":
        for key in ("start_line", "end_line"):
            if type(arguments.get(key, 1)) is not int:
                raise ProtocolViolation("incorrect_argument_type", key)
        first = arguments.get("start_line", 1)
        last = arguments.get("end_line", first+99)
        if not 1 <= first <= last <= first+199:
            raise ProtocolViolation("argument_out_of_bounds")
    if action == "patch":
        edits = arguments["edits"]
        if not isinstance(edits, list):
            raise ProtocolViolation("incorrect_argument_type")
        if not 0 < len(edits) <= 8:
            raise ProtocolViolation("argument_out_of_bounds")
        for edit in edits:
            if not isinstance(edit, dict):
                raise ProtocolViolation("incorrect_argument_type")
            _required_fields(edit, {"path", "old", "new"})
            if any(not isinstance(value, str) for value in edit.values()):
                raise ProtocolViolation("incorrect_argument_type")
            if not edit["old"] or len(edit["path"]) > 256 or len(edit["old"])+len(edit["new"]) > 64_000:
                raise ProtocolViolation("argument_out_of_bounds")
    return arguments


def function_tools(actions):
    text = {"type": "string"}
    def bounded(limit):
        return {"type": "string", "minLength": 1, "maxLength": limit}
    path = bounded(256)
    specs = {
        "read": ({"path": path, "start_line": {"type": "integer", "minimum": 1},
                  "end_line": {"type": "integer", "minimum": 1, "description": "At most 200 lines per read."}}, ["path"]),
        "find": ({"path": path, "query": {**bounded(120), "description": "A literal substring, not a regular expression."}}, ["path", "query"]),
        "search": ({"query": bounded(8000)}, ["query"]),
        "sql": ({"sql": bounded(8192)}, ["sql"]),
        "patch": ({"edits": {"type": "array", "minItems": 1, "maxItems": 8,
                    "description": "One edit per file; old and new together at most 64000 characters per edit.",
                    "items": {"type": "object", "properties": {"path": path,
                        "old": {**bounded(64000), "description": "Exact existing text that occurs once in the file."},
                        "new": {"type": "string", "maxLength": 64000}},
                              "required": ["path", "old", "new"], "additionalProperties": False}}}, ["edits"]),
        "verify": ({}, []), "stop": ({}, []),
    }
    tools = []
    for name in sorted(actions):
        properties, required = specs[name]
        properties = {**properties, "evidence_ids": {"type": "array", "maxItems": 20,
            "items": {**text, "maxLength": 128}, "description": "Optional IDs copied from prior observations."}}
        tools.append({"type": "function", "function": {"name": name,
            "description": "Propose a restricted " + name + " action. Host permissions and independent verification remain authoritative.",
            "parameters": {"type": "object", "properties": properties, "required": required,
                           "additionalProperties": False}}})
    return tools


class SIEModel:
    """Superlinked reasoning/function calling, reusing the existing SIE subscription."""
    DEFAULT_MODEL = "zai-org/GLM-5.3-Flash:relay"

    def __init__(self, model=DEFAULT_MODEL, *, client=None, timeout=30, reasoning_effort="auto"):
        if not model or not 0 < timeout <= 180:
            raise ValueError("Invalid reasoning model configuration")
        self.identity, self.timeout = model, timeout
        if reasoning_effort not in {"auto", "provider_default", "low", "high", "max"}:
            raise ValueError("Invalid reasoning effort")
        if reasoning_effort not in {"auto", "provider_default"}:
            raise ModelFailure("sie_gateway_reasoning_effort_unsupported_use_provider_default")
        self.reasoning_effort = None
        self.settings = {"provider": "sie", "reasoning_effort": self.reasoning_effort or "provider_default",
                         "request_timeout_seconds": timeout}
        self.actions = set(TOOLS)
        if client is None:
            if not os.getenv("SIE_API_KEY"):
                raise ModelFailure("reasoning_sie_key_unavailable")
            from sie_sdk import SIEClient
            try:
                client = SIEClient(api_key=os.environ["SIE_API_KEY"],
                    base_url=os.getenv("SIE_BASE_URL", "https://api.superlinked.com"), timeout_s=timeout)
            except Exception:
                raise ModelFailure("reasoning_sie_client_unavailable") from None
        self.client = client

    def set_capabilities(self, actions):
        if not set(actions) <= TOOLS:
            raise ValueError("Invalid model capabilities")
        self.actions = set(actions)

    def decide(self, messages, *, max_tokens):
        if not 1 <= max_tokens <= 4096 or len(json.dumps(messages)) > 160_000:
            raise ModelFailure("model_request_budget_exceeded")
        prepared = [dict(message) for message in messages]
        instruction = ("\nNative function tools take precedence over the JSON text format: call exactly one "
                       "allowed function per response. These are proposals, never direct executions. "
                       "Do not call parallel tools. Take one small action consistent with the current "
                       "task phase and observed evidence. Once source inspection is complete, propose a "
                       "patch when ready rather than repeating investigation. For text-only fallback "
                       "use the JSON decision schema.")
        if prepared and prepared[0].get("role") == "system":
            prepared[0]["content"] += instruction
        else:
            prepared.insert(0, {"role": "system", "content": instruction})
        start = time.perf_counter()
        stage = "request"
        finish_reason = None
        message = None
        result = None
        safe_tool = None
        extra = {"temperature": 0, "top_p": 1}
        try:
            result = self.client.chat_completions(self.identity, prepared,
                max_completion_tokens=max_tokens, extra_body=extra,
                tools=function_tools(self.actions), tool_choice="auto", parallel_tool_calls=False,
                provision_timeout_s=self.timeout, read_timeout_s=self.timeout, max_oom_retries=0)
            stage = "response_choices"
            choices = result.get("choices") if isinstance(result, dict) else None
            if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
                raise ProtocolViolation("provider_response_schema")
            choice = result["choices"][0]
            finish_reason = choice.get("finish_reason")
            message = choice.get("message")
            if finish_reason == "length":
                raise ProtocolViolation("truncated_response")
            if finish_reason == "content_filter":
                raise ProtocolViolation("policy_violation")
            if not isinstance(message, dict):
                raise ProtocolViolation("provider_response_schema")
            stage = "tool_call_validation"
            calls = message.get("tool_calls")
            if calls is not None and not isinstance(calls, list):
                raise ProtocolViolation("provider_response_schema")
            if calls:
                if len(calls) != 1:
                    raise ProtocolViolation("policy_violation")
                if not isinstance(calls[0], dict) or calls[0].get("type") != "function":
                    raise ProtocolViolation("provider_response_schema")
                function = calls[0].get("function")
                if not isinstance(function, dict) or not isinstance(function.get("name"), str):
                    raise ProtocolViolation("provider_response_schema")
                action, raw = function["name"], function.get("arguments")
                if not isinstance(raw, str):
                    raise ProtocolViolation("provider_response_schema")
                if action not in TOOLS:
                    raise ProtocolViolation("unsupported_tool")
                safe_tool = action
                if action not in self.actions:
                    raise ProtocolViolation("policy_violation")
                stage = "tool_arguments"
                if len(raw) > 65_536:
                    raise ProtocolViolation("argument_out_of_bounds")
                args = _argument_object(raw)
                evidence = args.pop("evidence_ids", [])
                validate_arguments(action, args)
                decision = Decision.from_parts(action, args, evidence)
            else:
                if finish_reason == "tool_calls":
                    raise ProtocolViolation("provider_response_schema")
                stage = "text_decision"
                content = message.get("content")
                if not isinstance(content, str) or len(content) > 65_536:
                    raise ProtocolViolation("provider_response_schema")
                decision = Decision.parse(content)
                safe_tool = decision.action
                if decision.action not in self.actions:
                    raise ProtocolViolation("policy_violation")
                validate_arguments(decision.action, decision.arguments)
            stage = "usage_validation"
            usage = result.get("usage") or {}
            tokens = [usage.get("prompt_tokens"), usage.get("completion_tokens")]
            if any(t is not None and (type(t) is not int or t < 0) for t in tokens):
                raise ValueError()
            from .sie import Retrieval
            provider_usage = Retrieval._reported_usage(result)
            model = result.get("model") or self.identity
            if not isinstance(model, str) or len(model) > 256:
                raise ValueError()
            return ModelReply(decision, model, *tokens, latency_seconds=time.perf_counter()-start,
                              provider_usage=provider_usage)
        except Exception as error:
            details = safe_failure_details(error, stage)
            if isinstance(error, ProtocolViolation) and safe_tool is not None:
                details["tool"] = safe_tool
            details["reasoning_effort"] = self.reasoning_effort or "provider_default"
            details["request_timeout_seconds"] = self.timeout
            if isinstance(finish_reason, str) and finish_reason in {"length", "content_filter", "stop", "tool_calls"}:
                details["finish_reason"] = finish_reason
            if isinstance(message, dict):
                content = message.get("content")
                calls = message.get("tool_calls")
                details["content_type"] = type(content).__name__
                details["content_chars"] = len(content) if isinstance(content, str) else 0
                details["tool_call_count"] = len(calls) if isinstance(calls, list) else 0
                reasoning = message.get("reasoning_content")
                details["reasoning_chars"] = len(reasoning) if isinstance(reasoning, str) else 0
            if isinstance(result, dict):
                from .sie import Retrieval
                try:
                    details["reported_usage"] = Retrieval._reported_usage(result)
                except (TypeError, ValueError, AttributeError):
                    details["reported_usage"] = {}
            raise ModelFailure("sie_reasoning_request_failed", details=details) from None


def _configured_timeout():
    try:
        timeout = float(os.getenv("MIGRATIONPROOF_MODEL_TIMEOUT_SECONDS", "30"))
    except ValueError:
        raise ModelFailure("model_timeout_must_be_between_0_and_180_seconds") from None
    if not 0 < timeout <= 180:
        raise ModelFailure("model_timeout_must_be_between_0_and_180_seconds")
    return timeout


def configured_reasoner():
    provider = os.getenv("MIGRATIONPROOF_REASONING_PROVIDER", "sie")
    if provider == "sie":
        return SIEModel(os.getenv("MIGRATIONPROOF_MODEL") or SIEModel.DEFAULT_MODEL, timeout=_configured_timeout(),
                        reasoning_effort=os.getenv("MIGRATIONPROOF_REASONING_EFFORT") or "auto")
    if provider == "chat":
        return ChatModel.from_environment()
    raise ModelFailure("unsupported_reasoning_provider")
