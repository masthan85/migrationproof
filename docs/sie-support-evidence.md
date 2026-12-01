# Evidence for Superlinked support

Prepared 1 December 2026 for the user to share. No support message has been sent.
This report contains no API keys, response reasoning text, or private repositories.

## Environment and integration

MigrationProof uses Python 3.12, sie-sdk 0.11.4, the SDK chat_completions method,
SIE_API_KEY, and the Superlinked API. SQLGlot 30.36.0 and DuckDB 2.0.1 are pinned.
Generation requests send tools, tool_choice=auto, parallel_tool_calls=false,
max_completion_tokens=4096, temperature=0 and top_p=1. Application code validates
one proposed action and its arguments before deterministic permission checks.
Tools execute locally; SIE is never given a shell or executable tool objects.
Automatic generation/OOM retries are disabled. Provisioning/read phases remain
separate SDK time limits; timeout does not prove the server stopped executing.

## Observations to investigate, not confirmed service defects

1. zai-org/GLM-5.3-Flash:relay returns finish_reason=length with empty content and
   no tool calls for a single repository-investigation decision at 4096 output
   tokens. The preserved report records 1284 prompt tokens and 4096 completion
   tokens, charging 225 credits. The same model passed a smaller SQL smoke at
   4096. The live catalogue advertises tools=true but no reasoning effort choices.
   Ask: which supported model/profile and output budget do you recommend for
   incremental coding-agent tool calls? Is there a gateway-supported reasoning
   budget control for this relay? We are not requesting private reasoning text.
2. Qwen/Qwen3.8-27B-FP8 made three successful read decisions (1451, 2776 and 3900
   input tokens), then the SDK raised RequestError with HTTP 400. The application
   did not preserve a safe provider error code for this response. The model's
   default route is documented with an 8192-token window; requests reserved 4096
   completion tokens. Context overflow is plausible, not confirmed. Ask: confirm
   admission accounting and the structured error code/parameter for overflow.
3. Qwen/Qwen3.8-27B-FP8:h100-256k-batch-no-spec initially raised
   SIEConnectionError caused by ReadTimeout under a 30-second read limit. A
   subsequent trial with a 150-second phase limit completed 12 tool decisions
   in about 33 seconds. Ask: what cold-start/read timeout policy is recommended
   for this profile? This does not establish an ongoing service outage.

Request identifiers were not retained in the old reports, so they cannot be
supplied retrospectively. The user can correlate 1 December 2026 in their Usage
console. Existing redacted local files are repository-investigation-probe.json,
qwen-8541-repair.json, qwen-256k-8541-repair.json and
qwen-256k-8541-timeout150.json under benchmarks. Do not send credentials.

## Confirmed application defects, not claims against Superlinked

PR 6 sent the upstream reasoning_effort field without verifying gateway support;
HTTP 400 followed. It has been removed. The agent omitted find request identity,
retained first-read instructions after inspection, and failed to report step
exhaustion. These are application defects addressed by the reviewed changes.
The latest live run had no request error and made no patch: the lack of a repair
is not by itself proof of a service defect.

## Public references checked during review

- https://superlinked.com/docs/cloud/faq
- https://superlinked.com/docs/generate/tool-calling
- https://github.com/superlinked/sie/blob/main/packages/sie_server/models/Qwen__Qwen3.8-27B-FP8.yaml

The FAQ describes empty length-limited responses as potentially using the
combined answer/reasoning token budget. Native model capabilities do not imply
that the gateway accepts every native provider field.
