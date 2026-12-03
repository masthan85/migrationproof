## Infer-a-Thon project definition
Workflow: Data engineers migrate SQL transformations and reconcile results across engines.
Input: Public engineering repositories, SQL, schemas and regression tests.
Action: Use SIE retrieval to support migration, diagnosis and repair.
Proof: Independent execution, reconciliation and measured comparisons.

## Development setup
Python 3.12+ required. Run `python -m pip install -e ".[test]"` in a virtual environment. Set SIE_API_KEY privately in your environment and run `python -m migrationproof.sie`, then `python -m pytest`.

See [delivery plan](docs/plan.md). The restricted execution/repair engine and historical replay tests are implemented. Live SIE benchmarking and submission qualification remain unverified.

## Results with reasoning on Superlinked
DeepSeek-V4.1-Flash through SIE Relay produced verified repairs for all three pinned SQLGlot cases (sqlglot-8541, sqlglot-8946, sqlglot-8315), with and without SIE retrieval. The verifier also rejected plausible but wrong fixes, and one false positive led to stronger probes. See [results, evidence and limits](docs/superlinked-reasoning-results.md).

## Original introduction
# migrationproof
An autonomous AI-powered data migration and verification agent using Superlinked SIE to discover dependencies, migrate SQL pipelines, detect silent data discrepancies, repair defects and prove functional equivalence.

## Implemented engine
See [implemented phase and reproducibility](docs/implemented-phase.md) for supported queries, commands, evidence, and remaining blockers.

## Phase 2 engineering agent

The feature implementation adds a provider-neutral reasoning loop, bounded retries,
restricted repository edits, revision-aware SIE retrieval/caching, offline Docker
execution, independent SQL verification and explicit human approval for reviewed
shared-file changes. Existing deterministic repair remains available unchanged.

Start with [local setup and exact PowerShell commands](docs/phase2-reproduction.md).
For the next bounded repository trial, evidence index and demo checklist, see
[Phase 3 execution and submission](docs/phase3-execution.md).
For a silent or failed evaluation, use [the troubleshooting guide](docs/evaluation-troubleshooting.md).
See [architecture and trust boundaries](docs/phase2-architecture.md) and
[case provenance and evaluation methodology](docs/phase2-cases-and-methodology.md).

Three pinned public source-repair candidates are registered. They are **not yet
competition-qualified or completed autonomous repository repairs**. Approved
Docker execution now reproduces all three failures from full pinned checkouts;
their existing upstream suites pass. Live SIE reasoning remains blocked by the
missing key in this process. Reports distinguish these results from blocked trials.
The user's successful live SIE historical replay is recorded separately in
`benchmarks/user-reported-live-phase1.json`; it is not a Phase 2 result.

Engineering target: 4 December 2026. User-supplied submission deadline: 7 December
2026. No automatic merge, deployment or push to a shared branch is performed by
the engineering agent.
