# Phase 2 architecture and trust boundaries

The Phase 1 deterministic engine and its 36 tests are retained. Phase 2 adds a
separate reasoning workflow; it does not rename snapshot replay as repository
engineering evidence.

```mermaid
flowchart LR
    A[Pinned defective checkout] --> B[Isolated source and test copy]
    B --> C[Revision-aware index]
    C --> D[Lexical or BGE-M3 shortlist]
    D --> E[Optional Qwen3 reranking]
    E --> F[Provider-neutral reasoning model]
    F --> G[Restricted read / find / patch tools]
    G --> B
    B --> H[Offline Docker translator and upstream tests]
    H --> I[Candidate SQL only]
    I --> J[Separate trusted SQLite / DuckDB verifier]
    J --> F
    J --> K[Verified proposal and Git-style diff]
    K --> L[Explicit human approval bound to target and patch]
    L --> M[Apply reviewed files; no automatic commit or push]
```

## Reasoning and orchestration

`Reasoner` is a small protocol. The default `SIEModel` uses the installed
Superlinked SDK's `chat_completions` method with
`zai-org/GLM-5.3-Flash:relay`, reusing `SIE_API_KEY`. No second subscription is
required. This generic application default is distinct from the frozen
competition benchmark profile: saved live repair runs use
`deepseek-ai/DeepSeek-V4.1-Flash-1017`. No new live call was made during release
validation. Native function-call names, JSON arguments, evidence IDs and types are
validated before the independent dispatcher checks actual file/SQL permissions.
Exactly one call is accepted per response; unknown, parallel, duplicate-key,
malformed and truncated calls fail closed. The exposed tool schema is narrowed
to the current task's capabilities. Native calls are proposals, never direct SDK
tool execution. Text-only JSON decisions are supported as a validated fallback.

`ChatModel` remains an optional provider-neutral Chat Completions-compatible
transport selected with `MIGRATIONPROOF_REASONING_PROVIDER=chat`. Other providers
can implement the protocol without changing the agent. That optional transport
requires HTTPS except for explicit loopback endpoints and refuses redirects.
Both adapters bound input/output budgets and timeouts and sanitize provider
errors. Model identity, observed token counts, per-call latency and safe
provider-reported SIE credits are audited. Missing usage is not invented.

The model returns a validated JSON decision: read, literal find, retrieve, propose
SQL, propose file edits, verify, or stop. The dispatcher grants no shell, general
network, deployment, approval, database connection, or branch-management tool.
It rejects fabricated evidence references. All file and retrieval content is
marked as untrusted data in the system policy. Prompt wording is not the security
boundary: path capabilities, SQL allowlists and container restrictions enforce it.

Default budgets are 12 steps, 3 candidate verification attempts, 24,000 context
characters, 2,048 output tokens per model call, and a 180-second trial deadline.
Supported verifiers receive the deadline, and calls have their own limits.
Generic third-party protocol implementations must honour their own call timeout.
Context limits are characters, not a claim of identical tokenizer counts.

## Repository evaluation

The three registered candidates use SQLGlot's exact defective release commit
`2e86ded7d0f6474e9041882058358616fb911464`. Preparation fetches that commit
shallowly without branches, tags, solutions or future commits. The source checkout
must be clean. Each trial copies tracked runtime files into a new directory;
Git history, hidden files, large non-runtime assets and binary images are omitted.
The complete pinned checkout is retained separately. Only manifest-listed source
files are editable; upstream tests and evaluator code are not editable.

Docker must already be available locally. The operator builds the evaluator
image, then supplies its immutable `sha256:` image ID. Runtime image pulls are
disabled. Containers have no network, no Docker socket, no API-key environment,
a non-root user, read-only repository/evaluator mounts and root filesystem,
512 MB memory, one CPU, 128 processes, a 64 MB temporary filesystem, dropped
capabilities and no new privileges. Output is capped at 256 KB and timeouts clean
up the container. Dependencies are installed during the explicitly requested image
build, not during agent actions. The Dockerfile base is pinned to the digest
observed during the real evaluator build; reports also retain the resolved image ID.

Upstream Python code is untrusted. Its container emits only candidate SQL, never
a trusted success assertion. Host-side validation executes that SQL in fresh
restricted database processes and compares typed results to the source engine.
The expected queries, fixture data and oracle remain outside the agent workspace.
The original upstream regression modules must also pass. This is finite-case
verification, not a mathematical proof for all possible SQL and data.

Case probes are derived from public issue reproductions. They are not falsely
described as pre-existing upstream tests that already failed. The original
upstream regression suites may initially pass; the external behavioral probes
expose the reported defects. Passing changed upstream expected-output tests is
not silently waived: if a valid patch needs upstream test updates, this strict
evaluation will leave it unresolved for human review.

## Retrieval and measurement

The index records repository, full revision, path, line range, stable chunk ID
and Python import dependencies. It reads explicit public files only. Source,
tests and documentation are indexed at the defective revision. No issue solution
text, known patch, future revision or evaluation oracle is supplied as context.
Pretrained model knowledge cannot be excluded; this is an evaluation limitation.

Retrieval has configurable chunk, shortlist, top-k and context budgets. Embedding
and reranking modes now retrieve initial context before the first reasoning
decision, so the supporting capability is actually used even when the model does
not explicitly request a search. Further searches remain available within the
step budget. Public failure details include emitted SQL, schema, typed comparison
counts and safe error-class names. The audit stores hashes of those details,
not their SQL or data values.

Embedding and reranking caches include model identity, revision/content identity and query.
Evaluation namespaces caches by mode and trial. Reusing the same cache directory
across separate runs creates a warm-cache experiment; cache-hit events disclose it.
Use a new `--cache` directory for a cold run. BGE-M3 and Qwen3 remain the defaults.
The SDK's NumPy embeddings are normalized to JSON-compatible lists.

Logs retain provider-reported tokens and integer/decimal credits when present.
Unreported costs remain null; no USD conversion or invented pricing is used.
Hash-linked action records retain model identity, tokens, evidence IDs, action
names and verification outcomes, excluding raw prompts, data, patches and
exception bodies. Public candidate SQL and diffs are separate review artifacts.
The hash chain detects changes relative to a retained terminal hash; it is not an
externally anchored immutable audit service.

## Human approval

The agent accepts isolated repositories only. `ApprovalAuthority` issues
single-use, in-process capabilities after an explicit operator confirmation,
bound to both the exact edit digest and target fingerprint. A stale, changed or
reused approval fails. The model has no authority object or approval tool.
`apply-reviewed` requires explicit approval, the SHA-256 of the reviewed diff,
a pinned evaluator image, a matching case revision, a clean target and an
unchanged target fingerprint. It reconstructs the diff and reruns the independent
verifier in a fresh isolated copy before applying approved files. It never commits,
pushes, merges or deploys them.
