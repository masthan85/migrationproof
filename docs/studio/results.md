# Studio validation

## Fresh independent checks

The existing verifier reproduced each baseline on SQLGlot revision `2e86ded7d0f6474e9041882058358616fb911464`. These reports contain fresh verification of saved SIE-assisted patches. Inference remains historical.

| Case | Result | Regression evidence | Report |
|---|---|---|---|
| #8541 | Accepted | 58/58 | [JSON](sqlglot-8541-verification.json) |
| #8946 | Accepted | 51/51 | [JSON](sqlglot-8946-verification.json) |
| #8315 | Rejected on typed results | Two justified exceptions, pass count unavailable | [JSON](sqlglot-8315-verification.json) |

The cloud proxy prevented the restricted Git preparation subprocess from fetching upstream. The integration harness fetched the exact public commit separately and used the engine's clean-checkout validation before calling the Studio verification adapter. The Docker build encountered a certificate error inside the base image. The test image used the same pinned base, installed DuckDB 2.0.1 from a host-downloaded wheel offline and kept the evaluator user and run restrictions. The rootless Docker daemon warned that cgroups were unavailable. Resource flags were retained, but enforcement on this host is unconfirmed. No approved edit was applied during testing.

## Test record

- Existing suite before changes to test coverage ran 280 passing tests with two PowerShell skips. Combined suite ran 290 passing tests with the same two skips and one Starlette TestClient deprecation warning. The ten new tests cover transport guards, invalid identifiers and approvals, missing credentials and Docker, timeouts, provider errors, redaction, concurrency, streaming, verification dispatch, approval dispatch and the bounded retriever with an offline SDK test double.
- All 12 existing evidence checks passed. The saved [#8946 report](../../benchmarks/20261202-235135-sqlglot-8946-deepseek-sie_rerank.json) and the offline case helper confirmed historical ranks. The [38-entry index](evidence-index.json) maps retrieved IDs to paths and lines via the production indexer at the pinned revision. Historical reports omit raw vectors and some scores.
- TypeScript and Vite built successfully. Four Chromium Playwright tests passed, covering the guided journey, diff rendering, both verdicts, theme switching, paid confirmation cancellation, replay, refusal, refresh recovery and mobile navigation. [Dashboard](overview.png) · [Monaco](diff.png) · [Rejection](rejection.png) · [Mobile](mobile.png)
- Ubuntu launch smoke test passed with a browser command harness that checked the launch URL and authenticated API. The Windows launcher needs a native Windows run. No paid inference was executed. The live provider and billing path remains untested. Approval dispatch was tested at the engine boundary and the recorded [safety evidence](../../benchmarks/safety-demo-20261203-184950/summary.json) is available in Studio.

## Operational limits

Studio assumes a trusted local user, repository, Docker daemon and reports. Keep the server on loopback. It has no enterprise identity, distributed queue, remote isolation, retention service or tamper-proof external audit store. Active execution survives tab refresh, not process termination. The host lock coordinates Studio jobs only. History loads completed reports in memory. Dashboard aggregates describe the historical repository cohort, including repeat trials and one incomplete credit record. The six replay verdicts describe proposals, not six distinct issues.
