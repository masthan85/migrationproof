# GLM reasoning and bounded tool calls

The SQL smoke succeeded at 4096 output tokens, but subsequent repository trials
still ended with `finish_reason=length`. Increasing only the token cap does not
control how a reasoning model spends that cap.

[Z.ai's official documentation](https://docs.z.ai/guides/capabilities/thinking)
states that GLM-5.3 and GLM-5.3-Flash always reason and accept low/high/max
effort, with max as the default. Disabling thinking is not supported for these
models. This is a likely explanation for exhausting the cap before the first
repository tool action, not yet a confirmed SIE relay diagnosis.

The adapter now sends `reasoning_effort=low` in `extra_body` for the exact
GLM-5.3 and GLM-5.3-Flash families, including relay suffixes. It does not disable
reasoning, change providers, raise the token cap, retry generation automatically
or weaken validation. Other families keep provider defaults. Override with
MIGRATIONPROOF_REASONING_EFFORT: auto, provider_default, low, high or max.
Evaluation rejects changed settings across comparative conditions.

Reports record the selected setting. Truncation diagnostics include character
counts, never text, for reasoning/content and retain reported token/credit usage.
Truncated responses remain refused before tool execution. Reasoning text is not
written to reports or audit history.

An offline test uses the installed SDK's HTTP transport to verify the field is
sent. This does not prove the live SIE relay honors it. That requires a bounded
trial with the existing SIE key; no second subscription is needed.

## One repository condition first

After merging/pulling this fix, reuse the prepared checkout and image in the
same PowerShell session where SIE_API_KEY is set:

```powershell
$env:MIGRATIONPROOF_REASONING_EFFORT = 'low'
$prepared = Get-Content work/phase2/sqlglot-8541-prepared.json -Raw | ConvertFrom-Json
$imageId = (docker image inspect migrationproof-eval:phase2 --format '{{.Id}}').Trim()
.\.venv\Scripts\python.exe -m migrationproof.phase2 run-repository --case cases/repository/sqlglot-8541.json --checkout $prepared.checkout --image $imageId --mode none --output-tokens 4096 --output benchmarks/repository-reasoning-diagnostic.json
Get-Content benchmarks/repository-reasoning-diagnostic.json -Raw | ConvertFrom-Json | Select-Object status,error,error_details,attempts,model_settings
```

This is one repository trial with the existing step/attempt/time limits, not one
API call. If it still truncates, stop and inspect safe diagnostics. Do not repeat
the full benchmark or raise spending blindly. If tool actions proceed, inspect
independent verification and upstream tests before claiming repair success.
Protocol improvements alone do not qualify an engineering case.
