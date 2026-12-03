"""Provider-neutral reasoning interface and bounded Chat Completions transport.

The model proposes data. It never receives executable tool objects or credentials.
"""
from dataclasses import dataclass, field
import json
import math
import os
import re
import time
from typing import Protocol
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import Request, build_opener, HTTPRedirectHandler

# A thinking model may spend minutes and tens of thousands of private tokens before its tool call.
MAX_MODEL_TIMEOUT_SECONDS = 600
MAX_SIE_REQUEST_TOKENS = 32768


class ModelFailure(RuntimeError):
    def __init__(self, message, *, details=None):
        super().__init__(message)
        self.details = details or {}


TOOL_NAMES = frozenset({"read", "find", "search", "sql", "patch", "verify", "stop"})
_ARGUMENT_NAMES = ("path", "query", "sql", "start_line", "end_line", "evidence_ids", "edits", "old", "new")
_RULES = {
    "malformed_json": "Return a single valid JSON object.",
    "duplicate_argument": "Use each argument name only once.",
    "unsupported_tool": "Choose a tool allowed for this step.",
    "no_tool_call": "Respond with exactly one call to one of the provided tools.",
    "missing_required_argument": "Include every required argument in the tool schema.",
    "unexpected_argument": "Use only the exact argument names in the tool schema.",
    "incorrect_argument_type": "Match the argument types in the tool schema.",
    "read_window_out_of_bounds": "Use integer line numbers starting at 1 and read at most 200 lines.",
    "path_length_out_of_bounds": "Use a path of 1 to 256 characters.",
    "find_query_length_out_of_bounds": "Use a literal find query of 1 to 120 characters.",
    "search_query_length_out_of_bounds": "Use a search query of 1 to 8000 characters.",
    "sql_length_out_of_bounds": "Use SQL of 1 to 8192 characters.",
    "invalid_evidence_ids": "Provide evidence_ids as a list of at most 20 strings of at most 128 characters each.",
    "malformed_edits": "Provide 1 to 8 edits with string path, old and new fields; old must be nonempty, path at most 256 characters, and old plus new at most 64000.",
    "arguments_too_large": "Keep serialized arguments to at most 65536 characters.",
}


def _argument_shape(value, *, name=None, depth=0):
    shape = {"type": type(value).__name__}
    if isinstance(value, str):
        shape["length"] = len(value)
    elif type(value) is int and name in {"start_line", "end_line"}:
        shape["line"] = value
    elif isinstance(value, dict) and depth < 3:
        shape["fields"] = {key: _argument_shape(value[key], name=key, depth=depth+1)
                           for key in _ARGUMENT_NAMES if key in value}
        shape["unrecognized_field_count"] = len(value) - len(shape["fields"])
    elif isinstance(value, list):
        shape["length"] = len(value)
        if depth < 3:
            shape["items"] = [_argument_shape(item, depth=depth+1) for item in value[:20]]
    return shape


class InvalidToolArguments(ModelFailure):
    """A rejected proposal carrying only fixed labels and redacted argument metadata."""
    def __init__(self, action, reason, arguments=None):
        self.action = action if isinstance(action, str) and action in TOOL_NAMES else "unknown_tool"
        self.reason = reason
        self.rule = _RULES[reason]
        self.shape = _argument_shape(arguments)
        self.field = _invalid_field(self.action, reason, arguments)
        super().__init__(reason)


def _invalid_field(action, reason, arguments):
    if not isinstance(arguments, dict):
        return None
    bounded_fields = {"path_length_out_of_bounds": "path", "find_query_length_out_of_bounds": "query",
                      "search_query_length_out_of_bounds": "query", "sql_length_out_of_bounds": "sql"}
    if reason in bounded_fields:
        return bounded_fields[reason]
    required = {"read": ("path",), "find": ("path", "query"), "search": ("query",),
                "sql": ("sql",), "patch": ("edits",), "verify": (), "stop": ()}
    if reason == "missing_required_argument":
        return next((name for name in required.get(action, ()) if name not in arguments), None)
    if reason == "incorrect_argument_type":
        for name in ("path", "query", "sql"):
            if name in arguments and not isinstance(arguments[name], str):
                return name
        for name in ("start_line", "end_line"):
            if name in arguments and type(arguments[name]) is not int:
                return name
        if "edits" in arguments and not isinstance(arguments["edits"], list):
            return "edits"
        if "evidence_ids" in arguments and not isinstance(arguments["evidence_ids"], list):
            return "evidence_ids"
    return None


class ProtocolViolation(ModelFailure):
    """A fixed diagnostic for malformed provider responses or policy violations."""

    def __init__(self, reason, field=None):
        super().__init__(reason)
        self.reason = reason
        self.field = field if field in _ARGUMENT_NAMES else None


def safe_failure_details(error, stage):
    details = {"stage": stage, "error_type": type(error).__name__}
    if isinstance(error, InvalidToolArguments):
        details.update(action=error.action, reason=error.reason, validation_rule=error.reason,
                       rule=error.rule, argument_shape=error.shape)
        if error.field is not None:
            details["validation_field"] = error.field
    elif isinstance(error, ProtocolViolation):
        details["validation_rule"] = error.reason
        if error.field is not None:
            details["validation_field"] = error.field
    if error.__cause__ is not None:
        details["cause_type"] = type(error.__cause__).__name__
    status = getattr(error, "status_code", getattr(error, "code", None))
    if type(status) is int and 100 <= status <= 599:
        details["http_status"] = status
    allowed_codes = {"INVALID_REQUEST", "UNSUPPORTED_PARAMETER", "MODEL_NOT_FOUND", "INSUFFICIENT_CREDITS",
                     "RELAY_UNAVAILABLE", "RATE_LIMIT", "PROVISIONING", "MODEL_LOADING", "INPUT_TOO_LONG",
                     "RESOURCE_EXHAUSTED", "UPSTREAM_ERROR", "INTERNAL_ERROR", "AUTHENTICATION_ERROR", "unsupported_field"}
    code = getattr(error, "code", None)
    if isinstance(code, str) and code in allowed_codes:
        details["provider_code"] = code
    param = getattr(error, "param", None)
    if isinstance(param, str) and param in {"parallel_tool_calls", "tools", "tool_choice", "max_completion_tokens", "model", "messages", "temperature", "top_p", "reasoning_effort"}:
        details["parameter"] = param
    # urllib's HTTPError keeps the provider response body on the exception. Extract
    # only stable labels and request IDs; never copy its free-form message, which
    # could echo a prompt, argument, or credential.
    if isinstance(error, HTTPError):
        try:
            body = json.loads(error.read(16_385))
        except (OSError, ValueError, TypeError):
            body = None
        if isinstance(body, dict):
            provider_error = body.get("error")
            if isinstance(provider_error, dict):
                provider_type = provider_error.get("type")
                allowed_types = {"invalid_request_error", "authentication_error", "permission_error",
                                 "not_found_error", "request_too_large", "rate_limit_error",
                                 "api_error", "overloaded_error"}
                if isinstance(provider_type, str) and provider_type in allowed_types:
                    details["provider_error_type"] = provider_type
                provider_param = provider_error.get("param")
                if isinstance(provider_param, str) and re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_.]{0,63}", provider_param):
                    details["provider_parameter"] = provider_param
                message = provider_error.get("message")
                if isinstance(message, str):
                    field = re.search(r"\b(max_tokens|model|messages(?:\.\d+)?(?:\.content(?:\.\d+)?)?|system|tools(?:\.\d+)?(?:\.(?:name|description|input_schema))?|tool_choice|thinking|output_config)\b", message)
                    if field:
                        details["rejected_field"] = field.group(1)
                    if re.search(r"credit balance is too low", message, re.IGNORECASE):
                        details["provider_error_reason"] = "credit_balance_too_low"
            request_id = body.get("request_id")
            if isinstance(request_id, str) and re.fullmatch(r"req_[A-Za-z0-9_-]{6,80}", request_id):
                details["provider_request_id"] = request_id
        headers = getattr(error, "headers", None)
        header_request_id = headers.get("request-id") if headers is not None else None
        if ("provider_request_id" not in details and isinstance(header_request_id, str)
                and re.fullmatch(r"req_[A-Za-z0-9_-]{6,80}", header_request_id)):
            details["provider_request_id"] = header_request_id
    return details


@dataclass(frozen=True)
class Decision:
    action: str
    arguments: dict = field(default_factory=dict)
    evidence_ids: tuple[str, ...] = ()

    @classmethod
    def parse(cls, content):
        value = _argument_object(content)
        action, arguments = value.get("action"), value.get("arguments", {})
        if "action" not in value:
            raise InvalidToolArguments(action, "missing_required_argument", arguments)
        if value.keys() - {"action", "arguments", "evidence_ids"}:
            raise InvalidToolArguments(action, "unexpected_argument", value)
        return cls.from_arguments(action, arguments, value.get("evidence_ids", []))

    @classmethod
    def from_arguments(cls, action, arguments, evidence):
        if not isinstance(action, str) or action not in TOOL_NAMES:
            raise InvalidToolArguments(action, "unsupported_tool", arguments)
        if not isinstance(arguments, dict):
            raise InvalidToolArguments(action, "incorrect_argument_type", arguments)
        if not isinstance(evidence, list) or len(evidence) > 20 or any(
                not isinstance(item, str) or len(item) > 128 for item in evidence):
            raise InvalidToolArguments(action, "invalid_evidence_ids", {**arguments, "evidence_ids": evidence})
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
        if not model or not 0 < timeout <= MAX_MODEL_TIMEOUT_SECONDS:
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
        value = None
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                raw = response.read(65_537)
            stage = "response_validation"
            if len(raw) > 65_536:
                raise ValueError()
            value = json.loads(raw)
            content = value["choices"][0]["message"]["content"]
            stage = "tool_arguments"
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
        except InvalidToolArguments as error:
            error.details = safe_failure_details(error, stage)
            error.details["reported_usage"] = _reported_usage(value)
            raise
        except ProtocolViolation as error:
            raise ModelFailure("model_request_failed", details=safe_failure_details(error, stage)) from None
        except Exception as error:
            # Provider exceptions can contain authorization headers or echoed prompts.
            raise ModelFailure("model_request_failed", details=safe_failure_details(error, stage)) from None


class AnthropicModel:
    """Native Claude Messages API tools, normalized to the provider-neutral Decision."""
    DEFAULT_MODEL = "claude-sonnet-5-5"
    ENDPOINT = "https://api.anthropic.com/v1/messages"
    API_VERSION = "2023-06-01"
    REQUEST_MAX_TOKENS = 16_000
    INPUT_USD_PER_MILLION = 2.0
    OUTPUT_USD_PER_MILLION = 10.0

    def __init__(self, model=DEFAULT_MODEL, api_key=None, *, timeout=30, opener=None):
        if not model or not 0 < timeout <= MAX_MODEL_TIMEOUT_SECONDS:
            raise ValueError("Invalid Anthropic model configuration")
        key = api_key if api_key is not None else os.getenv("ANTHROPIC_API_KEY")
        if not key:
            raise ModelFailure("anthropic_api_key_unavailable")
        self.identity, self.timeout, self._key = model, timeout, key
        self._opener = opener or build_opener(NoRedirect())
        self.actions = set(TOOL_NAMES)
        self.settings = {"provider": "anthropic", "request_timeout_seconds": timeout,
                         "request_max_tokens": self.REQUEST_MAX_TOKENS}

    def set_capabilities(self, actions):
        if not set(actions) <= TOOL_NAMES:
            raise ValueError("Invalid model capabilities")
        self.actions = set(actions)

    @classmethod
    def from_environment(cls):
        model = os.getenv("MIGRATIONPROOF_ANTHROPIC_MODEL", cls.DEFAULT_MODEL)
        return cls(model, timeout=_configured_timeout())

    @staticmethod
    def _messages(messages):
        system, turns = [], []
        for message in messages:
            role, content = message.get("role"), message.get("content")
            if not isinstance(content, str) or role not in {"system", "user", "assistant"}:
                raise ProtocolViolation("provider_request_schema")
            if role == "system":
                system.append(content)
            elif turns and turns[-1]["role"] == role:
                turns[-1]["content"] += "\n\n" + content
            else:
                turns.append({"role": role, "content": content})
        if not turns:
            raise ProtocolViolation("provider_request_schema")
        return "\n\n".join(system), turns

    @staticmethod
    def _tools(actions):
        converted = []
        for item in function_tools(actions):
            function = item["function"]
            converted.append({"name": function["name"], "description": function["description"],
                              "input_schema": function["parameters"]})
        return converted

    @classmethod
    def _reported_usage(cls, result, identity):
        if not isinstance(result, dict):
            return {}
        usage = result.get("usage") or {}
        input_tokens, output_tokens = usage.get("input_tokens"), usage.get("output_tokens")
        if any(token is not None and (type(token) is not int or token < 0)
               for token in (input_tokens, output_tokens)):
            return {}
        provider_model = result.get("model", identity)
        if not isinstance(provider_model, str) or len(provider_model) > 256:
            provider_model = identity
        output = {"provider": "anthropic", "cost_currency": "USD", "model_id": provider_model,
                  "cost_basis": "published_list_rate_estimate"}
        if input_tokens is not None:
            output["input_tokens"] = input_tokens
        if output_tokens is not None:
            output["output_tokens"] = output_tokens
        if input_tokens is not None and output_tokens is not None:
            output["cost_usd"] = (input_tokens*cls.INPUT_USD_PER_MILLION +
                                  output_tokens*cls.OUTPUT_USD_PER_MILLION) / 1_000_000
        return output

    def decide(self, messages, *, max_tokens):
        if not 1 <= max_tokens <= 4096 or len(json.dumps(messages)) > 160_000:
            raise ModelFailure("model_request_budget_exceeded")
        system, turns = self._messages(messages)
        payload = {"model": self.identity, "max_tokens": max(self.REQUEST_MAX_TOKENS, max_tokens),
                   "messages": turns, "tools": self._tools(self.actions),
                   "tool_choice": {"type": "auto", "disable_parallel_tool_use": True}}
        if system:
            payload["system"] = system
        raw_payload = json.dumps(payload, ensure_ascii=True).encode("utf-8")
        if len(raw_payload) > 160_000:
            raise ModelFailure("model_request_budget_exceeded")
        request = Request(self.ENDPOINT, data=raw_payload, method="POST", headers={
            "Content-Type": "application/json", "x-api-key": self._key,
            "anthropic-version": self.API_VERSION,
        })
        start, stage, result, message = time.perf_counter(), "request", None, None
        stop_reason = None
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                raw = response.read(2_000_001)
            if len(raw) > 2_000_000:
                raise ProtocolViolation("provider_response_budget_exceeded")
            result = json.loads(raw)
            stage = "response_validation"
            if not isinstance(result, dict) or not isinstance(result.get("content"), list):
                raise ProtocolViolation("provider_response_schema")
            stop_reason = result.get("stop_reason")
            if stop_reason == "max_tokens":
                raise ProtocolViolation("truncated_response")
            message = result
            calls = [block for block in result["content"] if isinstance(block, dict) and block.get("type") == "tool_use"]
            stage = "tool_arguments"
            if not calls:
                raise InvalidToolArguments(None, "no_tool_call", {})
            if len(calls) != 1:
                raise InvalidToolArguments(None, "unsupported_tool", {})
            call = calls[0]
            action, args = call.get("name"), call.get("input")
            if not isinstance(action, str) or action not in TOOL_NAMES:
                raise InvalidToolArguments(action, "unsupported_tool", args)
            if action not in self.actions:
                raise InvalidToolArguments(action, "unsupported_tool", args)
            if not isinstance(args, dict):
                validate_arguments(action, args)
            evidence = args.pop("evidence_ids", [])
            validate_arguments(action, args)
            decision = Decision.from_arguments(action, args, evidence)
            stage = "usage_validation"
            usage = result.get("usage") or {}
            input_tokens, output_tokens = usage.get("input_tokens"), usage.get("output_tokens")
            if any(token is not None and (type(token) is not int or token < 0)
                   for token in (input_tokens, output_tokens)):
                raise ValueError()
            if not isinstance(result.get("model", self.identity), str) or len(result.get("model", self.identity)) > 256:
                raise ValueError()
            cost = None if input_tokens is None or output_tokens is None else (
                input_tokens*self.INPUT_USD_PER_MILLION + output_tokens*self.OUTPUT_USD_PER_MILLION
            ) / 1_000_000
            return ModelReply(decision, result.get("model") or self.identity, input_tokens, output_tokens,
                              cost, time.perf_counter()-start,
                              {"provider": "anthropic", "cost_currency": "USD", "cost_usd": cost,
                               "cost_basis": "published_list_rate_estimate"})
        except InvalidToolArguments as error:
            error.details = safe_failure_details(error, stage)
            error.details["reported_usage"] = self._reported_usage(result, self.identity)
            error.details["provider_model"] = self.identity
            raise
        except ProtocolViolation as error:
            details = safe_failure_details(error, stage)
            details.update(reported_usage=self._reported_usage(result, self.identity), provider_model=self.identity)
            raise ModelFailure("anthropic_reasoning_request_failed", details=details) from None
        except Exception as error:
            details = safe_failure_details(error, stage)
            details.update(reported_usage=self._reported_usage(result, self.identity), provider_model=self.identity)
            raise ModelFailure("anthropic_reasoning_request_failed", details=details) from None


class _DuplicateArgument(ValueError):
    pass


def _strict_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise _DuplicateArgument()
        value[key] = item
    return value


def _argument_object(raw, action=None):
    if not isinstance(raw, str):
        raise InvalidToolArguments(action, "incorrect_argument_type", raw)
    if len(raw) > 65_536:
        raise InvalidToolArguments(action, "arguments_too_large", raw)
    try:
        value = json.loads(raw, object_pairs_hook=_strict_object)
    except _DuplicateArgument:
        raise InvalidToolArguments(action, "duplicate_argument", raw) from None
    except (ValueError, RecursionError):
        raise InvalidToolArguments(action, "malformed_json", raw) from None
    if not isinstance(value, dict):
        raise InvalidToolArguments(action, "incorrect_argument_type", value)
    return value


def _reported_usage(result):
    from .sie import Retrieval
    try:
        return Retrieval._reported_usage(result) if isinstance(result, dict) else {}
    except (TypeError, ValueError, AttributeError):
        return {}


def validate_arguments(action, arguments):
    """Validate the data contract before the dispatcher checks permissions."""
    if not isinstance(arguments, dict):
        raise InvalidToolArguments(action, "incorrect_argument_type", arguments)
    required = {"read": {"path"}, "find": {"path", "query"}, "search": {"query"},
                "sql": {"sql"}, "patch": {"edits"}, "verify": set(), "stop": set()}
    optional = {"start_line", "end_line"} if action == "read" else set()
    if not isinstance(action, str) or action not in required:
        raise InvalidToolArguments(action, "unsupported_tool", arguments)
    if not required[action] <= arguments.keys():
        raise InvalidToolArguments(action, "missing_required_argument", arguments)
    if arguments.keys() - required[action] - optional:
        raise InvalidToolArguments(action, "unexpected_argument", arguments)
    for key, limit in (("path", 256), ("query", 120 if action == "find" else 8000), ("sql", 8192)):
        if key in arguments:
            if not isinstance(arguments[key], str):
                raise InvalidToolArguments(action, "incorrect_argument_type", arguments)
            if not 0 < len(arguments[key]) <= limit:
                field = f"{action}_query" if key == "query" else key
                raise InvalidToolArguments(action, f"{field}_length_out_of_bounds", arguments)
    if action == "read":
        if any(type(arguments.get(key, 1)) is not int for key in ("start_line", "end_line")):
            raise InvalidToolArguments(action, "incorrect_argument_type", arguments)
        first = arguments.get("start_line", 1)
        last = arguments.get("end_line", first+99)
        if not 1 <= first <= last <= first+199:
            raise InvalidToolArguments(action, "read_window_out_of_bounds", arguments)
    if action == "patch":
        edits = arguments["edits"]
        if not isinstance(edits, list) or not 0 < len(edits) <= 8:
            raise InvalidToolArguments(action, "malformed_edits", arguments)
        for edit in edits:
            if (not isinstance(edit, dict) or set(edit) != {"path", "old", "new"} or
                    any(not isinstance(edit[k], str) for k in edit) or not edit["old"] or
                    len(edit["path"]) > 256 or len(edit["old"])+len(edit["new"]) > 64_000):
                raise InvalidToolArguments(action, "malformed_edits", arguments)
    return arguments


def function_tools(actions):
    text = {"type": "string"}
    path = {**text, "maxLength": 256}
    specs = {
        "read": ({"path": path, "start_line": {"type": "integer", "minimum": 1},
                  "end_line": {"type": "integer", "minimum": 1}}, ["path"]),
        "find": ({"path": path, "query": {**text, "maxLength": 120}}, ["path", "query"]),
        "search": ({"query": {**text, "maxLength": 8000}}, ["query"]),
        "sql": ({"sql": {**text, "maxLength": 8192}}, ["sql"]),
        "patch": ({"edits": {"type": "array", "minItems": 1, "maxItems": 8,
                    "items": {"type": "object", "properties": {"path": path, "old": text, "new": text},
                              "required": ["path", "old", "new"], "additionalProperties": False}}}, ["edits"]),
        "verify": ({}, []), "stop": ({}, []),
    }
    tools = []
    for name in sorted(actions):
        properties, required = specs[name]
        properties = {**properties, "evidence_ids": {"type": "array", "maxItems": 20, "items": text}}
        description = f"Propose a restricted {name} action. Exact arguments: {', '.join(properties)}."
        if name == "read":
            description += " The window is limited to 200 lines; start_line and end_line are optional."
        if name == "patch":
            description += (" Each edit has exact arguments path, old, new. old must appear exactly once in the"
                            " file; several edits to one file apply in order, each to the text the previous one left.")
        tools.append({"type": "function", "function": {"name": name,
            "description": description + " Host permissions and independent verification remain authoritative.",
            "parameters": {"type": "object", "properties": properties, "required": required,
                           "additionalProperties": False}}})
    return tools


class SIEModel:
    """Superlinked reasoning/function calling, reusing the existing SIE subscription."""
    DEFAULT_MODEL = "zai-org/GLM-5.3-Flash:relay"

    def __init__(self, model=DEFAULT_MODEL, *, client=None, timeout=30, reasoning_effort="auto",
                 request_max_tokens=None, sampling="deterministic"):
        if not model or not 0 < timeout <= MAX_MODEL_TIMEOUT_SECONDS:
            raise ValueError("Invalid reasoning model configuration")
        if request_max_tokens is not None and (isinstance(request_max_tokens, bool) or not isinstance(request_max_tokens, int)
                                               or not 1 <= request_max_tokens <= MAX_SIE_REQUEST_TOKENS):
            raise ValueError("Invalid reasoning model configuration")
        if sampling not in {"deterministic", "provider"}:
            raise ValueError("Invalid reasoning model configuration")
        # "provider" keeps the model profile's own sampling: thinking models loop under greedy decoding.
        self.sampling = sampling
        self.identity, self.timeout = model, timeout
        # Room for private reasoning on top of the decision budget, as AnthropicModel.REQUEST_MAX_TOKENS gives.
        self.request_max_tokens = request_max_tokens
        if reasoning_effort not in {"auto", "provider_default", "low", "high", "max"}:
            raise ValueError("Invalid reasoning effort")
        if reasoning_effort not in {"auto", "provider_default"}:
            raise ModelFailure("sie_gateway_reasoning_effort_unsupported_use_provider_default")
        self.reasoning_effort = None
        self.settings = {"provider": "sie", "reasoning_effort": self.reasoning_effort or "provider_default",
                         "request_timeout_seconds": timeout}
        if request_max_tokens is not None:
            self.settings["request_max_tokens"] = request_max_tokens
        if sampling != "deterministic":
            self.settings["sampling"] = sampling
        self.actions = set(TOOL_NAMES)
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
        if not set(actions) <= TOOL_NAMES:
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
        extra = {"temperature": 0, "top_p": 1} if self.sampling == "deterministic" else {}
        try:
            result = self.client.chat_completions(self.identity, prepared,
                max_completion_tokens=max(max_tokens, self.request_max_tokens or 0), extra_body=extra,
                tools=function_tools(self.actions), tool_choice="auto", parallel_tool_calls=False,
                provision_timeout_s=self.timeout, read_timeout_s=self.timeout, max_oom_retries=0)
            stage = "response_choices"
            if len(result.get("choices", [])) != 1:
                raise ValueError()
            choice = result["choices"][0]
            finish_reason = choice.get("finish_reason")
            message = choice.get("message")
            if choice.get("finish_reason") == "length":
                raise ProtocolViolation("truncated_response")
            if choice.get("finish_reason") == "content_filter":
                raise ProtocolViolation("policy_violation")
            message = choice["message"]
            stage = "tool_call_validation"
            calls = message.get("tool_calls") or []
            if calls:
                if len(calls) != 1 or calls[0].get("type") != "function":
                    raise ProtocolViolation("provider_response_schema")
                function = calls[0]["function"]
                stage = "tool_arguments"
                action = function.get("name")
                if "arguments" not in function:
                    raise InvalidToolArguments(action, "missing_required_argument")
                args = _argument_object(function["arguments"], action)
                if not isinstance(action, str) or action not in TOOL_NAMES:
                    raise InvalidToolArguments(action, "unsupported_tool", args)
                if action not in self.actions:
                    # Capabilities change as the agent enters repair mode. A known
                    # function outside the current phase is a rejected proposal:
                    # report it safely and let the bounded correction loop recover.
                    raise InvalidToolArguments(action, "unsupported_tool", args)
                evidence = args.pop("evidence_ids", [])
                decision = Decision.from_arguments(action, args, evidence)
                validate_arguments(action, args)
            else:
                stage = "text_decision"
                content = message.get("content")
                decision = Decision.parse(content)
                if decision.action not in self.actions:
                    raise InvalidToolArguments(decision.action, "unsupported_tool", decision.arguments)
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
                details["reported_usage"] = _reported_usage(result)
            if isinstance(error, InvalidToolArguments):
                error.details = details
                raise
            if isinstance(error, ProtocolViolation):
                raise ModelFailure("sie_reasoning_request_failed", details=details) from None
            raise ModelFailure("sie_reasoning_request_failed", details=details) from None


def _configured_timeout():
    try:
        timeout = float(os.getenv("MIGRATIONPROOF_MODEL_TIMEOUT_SECONDS", "30"))
    except ValueError:
        raise ModelFailure("model_timeout_must_be_between_0_and_600_seconds") from None
    if not 0 < timeout <= MAX_MODEL_TIMEOUT_SECONDS:
        raise ModelFailure("model_timeout_must_be_between_0_and_600_seconds")
    return timeout


def _configured_sie_request_tokens():
    value = os.getenv("MIGRATIONPROOF_SIE_REQUEST_MAX_TOKENS")
    if not value:
        return None
    try:
        tokens = int(value)
    except ValueError:
        raise ModelFailure("sie_request_max_tokens_must_be_between_1_and_32768") from None
    if not 1 <= tokens <= MAX_SIE_REQUEST_TOKENS:
        raise ModelFailure("sie_request_max_tokens_must_be_between_1_and_32768")
    return tokens


def _configured_sie_sampling():
    value = os.getenv("MIGRATIONPROOF_SIE_SAMPLING") or "deterministic"
    if value not in {"deterministic", "provider"}:
        raise ModelFailure("sie_sampling_must_be_deterministic_or_provider")
    return value


def configured_reasoner():
    provider = os.getenv("MIGRATIONPROOF_REASONING_PROVIDER", "sie")
    if provider == "sie":
        return SIEModel(os.getenv("MIGRATIONPROOF_MODEL") or SIEModel.DEFAULT_MODEL, timeout=_configured_timeout(),
                        reasoning_effort=os.getenv("MIGRATIONPROOF_REASONING_EFFORT") or "auto",
                        request_max_tokens=_configured_sie_request_tokens(), sampling=_configured_sie_sampling())
    if provider == "chat":
        return ChatModel.from_environment()
    if provider == "anthropic":
        return AnthropicModel.from_environment()
    raise ModelFailure("unsupported_reasoning_provider")
