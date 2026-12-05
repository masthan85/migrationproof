# Show Superlinked SIE on SQLGlot #8946

## Case and recording setup

The pinned SQLite-to-DuckDB integer-division case loses its zero-divisor guard. The presenter can inspect the real historical SIE responses offline and, after spending approval, show a new bounded retrieval on the same case. The new retrieval uses the first two chunks in the original ranked output and the case symptom as its query. This deliberately small candidate set demonstrates the calls and their returned order. In the 4:59 competition video, the SIE section runs from 0:31.5 to 1:35.1. The original full agent searched the configured case corpus.

Run these PowerShell commands in a disposable clone. The demonstration helper is on the visibility branch; the production modules and public SQLGlot revision used in the demonstration are from rc.3. The first block fetches dependencies and public source but makes no SIE calls.

```powershell
$demo = Join-Path $env:TEMP ("mp-sie-" + [guid]::NewGuid().ToString("N"))
git clone --branch docs/sie-integration-visibility https://github.com/masthan85/migrationproof.git $demo
Set-Location -LiteralPath $demo
.\scripts\setup.ps1
$py = ".\.venv\Scripts\python.exe"
& $py -m migrationproof.phase2 prepare --case cases/repository/sqlglot-8946.json --workspace work/demo --output work/prepared.json
if ($LASTEXITCODE -ne 0) { throw "Pinned checkout preparation failed" }
$checkout = (Get-Content work/prepared.json -Raw | ConvertFrom-Json).checkout
& $py scripts/show-sie-case.py --checkout $checkout
```

**After explicit approval for paid retrieval**, supply the key privately before starting screen capture, or use an already-injected process credential. The helper fixes the service endpoint and model IDs, uses the production retriever with its application cache disabled, and shows only selected usage fields, public snippets, ranks and timings.

```powershell
if (-not $env:SIE_API_KEY) {
    $secret = Read-Host "SIE key (hidden)" -AsSecureString
    $env:SIE_API_KEY = [System.Net.NetworkCredential]::new("", $secret).Password
}
try {
    & $py scripts/show-sie-case.py --checkout $checkout --live
    if ($LASTEXITCODE -ne 0) { throw "Live demonstration did not complete" }
} finally {
    Remove-Item Env:SIE_API_KEY -ErrorAction SilentlyContinue
}
```

Use a separate PowerShell session for the recording. The cleanup removes the session key. Stop after one invocation. The live portion submits at most **three encode SDK calls** (query plus two pinned chunks), **one score SDK call**, and **zero chat calls**. It sets a 90-second retrieval deadline and uses the production adapter with OOM retries disabled. These counts describe inference submissions; SDK provisioning, polling and transport retries can make additional HTTP requests. The live sample does not propose or apply a patch.

**Credit estimate.** The original #8946 report recorded 1–5 credits per uncached encode and 11–13 per uncached score. Using those observations gives a planning range of 14–28 credits for four calls. These are different inputs and historical charges, so the range is not a billing cap. If an absolute ceiling is required, obtain a provider-enforced allowance before running. A full repair is a separate paid decision: the historical #8946 run used 3,559 credits, and a new run can differ or finish without a repair. The [README command](../README.md#superlinked-sie-integration) limits steps and wall time, not credits.

## Production trace at rc.3

All line references below identify the submitted revision. From a disposable checkout, the PowerShell case script prepares the exact source and invokes the production CLI. The links lead through to the actual SDK calls.

1. [Case script](../scripts/run-case.ps1) → [repository setup and agent dispatch](../src/migrationproof/phase2.py#L250-L273). [Setup](../src/migrationproof/phase2.py#L46-L68) validates the pinned checkout, isolates it, indexes readable paths and wires the reasoner, retriever and Docker verifier.
2. [Retrieval client construction and calls](../src/migrationproof/sie.py#L16-L47) initialise the real SDK client with the runtime key. The [retriever](../src/migrationproof/context.py#L160-L254) embeds the query and uncached chunks, sorts the cosine shortlist, calls score, validates item IDs and finite scores, then sorts them and returns IDs, text, paths and line spans.
3. [Initial retrieval](../src/migrationproof/orchestration.py#L380-L386) enters the agent observations. [Transcript assembly and decision](../src/migrationproof/orchestration.py#L419-L443) put that context into the messages. [Provider selection](../src/migrationproof/reasoning.py#L730-L736) constructs the [Relay client](../src/migrationproof/reasoning.py#L587-L597). Its [chat completion](../src/migrationproof/reasoning.py#L621-L657) passes messages and tool schemas and parses the returned tool arguments.
4. [Tool handling](../src/migrationproof/orchestration.py#L498-L559) checks evidence IDs, dispatches additional searches, applies proposed edits to the isolated copy and runs independent verification. Retrieved snippets can inform further source inspection; the report does not establish that a particular snippet caused the fix.
5. [Report assembly](../src/migrationproof/orchestration.py#L615-L632) preserves retrieval and action events. [Usage aggregation](../src/migrationproof/measurements.py#L15-L49) counts uncached retrieval calls and model events, records reported credits and marks incomplete totals. Retrieval latency sums search-event durations. The saved report stores the returned evidence order. It does not retain every raw score or embedding vector.

The pinned dependency is sie-sdk 0.11.4. Its synchronous implementation has encode, score and chat_completions in sie_sdk/client/sync.py at lines 1257, 2270 and 3189. The helper only constructs a real SDK client when the operator supplies --live.

## Presenter narration (approximately 70 seconds)

“Take SQLGlot issue 8946. The translator drops a zero-divisor guard when moving typed integer division from SQLite to DuckDB. How does the agent decide where to look? BGE-M3 embeds the issue and source snippets. A cosine search narrows the list. Qwen scores those candidates and the agent gets ranked excerpts with paths and line numbers.

In the original run, the first uncached encode took about half a second. The first uncached rerank returned evidence from the DuckDB generator and its dialect tests. DeepSeek used that context through SIE Relay. Its recorded decisions were find, read, search, search and patch. The proposed edit restored the guard. A separate replay passed the private checks and all fifty-one selected upstream tests.

The complete run used twenty-one retrieval calls, five reasoning calls and three thousand five hundred fifty-nine credits. Those are historical measurements for one execution. The bounded live option makes four fresh retrieval calls. Its ranking can change and its output is labelled LIVE. The saved repair and independent verdict stay labelled historical.”

For a live recording, show the terminal only after key entry. Wait for the actual LIVE rank lines before describing their order. On failure show the recorded evidence with its historical label. Keep the #8315 rejected reranks, two allowed exceptions and exact-diff approval in the rest of the demo.
