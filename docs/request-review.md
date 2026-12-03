# Historical review of the Phase 2 request

This report predates the live DeepSeek source repairs. Its outstanding-work section
is historical; current status is in [inferathon-status.md](inferathon-status.md).

This review checks the original implementation request, the six-workstream Phase
2 request, the Docker follow-up and the Superlinked reasoning-provider request.
Engineering target remains 4 December; submission target remains 7 December 2026.

Validation: the complete application suite passed 111 tests with one Windows
symlink-privilege skip in 48.77 seconds. The final retrieval telemetry change
also passed all 16 focused tests. Real upstream reproduction evidence and image
identity are in `benchmarks/phase2-repository-baselines.json`.

## Fixed during this review

- Real upstream checkout execution exposed a tracked-submodule directory being
  copied as a file. Runtime copying now excludes directories and fingerprints
  binary files safely. A regression test covers the actual failure mode.
- Local pytest discovery is scoped to MigrationProof's `tests/` directory and
  excludes `work/`; prepared upstream tests must run in the Docker verifier,
  not be collected as host application tests.
- All three full pinned source checkouts now reproduce their defects in offline
  Docker containers. Existing upstream regressions pass in each case. This
  replaces the earlier environment-only blocker; it does not claim repairs.
- Diagnosis now receives source/target SQL, schemas, typed reconciliation counts,
  safe database exception classes and failed upstream test identifiers. Raw
  exception messages and fixture values are not added to the action audit.
- Retrieval conditions automatically supply initial repository evidence before
  the first model decision. Additional model-requested retrieval remains bounded.
- Retrieval checks the trial deadline between provider calls and uses the
  remaining provisioning budget. An already in-flight SDK request remains bounded
  by its client timeout; no further provider calls start after the deadline.
- Reports now aggregate model tokens/latency, retrieval tokens/latency, reported
  integer or fractional credits, provider-reported costs and regression pass
  counts. Unknown totals stay null, with observed partial usage separate.
- A verification backend failure during a retry is classified as blocked rather
  than an ordinary failed repair. Cached charges are not billed twice in metrics.
- The evaluator base image is pinned to the digest used for the real build.

## Scope already implemented and retained

The seven original division regressions and all 36 original tests remain.
Superlinked reasoning defaults to GLM-5.3-Flash relay and reuses SIE_API_KEY.
Provider independence, native tool-call validation, permission checks, bounded
steps/retries/timeouts, independent SQL verification, isolated source copies,
revision-aware indexing, BGE-M3 embeddings, Qwen3 reranking, cache provenance,
four controlled reasoning conditions, deterministic comparison, repeat trials,
reviewable source diffs, human approval, audit history and local commands remain.
Unsafe tool actions, test editing, credential paths, shared-target changes without
approval and unverified model success claims are refused and tested.

## Still outstanding; not counted as complete

The SIE key is not available to this process. Live model-generated patches for
the three source cases, repeated live five-condition measurements and resulting
repair-cost comparisons therefore remain outstanding. Historical snapshot smoke
tests, scripted model tests and the new original-failure reproductions do not
count as completed autonomous repository repairs.

Zero cases are marked competition-qualified. That requires successful source
patches, independent behavioral verification, passing original regressions, and
review against the actual detailed organiser criteria. Public preview pages are
insufficient to establish that qualification. No main merge is authorized or
performed. The exact local continuation command remains:

    .\scripts\run-phase2.ps1 -BuildEvaluator -Repeats 3

Run it from this feature checkout in a local PowerShell session with SIE_API_KEY
already set. No second model subscription is required. The review/approval
commands and model smoke command are in `phase2-reproduction.md`.
