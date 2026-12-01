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
