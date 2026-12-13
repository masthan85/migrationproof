# Architecture

MigrationProof keeps the reasoning model, the code under repair and the verifier in separate trust zones. The model only proposes actions. Deterministic code decides whether an action is allowed, the repository's own code runs only inside an offline container, and trusted host code decides whether a repair is correct. A change reaches a target checkout only after a person approves the exact diff.

## Studio boundary

The launchers build Vite assets and serve them through the same FastAPI process as the API. React, TypeScript, Tailwind and the local shadcn-style Radix button implement the workspace. Monaco and its worker load locally on demand. The split view reconstructs both sides of each changed hunk. Approval displays the literal unified diff. Recharts plots chronological measurements from the 11 repository runs.

- `src/migrationproof/studio.py` owns the process session, exact Host and Origin checks, bounded schemas, one active job and authenticated SSE. A random launch capability travels in the URL fragment, is removed from history and stays in tab session storage. Requests carry it in a custom header. Static assets require no credential. No CORS, remote binding, interactive API docs or user-supplied paths are enabled.
- `studio_engine.py` resolves IDs against three manifests and server-owned reports. It uses the existing preparation, agent, bounded demonstration, Docker verifier, proposal verification and reviewed application functions. The evaluator probe is copied using the isolated copy helper for read access by container UID 65534. The worker holds a second loopback port for host-wide Studio exclusion.
- `GET /api/state` returns reports and current execution. `GET /api/health` checks local prerequisites without inference. `POST /api/jobs` accepts a typed operation. `GET /api/events/{id}` streams real adapter milestones, retrieval events and agent audit checkpoints, then a null completion frame. Fetch streaming permits header authentication. A reconnect rebuilds the activity list from the start. Terminal reports are written atomically. Original benchmarks remain read-only.
- Only live modes can invoke SIE. Paid confirmation applies to one operation. The model configuration follows the DeepSeek settings in the case runner. Backend-only credentials are excluded from the launchers' build steps and browser process, and the server suppresses logs and scrubs key values from output. No API accepts a provider URL, shell command, checkout, edit, report contents or Docker arguments.
- The API blocks known rejected proposals and validates the reviewed SHA-256. The existing application routine checks the target fingerprint, reconstructs the edits, compares the diff, runs isolated verification again and issues a one-use approval for the disposable target. No Studio operation commits or pushes. The refusal demonstration calls that same routine without approval.

See [Studio setup](studio/README.md) and [validation boundaries](studio/results.md).

## System overview

```mermaid
flowchart LR
    subgraph Inputs
        CASE[Case manifest<br/>cases/repository/*.json]
        UP[Public upstream repository<br/>pinned revision]
    end
    subgraph Host["Host process (trusted)"]
        PREP[prepare<br/>shallow fetch of one commit]
        COPY[Isolated copy<br/>tracked runtime files only]
        TOOLS[Repository tools<br/>read, find, patch]
        RET[Retrieval<br/>lexical, BGE-M3, Qwen3 rerank]
        AGENT[Agent loop<br/>budgets, dispatcher, audit log]
        VER[Verifier<br/>typed SQLite and DuckDB checks]
        REPORT[Report and diff<br/>benchmarks/]
        APPLY[apply-reviewed<br/>exact-diff approval]
    end
    subgraph SIE["Superlinked SIE (external)"]
        LLM[Reasoning model<br/>DeepSeek V4.1 Flash via Relay]
        EMB[Embeddings and reranking]
    end
    subgraph Box["Docker evaluator (untrusted code, no network)"]
        PROBE[probe.py<br/>translates fixed queries]
        UNIT[Upstream regression modules]
    end
    CASE --> PREP
    UP --> PREP --> COPY --> TOOLS
    COPY --> RET
    RET <--> EMB
    AGENT <--> LLM
    AGENT --> TOOLS
    AGENT --> RET
    AGENT --> VER
    VER --> PROBE
    VER --> UNIT
    PROBE -->|candidate SQL only| VER
    VER -->|aggregate result| AGENT
    AGENT --> REPORT --> APPLY
    APPLY -->|re-verify, then write| TARGET[(Target checkout)]
```

The diagram shows the repository repair path. A smaller SQL-level engine, described at the end, shares the execution and verification code.

## Components

| Module | Responsibility |
| --- | --- |
| `phase2.py` | Command-line entry point: `prepare`, `index`, `run-repository`, `probe-repository`, `evaluate-repository`, `verify-proposal`, `apply-reviewed`, `run-sql` and `evaluate-sql`. Writes every outcome, including refusals, as a JSON report. |
| `case_runner.py` | Loads and validates case manifests, prepares pinned checkouts, and runs the Docker verifier with regression accounting. |
| `repository_tools.py` | File capabilities, isolated copies, ordered edits, reviewable diffs and single-use approval capabilities. |
| `orchestration.py` | The agent loop, budgets, the tool dispatcher, verifier feedback filtering, the SQL verifier and the hash-chained action history. |
| `reasoning.py` | Model adapters: SIE (default), a Chat Completions transport and Anthropic. Validates native tool calls and keeps provider errors safe to log. |
| `context.py`, `sie.py`, `retrieval.py`, `indexing.py` | Revision-aware indexing, lexical search, SIE embeddings and reranking, and retrieval caches. |
| `execution.py`, `safety.py`, `verification.py` | Restricted SQL execution in fresh processes, the SQL allowlist and the typed, duplicate-aware result comparison. |
| `evaluation.py`, `measurements.py` | Controlled comparisons across retrieval modes, and run metrics such as model calls, tokens, latency and SIE credits. |
| `evidence.py` | Offline check of saved reports: audit hash chains and diff integrity. |
| `safety_demo.py`, `provider_contract.py` | Offline safety controls, and a two-file contract used to qualify a reasoning model before case runs. |
| `agent.py`, `repair.py`, `replay.py`, `upstream.py`, `benchmark.py`, `audit.py` | The original SQL-level engine and its replay, upstream-reproduction and benchmark tools. |
| `evaluator/` | The Docker image definition and `probe.py`, which runs inside the container. |

## Data flow for one repair

1. **Prepare.** `prepare` creates an empty Git repository and fetches exactly the pinned commit, with no branches, tags or later history. `validate_checkout` then requires the checkout to be clean and at the manifest's revision.
2. **Isolate.** Each run copies the checkout's tracked files into a fresh temporary folder. It leaves out hidden paths (including `.git`), images, gzip archives, PDFs and files over 500,000 bytes, and stops at 20 MB in total. The agent only ever works on this copy.
3. **Index and retrieve.** For retrieval modes, the readable files are chunked with revision, path and line provenance. `lexical` uses a local scorer. `sie_embeddings` shortlists with BGE-M3, and `sie_rerank` adds Qwen3-Reranker-0.6B. Initial evidence is retrieved before the model's first decision. The defaults allow 512 chunks of 3,000 characters, a shortlist of 8, a top 4 and 12,000 characters of context.
4. **Reason and act.** The agent loop asks the model for one decision at a time and checks each one before anything runs. [The agent](agent.md) describes this in full.
5. **Verify.** Any candidate patch goes to the verifier, described below. The model receives only an aggregate outcome.
6. **Report.** The run writes a JSON report and, if source files changed, a `.diff`. The report holds the outcome, budgets, model settings, usage and credits, retrieval events, the full verifier details and the hash-chained action log.
7. **Approve and apply.** `apply-reviewed` takes a verified report, the SHA-256 of the diff the operator reviewed, and an explicit approval flag. It rebuilds and re-verifies the patch in a fresh copy before writing the target.

## Trust boundaries

| Zone | What it may do | What enforces it |
| --- | --- | --- |
| Reasoning model | Propose one action at a time: read, find, search, patch, verify or stop | The dispatcher accepts only listed actions with validated arguments. Prompt wording is not the boundary. |
| Repository tools | Read manifest-listed files; edit only listed source files in the isolated copy | Path checks refuse traversal, hidden paths, links, junctions and unlisted files. Edits must match exactly one existing passage. |
| Upstream code under test | Run inside the evaluator container and print SQL translations and test output | No network, read-only file system and mounts, a non-root user, all capabilities dropped, 512 MB of memory, one CPU, 128 processes and a 64 MB temporary file system. Output is capped at 256 KB. |
| Host verifier | Execute translated SQL and decide pass or fail | It runs on the host, outside the agent's workspace. Each query gets a fresh process with an allowlisted SELECT subset and in-memory databases. |
| Operator | Approve one exact diff for one unchanged target | The approval is a single-use in-process capability bound to the patch digest and the target fingerprint. The model has no access to it. |

Containers receive no API keys: the verifier passes only `PYTHONPATH` and `PYTHONDONTWRITEBYTECODE`, and Git and Docker run with a minimal environment of `PATH` and the Windows temporary and profile variables.

## Verification

The verifier decides success. A repair is accepted only if all of the following hold.

- **Hidden issue-derived probes.** Inside the container, `probe.py` translates a fixed set of queries with the patched SQLGlot. For the extrema cases these are `MAX`/`MIN` or `GREATEST`/`LEAST` with two to five arguments; for the division case they are `a/b`, `b/a` and `(a+b)/b`. The container only emits SQL text and has no authority to declare success.
- **Typed execution on the host.** Each source query and its translation run in fresh SQLite and DuckDB processes against a 36-row fixture. The fixture covers every NULL pattern over five integer columns, plus ties, duplicate rows, zero and mixed signs. Results are compared as typed multisets that preserve duplicates.
- **Upstream regressions.** The case's regression modules run unchanged with `python -m unittest` in the container. The suite must pass in full, or fail only on assertions the manifest lists as superseded by the upstream fix (#8315 lists two PostgreSQL assertions rewritten by SQLGlot PR #8320). Superseded failures are reported as exceptions and never counted as passes. Any other failure, and any error, rejects the repair.

`Verification.accepted` also requires the verifier to be available. A missing container, a timeout or unreadable probe output is never treated as success. This is finite-case verification against chosen probes and the upstream suite, not a proof of equivalence for all SQL and data.

## Approval and application

`apply-reviewed` refuses unless all of these hold:

- the approval flag is set, and the report, target and pinned image are named;
- the report's status is `verified_repair` at the case's revision;
- the reviewed digest matches the report's patch;
- the target is clean, pinned and unchanged since the run.

It then:

- rebuilds the edits in a fresh isolated copy;
- confirms that the diff is byte-identical;
- runs the full verifier again;
- checks the target once more, and only then writes the approved files.

It never commits, pushes, merges or deploys. A second attempt on the same target is refused, because the target is no longer clean and unchanged.

## Audit and evidence

Every agent action is appended to an `ActionHistory`. Each event carries a sequence number, the previous event's hash and its own SHA-256 over canonical JSON. Events hold action names, model identity, token counts, evidence IDs and verification outcomes. They hold hashes of observations rather than raw prompts, data, patches or exception text.

`python -m migrationproof.evidence` recomputes every saved chain and checks each report's diff hash and its sibling `.diff` file. The chain makes later edits to a saved report detectable; it is not an externally anchored audit service.

## Design decisions

- **The verifier, not the model, declares success.** An early #8315 patch passed visible probes but was wrong. Since then, probe details stay out of the model's context, and the probes cover two to five arguments and every NULL pattern.
- **Superseded assertions are explicit exceptions, never passes.** A correct #8315 fix must break two upstream assertions that upstream itself rewrote. Listing exactly those, with the upstream pull request, keeps every other failure fatal.
- **Untrusted code emits SQL only.** The repository's code could print anything, so its container never reports pass or fail for the probes. Trusted host processes execute and compare.
- **One process per query.** Each probe query runs in a newly started interpreter with an allowlist and in-memory databases, so a misbehaving query cannot affect another. The time limit currently includes interpreter start-up; see [limitations](limitations.md).
- **Only gateway-supported request fields.** Sending `reasoning_effort` to the SIE gateway caused HTTP 400 errors, so the adapter sends only documented fields and leaves effort to the provider.
- **DeepSeek V4.1 Flash through SIE Relay.** The recorded runs used this model. The quality-check branch aligns the application and runner defaults with it. GLM-5.3-Flash exhausted its output budget before calling a tool on repository tasks. Qwen3.8-27B profiles hit request errors, read timeouts or repeated investigation. DeepSeek completed the provider contract and the case runs.
- **Read before patch, then patch or stop.** Patching unlocks only after an editable file has been read. After a rejected patch or repeated identical investigation, the model may only patch or stop, so the remaining budget goes on correction rather than more reading.
- **Saved evidence is checkable offline.** Reports, diffs and audit chains can be checked without Docker, keys or model calls, so anyone can confirm the integrity of what is claimed.

## SQL-level engine

The original engine (`python -m migrationproof`, `agent.py`, `repair.py`) repairs single generated SQL statements. It works over up to four typed in-memory fixture tables, uses the same restricted execution and typed comparison, and can choose a registered repair rule from retrieval evidence. `replay.py` replays three historical SQLGlot output snapshots, and `upstream.py` checks the three issue reproductions against the installed SQLGlot. It is retained for regression coverage and comparison; the repository repair path above is the product.
