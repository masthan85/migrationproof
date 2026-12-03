# Phase 1 implementation and limits (historical)

This page documents the earlier arithmetic/replay engine and its limits. It is not
the current whole-project status. MigrationProof later added an autonomous source
repair agent and recorded live SQLGlot source patches. See the current
[Infer-a-thon status and evidence](inferathon-status.md).

The arithmetic agent is working, with fresh spawned SQLite/DuckDB processes,
exact typed duplicate-aware verification, one AST repair attempt, and a
metadata-only audit writer. It accepts scalar arithmetic and a restricted SELECT subset over up to four
explicit typed in-memory fixture tables. Unknown operand types are not guessed.
Fixture values must match declared INTEGER/DOUBLE/TEXT types; general SQL is
refused. This is process isolation and a strict SQL
allowlist, not an operating-system security boundary for arbitrary code.

The repository indexer reads only explicitly named public files with revision
metadata and file/chunk budgets. Retrieval supports lexical control and SIE
embedding shortlist plus reranking. Evidence IDs are returned to the agent. In retrieval mode the highest-ranked
document must name the matching registered repair rule, otherwise repair stops.
This makes retrieval affect rule selection, without allowing retrieved text to
execute instructions or grant tools. Rules remain deterministic in this Phase 1
snapshot. The included corpus is a small manually curated
and attributed public-issue corpus, not a full repository index. Fixture retrieval tests do not
establish live SIE accuracy or benefit.

## Run

Use Python 3.12 and install the project with test extras. From the repository:

    python -m pytest -q
    python -m migrationproof --sql "SELECT 5 / 2" --output result.json --audit audit.jsonl
    python -m migrationproof --benchmark --output benchmarks/smoke.json
    python -m migrationproof.upstream

For retrieval, provide --corpus public-chunks.json and --retrieval lexical or sie.
The corpus is a JSON list of id/text/source/revision records (indexing.Chunk).
SIE mode sends these explicit public texts to the configured SIE endpoint.
Set SIE_API_KEY privately in the process environment. Never commit credentials.

## Upstream evidence

Three fixed public issue reproductions were executed on SQLGlot 30.18.0:
- https://github.com/tobymao/sqlglot/issues/8541: SQLite scalar MAX emitted as DuckDB aggregate.
- https://github.com/tobymao/sqlglot/issues/8315: DuckDB GREATEST/LEAST NULL semantics lost in SQLite.
- https://github.com/tobymao/sqlglot/issues/8946: typed safe division loses zero guard.

The release tag v30.18.0 resolves to upstream commit
2e86ded7d0f6474e9041882058358616fb911464. Execution used the published
30.18.0 wheel, not a source build. cases/historical-results.json records all three
failures; cases/upstream-results.json records that all three pass on 30.36.0.
The third is a reproduction of the same missing-guard failure class on an earlier
version, not a checkout of the exact issue-report revision.
Issue examples are attributed in each evidence record. No upstream source files
were copied into this repository.

To reproduce historical results without changing the installed environment:

    python -m pip install --no-deps --target ../historical-sqlglot sqlglot==30.18.0

Place that directory first on PYTHONPATH, followed by this repository's src,
and run python -m migrationproof.upstream. Use a 20-second external process
timeout when automating this fixed-fixture runner. It is separate from the
restricted agent because it creates tiny in-memory fixture tables.

### Phase 1 snapshot (before the repository-repair agent)

At this stage these were historical engine reproductions, not autonomous source
repair cases, and they were not counted as qualifying submission cases. Phase 2
later produced full-checkout source-repair runs; their current evidence and
verification limits are listed in [the authoritative status report](inferathon-status.md).
The table agent now detects and repairs all three historical generated-SQL
snapshots on the same fixtures. For the extrema cases, repair uses fixes already
present in current SQLGlot; the division repair uses this project's typed rule.
This is a snapshot replay, not a full historical repository checkout and patch. The seven scalar
division regressions are smoke/regression coverage only.

## Outstanding work and blockers

SIE_API_KEY was absent in the execution environment during Phase 1, so live
retrieval and paid benchmark measurements were not run at that stage. Later live
SIE runs are indexed in [the current status report](inferathon-status.md). No key
was searched for or printed.

The remaining work at the end of Phase 1 was full repository checkout/patch cases,
broad SQL coverage beyond bounded fixtures, live controlled SIE ablations, real
usage/cost measurement, and competition qualification. Deterministic retrieval-
dependent rule routing and no-SIE/lexical replay comparisons were implemented.
The Phase 1 smoke benchmark records latency and pass status; token counts are
null.

Local validation: 36 tests passed. The saved historical no-retrieval replay
repaired 3/3 cases (about 3.0-3.5 seconds each). Lexical retrieval repaired 1/3
and refused two because the top evidence selected the wrong rule (about 1.9-2.9
seconds each). This small curated snapshot experiment does not establish a SIE
advantage. The missing-key SIE condition was not executed. Tested SDK 0.11.4,
pytest 9.2.0, Python 3.12.10, SQLite 3.49.1, DuckDB 2.0.1, SQLGlot 30.36.0.

Audit records omit SQL, data values, raw errors and credentials. The audit file
is local and append-only by convention, not tamper-evident. There are no tool
capabilities for shell, production connections, publication or deployment in the
agent. Those workflows and their approval UI are not implemented.

## Historical replay comparisons

    python -m migrationproof.replay --output benchmarks/historical-none.json
    python -m migrationproof.replay --mode lexical --output benchmarks/historical-lexical.json
    python -m migrationproof.replay --mode sie --output benchmarks/historical-sie.json

Use the same cases/corpus.json and case snapshots for each condition. The
retrieval corpus has two registered rules. Its retrieval ranking is part of the
measured behavior, including routing failures. No-SIE is unrestricted rule
selection; lexical and SIE conditions require matching top evidence. Timings
include process startup and verification, and are single local runs rather than
statistically powered results. Null token counts mean unmeasured, not zero.
