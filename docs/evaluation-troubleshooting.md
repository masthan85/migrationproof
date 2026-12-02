# Long or silent Phase 2 evaluations

If repository calls still truncate at 4096 tokens after a SQL smoke succeeds,
see [SIE gateway and investigation guidance](glm-reasoning-budget.md) before another run.

Three cases, five modes and three repeats mean 45 trial combinations. This can
take tens of minutes, particularly on a cold embedding cache. Duration alone
does not establish progress or health.

During diagnosis of the user's first live run, the completed 8541 report contained
15 trial records and about 699 seconds of trial time. All 12 reasoning conditions
failed at the model-request boundary with zero patch attempts; the three
deterministic records reported their unsupported source-patching baseline. Those
results do not establish a retrieval advantage or a successful autonomous repair.
The old report deliberately omitted raw provider exceptions, but it also omitted
the safe fields needed to diagnose the failure. Its precise cause cannot be
recovered from that report alone.

The updated runner prints each case, repeat and retrieval mode at start/end;
atomically checkpoints after every trial; and stops after two repeated model
request failures instead of continuing all 45 combinations. Completed earlier
trials remain available if Ctrl+C interrupts a later trial. Each script run uses
a new timestamped report directory to preserve prior evidence. A report's
`complete`, `aborted` and per-mode `not_run` fields distinguish a partial run from
a completed comparison. `-MaxModelFailures 0` disables the circuit breaker only
when an operator deliberately wants that experiment.

Model error diagnostics retain exception class, request/validation stage, safe
HTTP status, a narrow allowlist of provider codes/parameter names, finish reason,
and content/tool-call counts. They never retain response text, reasoning text,
headers, keys, raw exception messages or request bodies. Optional null usage and
request metadata no longer cause an otherwise valid response to be discarded.
This is a compatibility fix, not a confirmed explanation for the original run.

Before starting another full benchmark, run one small diagnostic in the same
PowerShell session where SIE_API_KEY is already configured:

```powershell
python -m migrationproof.phase2 run-sql --problem cases/reasoning-division.json --output benchmarks/reasoning-diagnostic.json
Get-Content benchmarks/reasoning-diagnostic.json -Raw | ConvertFrom-Json | Select-Object status,error,error_details
```

If that reports a model error, inspect only `error_details`. For example,
`stage=request` identifies transport/provider errors; `finish_reason=length`
identifies a truncated response. A one-call retry can use `--output-tokens 4096`
when truncation is confirmed. Do not repeatedly retry rejected non-idempotent
generation requests without diagnosing the cause; failed requests can have
unknown charges. Keep all API keys private. This diagnostic is a smoke test,
never a qualifying engineering case.

Once the diagnostic succeeds, start with one repeat:

```powershell
.\scripts\run-phase2.ps1 -BuildEvaluator -Repeats 1
```

Use three repeats only after the first full comparison is healthy. The console
prints the actual report directory. Review every case's completeness, errors,
independent verification and upstream test results before interpreting its rates.

## Larger-context profile read timeouts

The live larger-context Qwen trial stopped before source inspection with
SIEConnectionError/ReadTimeout. This establishes a request timeout, not whether
cold start, generation latency, or a service problem caused it. The default
request timeout remains 30 seconds. Set MIGRATIONPROOF_MODEL_TIMEOUT_SECONDS
explicitly to a finite value greater than zero and no greater than 180 seconds.
It applies to both SIE and the optional compatible chat provider.

For the SIE SDK, provisioning and response-read each receive that timeout.
The agent clamps it to its remaining scheduling budget before each decision.
The scheduling budget is not a hard process-kill deadline: an in-flight SDK call
can include separate provisioning/read phases. No generation retries were added;
a timeout can leave upstream execution/billing uncertain, so do not auto-retry.

After pulling this correction, a single larger-context trial can use:

```powershell
$env:MIGRATIONPROOF_MODEL_TIMEOUT_SECONDS = '150'
$env:MIGRATIONPROOF_MODEL = 'Qwen/Qwen3.8-27B-FP8:h100-256k-batch-no-spec'
.\.venv\Scripts\python.exe -m migrationproof.phase2 run-repository --case cases/repository/sqlglot-8541.json --checkout $prepared.checkout --image $imageId --mode none --attempts 2 --output-tokens 4096 --wall-seconds 600 --output benchmarks/qwen-256k-8541-timeout150.json
Get-Content benchmarks/qwen-256k-8541-timeout150.json -Raw | ConvertFrom-Json | Select-Object status,error,error_details,source_inspected,attempts,baseline,verification
```

Use the existing SIE key, prepared checkout and image variables. Output/patch
limits and independent verification remain unchanged. Live success is unverified.

## Investigation with no patch attempts

The live 8541 larger-context trial completed 12 decisions (five reads, seven
finds), with no patch and no request error. It exhausted the step budget; it did
not demonstrate a repair. Reports now state step_budget_exhausted explicitly.
Find observations include their approved file and literal query alongside matches,
including empty results, so the model can associate each result with its request.
Every decision receives the current step and remaining step count.

Three identical successful read/find/search requests with identical results stop
with repeated_investigation_without_progress. After the second identical result,
repository runs tell the model to use existing evidence to propose a patch or
stop, and restrict the available functions to those two actions. The dispatcher
still refuses anything outside its deterministic permissions; any patch is
independently verified. A candidate/verification action clears the investigation
counters because source state may have changed. Step, token, patch,
independent-verification and human-approval limits remain authoritative. This
control directs the next decision; it does not guarantee a repair.
