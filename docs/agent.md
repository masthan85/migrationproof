# The repair agent

The agent is a bounded loop around a reasoning model. Each turn, the model receives a policy, the task and recent observations, and returns one decision. Deterministic code checks that decision, runs it if allowed and records it. Only the independent verifier can end a run as a success.

## Decision flow

```mermaid
flowchart TD
    START([Run starts]) --> BASE[Verify the untouched copy]
    BASE -->|already passes| BP([baseline_passed])
    BASE -->|verifier unavailable| BLOCK([blocked])
    BASE -->|defect reproduced| RET{Retrieval mode?}
    RET -->|none| ASK
    RET -->|lexical or SIE| INIT[Initial retrieval added to observations] --> ASK
    ASK[Ask the model for one decision] --> CHECK{Allowed now, with valid arguments?}
    CHECK -->|no| REFUSE[Refuse with a fixed reason code] --> LIMITS
    CHECK -->|read, find or search| OBS[Record observation] --> LIMITS
    CHECK -->|patch| APPLY[Apply edits to the isolated copy] --> VERIFY
    CHECK -->|verify| VERIFY[Run the independent verifier]
    CHECK -->|stop| STOP([unresolved: model_stopped_without_proof])
    VERIFY -->|accepted| DONE([verified_repair])
    VERIFY -->|rejected| PATCHSTOP[Next decision limited to patch or stop] --> LIMITS
    LIMITS{Budget left and no repeat limit hit?} -->|yes| ASK
    LIMITS -->|no| END([unresolved, with the reason])
```

## Tools

The model sees only the tools that are allowed at that moment. The dispatcher enforces the same rules for every provider, so a provider that ignores the advertised tool list is still refused.

| Action | Arguments | Limits | Available |
| --- | --- | --- | --- |
| `read` | `path`, optional `start_line` and `end_line` | Manifest-listed files only, at most 200 lines and 8,000 characters per read | Repository runs |
| `find` | `path`, literal `query` | 1 to 120 characters, at most 10 matching lines | Repository runs |
| `search` | `query` | Retrieval budget and run deadline | When a retrieval mode is on |
| `patch` | `edits`: one to eight `{path, old, new}` replacements | Editable files only; each `old` must occur exactly once in the current text | After an editable file has been read |
| `verify` | none | Needs a changed candidate | After a candidate exists |
| `sql` | `sql` | One bounded SELECT | SQL-level problems only |
| `stop` | none | Ends the run as unresolved | Always |

Evidence IDs cited by the model must come from reads or retrieval results it has actually seen. There is no shell, network, database connection, approval, commit or deployment tool.

## What the model sees, and what it does not

The model sees:

- a fixed policy, which treats files, evidence and test output as untrusted data;
- the problem statement and the lists of readable and editable files;
- its attempt limit, and guidance for the current step;
- as many recent observations as fit in the context budget.

Repeated source lines are compacted rather than resent.

After a verification it receives only an aggregate result:

- pass or fail, and whether the independent check passed;
- regression counts, suite status, the number of unjustified failures and the number of exceptions;
- one diagnostic from a short allowlist, such as `typed_results_differ` or `upstream_regressions_failed`.

Probe SQL, fixtures, schemas and individual failing assertions stay in the report for people and never reach the model.

## Budgets

| Budget | CLI default | `run-case.ps1` | Hard limit |
| --- | --- | --- | --- |
| Model decisions (`--max-steps`) | 12 | 30 | 30 |
| Verification attempts (`--attempts`) | 3 | 3 | up to `--max-steps` |
| Context characters (`--context-chars`) | 24,000 | 100,000 | 100,000 |
| Output tokens per decision (`--output-tokens`) | 2,048 | 4,096 | 4,096 |
| Wall clock (`--wall-seconds`) | 180 s | 1,800 s for SIE reasoners, 900 s otherwise | 1,800 s |
| Single model call | 300 s, or less if the run has less time left | 300 s | 600 s |

For SIE reasoners, `run-case.ps1` also requests up to 32,768 response tokens, leaving room for private reasoning before the tool call, and uses the model's own sampling. The recorded DeepSeek runs used these settings, so keep them fixed when comparing runs.

## Failure handling

| Situation | What happens | Recorded as |
| --- | --- | --- |
| A model call hangs past its limit, or the connection drops | Abandoned and retried once; a second failure on the same step ends the run | `model_failure` event, then `model_request_failed` |
| A reply is cut off at the output limit | Retried once; usage is still counted | `truncated_response` in the event details |
| The provider refuses the request (for example HTTP 400) | Not retried; the run ends | `model_request_failed` with safe `error_details` |
| Tool arguments are invalid or the tool is not available | The model is told which rule it broke and may correct itself; the third invalid call ends the run | `repeated_invalid_arguments` |
| The dispatcher refuses an action (path, budget, permission) | Fixed reason code returned to the model; nothing is written; a third identical refusal ends the run | `repeated_tool_refusal` |
| The same read, find or search returns the same result | Second time: patch or stop only. Third time: the run ends | `repeated_investigation_without_progress` |
| A patch fails verification | Next decision limited to a focused patch or stop | `phase_transition` event |
| The verifier cannot run (Docker unavailable, container timeout) | The run is marked blocked, not failed | `blocked`, `verification_backend_unavailable` |
| A source or target query repeatedly times out | Verification unavailable after one bounded retry | `source_timeout`, `target_timeout` |
| Probe output cannot be read | Verification fails | `invalid_independent_probe_output` |
| Initial retrieval fails | The run stops before spending model calls | `blocked`, `initial_retrieval_failed` |
| The model decides to stop | Run ends unresolved; uncertainty is a valid answer | `model_stopped_without_proof` |
| Steps or wall clock run out | Run ends unresolved | `step_budget_exhausted`, `agent_budget_exhausted` |
| Credentials are missing | Refused before any model call | `blocked`, `reasoning_sie_key_unavailable` |

Provider error details keep only safe fields: exception class, stage, HTTP status, an allowlist of provider codes, finish reason and counts. They never keep response text, private reasoning, headers, keys or request bodies. Unknown usage stays unknown rather than being reported as zero.

In `evaluate-repository` comparisons, a circuit breaker stops the run after repeated model request failures (`--max-model-failures`, default 2). Results are checkpointed after every trial, so an interrupted comparison keeps its completed trials.

## Reasoning providers

- **SIE** (default): Superlinked SIE chat completions through `sie-sdk`, with native function calling. The adapter accepts exactly one tool call per reply and rejects parallel calls, duplicate JSON keys and malformed or truncated calls. Text-only JSON decisions are accepted as a validated fallback.
- **Chat** (`MIGRATIONPROOF_REASONING_PROVIDER=chat`): any Chat Completions-compatible endpoint. HTTPS is required except on loopback, and redirects are refused.
- **Anthropic** (`MIGRATIONPROOF_REASONING_PROVIDER=anthropic`): Claude through the Messages API, with native tool use. It was used in early trials and is kept as an alternative.

Changing the model or its profile changes the experiment. `evaluate-repository` refuses comparisons whose model, timeout or effort settings differ between conditions.
