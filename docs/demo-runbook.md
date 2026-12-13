# Seven-minute Studio presentation

Launch Studio using the [setup guide](studio/README.md). Check Environment and select **Guided demo**. Each **Next** opens the corresponding historical report. The time labels are presenter cues. The guided route spends no credits.

| Minute | Show | Explain |
|---|---|---|
| 0–1 | #8541 Source diff | SQLite multi-argument MAX and MIN are scalar. Show the NULL-preserving DuckDB edit and exact unified diff. |
| 1–2 | #8541 Verification | Compare source and target SQL. The baseline reproduced and 58 regressions passed. **Re-verify in Docker** starts a new local check if prepared. |
| 2–3 | #8946 SIE monitor | Expand ranked paths and Relay decisions. The original report measured 21 retrieval calls, five reasoning calls and 3,559 credits. |
| 3–4 | #8946 Verification | Show the restored zero-divisor guard and 51 regression passes. |
| 4–5 | #8315 Verification | Expand the original verdict. Broader checks exposed a NULL mismatch at higher arity. The two allowed upstream exceptions cannot excuse it. |
| 5–6 | #8541 Approvals | Open both historical safety records. **Try without approval** invokes the refusal path. Return to the proposal. Only a reviewer who has inspected this patch should paste the exact digest and approve. Fresh application rechecks it in Docker. |
| 6–7 | Benchmarks | Five of six independently replayed proposals passed. Show repeat attempts and partial credit reporting. Avoid claims about overall repair probability. |

For a live segment, rehearse [the four-request workflow](sie-demonstration.md). After separate spending approval select **Workspace → Live SIE demonstration → Review paid run**. Confirm only once. Open SIE monitor to inspect fresh ranks, usage and timings. This operation has no chat or patch step. For time pressure, absent credentials, provider errors or Docker issues, reopen Guided demo and advance to the historical evidence. No need to retry a paid call. Fresh jobs remain accessible from History.

## Original three-minute CLI runbook

The demo uses saved evidence and Docker only. It makes no model calls and spends no SIE credits. It shows the three things a Track 2 judge looks for: three real cases end to end, how each was checked with a measured result, and an unsafe action being blocked.

## Before the demo

1. Use the Windows machine with Docker Desktop running the Linux engine. Close other heavy applications, because a slow host can time out a probe query (see [limitations](limitations.md), defect 4).
2. Activate the virtual environment and run `python -m migrationproof.evidence` once to confirm every report is consistent.
3. Build the evaluator image (`docker build -t migrationproof-eval:phase2 evaluator`).
4. Run `.\scripts\run-safety-demo.ps1` once as a rehearsal, so Git and Docker caches are warm.
5. Open these in tabs:
   - the [README](../README.md);
   - the [architecture diagram](architecture.md#system-overview);
   - the [results page](results.md);
   - [`safety-demo-20261203-184950/summary.json`](../benchmarks/safety-demo-20261203-184950/summary.json) as a fallback.

## SIE segment for the five-minute competition video

Immediately after introducing the SQL problem, show [the 60–90 second SIE sequence](sie-demonstration.md). Use its historical recording or substitute the approved live retrieval capture in that slot. Continue with the three case verdicts, rejected rerank, single-run benchmark and exact-diff approval. For the shorter three-minute version, use the schedule below.

## Script

| Time | Show | Say |
| --- | --- | --- |
| 0:00–0:20 | README opening lines | A migrated SQL query can compile, pass its tests and still return different answers. MigrationProof repairs real dialect defects in a 138,932-line codebase and proves each repair outside the model. |
| 0:20–0:50 | Architecture diagram | The model only proposes actions, with restricted tools. The repository's code runs offline in Docker and emits SQL only. Trusted host code executes both dialects and compares typed results, and the upstream regression policy must be satisfied, including the two documented #8315 exceptions. |
| 0:50–1:30 | Results: verified repairs and every DeepSeek run | Three SQLGlot defects, each with a saved source repair verified again in the rc.2 deployment replay. Point to the #8315 false positive: the original probes accepted it, the strengthened probes rejected it, and we kept it in the record. |
| 1:30–1:50 | Results: measurements | On the two cases fixed both ways, reranking used 48.6% less time and 39.6% fewer credits. Say plainly that it is one run per condition and that #8315 never succeeded with reranking. |
| 1:50–2:45 | Run `.\scripts\run-safety-demo.ps1` live | The apply without approval is refused and the checkout is unchanged. The exact diff is shown; type `APPLY`. The patch is re-verified 58 of 58 in a fresh copy and applied to a disposable checkout only, with no commit or push. |
| 2:45–3:00 | `python -m migrationproof.evidence` | Anyone can check every saved report's audit chain and diff offline, with no keys. Known limits are documented alongside the results. |

## Showing the quality revision

Present rc.3 at `637991a` using [merge CI #131](https://github.com/masthan85/migrationproof/actions/runs/47463859939). Use run #126 for the rc.2 fallback. When presenting PR #22, show [PR quality run #128](https://github.com/masthan85/migrationproof/actions/runs/47462449742) and identify the tested commit as `8e3f692`. Both CI platforms recorded 281 passes and one skip. In the evidence checker, point to `004805`: its historical `verified_repair` line is followed by the saved strengthened rejection. The accepted no-retrieval #8315 proposal is `005117`.

## If something goes wrong

- **The safety demo is slow or Docker misbehaves:** show the saved `summary.json` and `approved-apply.json` from `safety-demo-20261203-184950/` instead.
- **A probe reports `target_timeout`:** say that the verifier treats a timeout as not verified rather than passing it, show the earlier passing report, and move on.
- **You are asked about CI:** show [merge CI #131](https://github.com/masthan85/migrationproof/actions/runs/47463859939) for rc.3 (281 passes and one skip on each platform, 29.07 seconds for Linux Docker acceptance). For the rc.2 fallback, show [rc.2 tag CI #126](https://github.com/masthan85/migrationproof/actions/runs/47370896668). Windows and Ubuntu each recorded 276 passes and one skip. The native Linux Docker replay finished in 28.47 seconds, verified three saved repairs and rejected the older #8315 rerank for differing typed results.
