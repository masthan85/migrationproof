# SIE gateway compatibility and bounded investigation

The SQL smoke succeeded at 4096 output tokens. Repository trials subsequently
ended with `finish_reason=length` before any patch. PR #6 attempted to reduce
native GLM reasoning effort, but introduced HTTP 400 failures: the SIE gateway
does not accept the upstream `reasoning_effort` field.

The installed SIE SDK's `build_chat_body` documentation explicitly says its
gateway rejects unknown fields with `400 unsupported_field`. Native provider
support does not establish relay support. The adapter now sends only the
documented request fields, with `temperature=0` and `top_p=1` in `extra_body`.
It never sends `reasoning_effort` or `thinking`. Explicit low/high/max settings
fail locally before any request; auto and provider_default omit the field.

Repository agents must read an editable source file before patching. Initial
native tool schemas offer investigation and stop actions; patch and verification
become available after that read. The deterministic dispatcher enforces the same
restriction for every provider. This reduces the initial task to one small step,
but does not guarantee that the live model will complete within the token cap.

Truncated responses remain refused before tool execution. Reports retain safe
character counts and reported token usage, never reasoning text. No automatic
generation retries or increased token limits were added.

## One read-only investigation probe first

After merging/pulling this correction, use the same PowerShell session where
SIE_API_KEY is set. Reuse the previously prepared checkout and evaluator image:

```powershell
$env:MIGRATIONPROOF_REASONING_EFFORT = 'provider_default'
$prepared = Get-Content work/phase2/sqlglot-8541-prepared.json -Raw | ConvertFrom-Json
$imageId = (docker image inspect migrationproof-eval:phase2 --format '{{.Id}}').Trim()
.\.venv\Scripts\python.exe -m migrationproof.phase2 probe-repository --case cases/repository/sqlglot-8541.json --checkout $prepared.checkout --image $imageId --mode none --output-tokens 4096 --output benchmarks/repository-investigation-probe.json
Get-Content benchmarks/repository-investigation-probe.json -Raw | ConvertFrom-Json | Select-Object status,error,error_details,source_inspected,attempts,probe_only
```

This performs baseline checks and at most one reasoning decision. It cannot
apply a patch. `investigation_ready` means a permitted read/find/search completed;
`source_inspected` additionally records whether an editable source file was read.
Neither result proves a repair or qualifies a competition case. If it fails or
truncates, inspect the safe report before repeating or running the full benchmark.

Offline tests cover the real SDK with a mocked gateway that rejects unsupported
effort fields, initial patch refusals, and the single-decision probe. Live SIE
compatibility still requires the local credentialed probe above.
