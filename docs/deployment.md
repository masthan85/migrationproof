# Deploy and demonstrate MigrationProof

Run one operator job at a time on a dedicated Docker host. The orchestrator is a host-native Python CLI with short-lived evaluator containers. Docker daemon access grants substantial host authority. Limit it to trusted operators on this machine. Model-proposed code runs in the evaluator, which receives a read-only copy of approved inputs, no network, no credentials and no Docker socket.

```mermaid
flowchart LR
  A[Operator and pinned checkout] --> B[Host Python orchestrator]
  B --> C[Private per-run workspace]
  C --> D[Read-only staged input]
  D --> E[UID 65534 offline evaluator]
  E --> F[Host SQLite and DuckDB probes]
  F --> G[Private evidence and public summary]
  G --> H[Human reviews exact diff and digest]
  H --> I[Reverify before disposable apply]
```

The evaluator is limited to one CPU, 512 MiB memory, 128 processes and a 64 MiB temporary filesystem. Its root filesystem is read-only, capabilities are dropped, and privilege escalation is disabled. The public SQLGlot source copy is accessible to the evaluator UID inside the mount; the outer host directory is private. Host SQL probes have separate worker and time limits. Docker-capable host operators are trusted. The application exposes no listening port.

## Installation and startup

For the competition demo, check out `v0.1.0-rc.3` at `637991a`. See the [evidence manifest](deployment-evidence.md). Install Git with SHA-256 repository support, Python 3.12 and Docker Engine on Ubuntu or Docker Desktop configured for Linux containers on Windows. Run the following from the repository root. Setup needs package registry access; the evaluator build uses the pinned base image and a package download. Repository preparation fetches an exact public SQLGlot commit. Offline verification refers to execution without a model service and to the evaluator's disabled network.

**Ubuntu**

```sh
sh scripts/setup.sh
docker build -t migrationproof-eval:phase2 evaluator
.venv/bin/python -m migrationproof.doctor
.venv/bin/python -m migrationproof.deployment --workspace work --evidence work/evidence
.venv/bin/python -m migrationproof.evidence
```

**Windows PowerShell**

```powershell
.\scripts\setup.ps1
docker build -t migrationproof-eval:phase2 evaluator
.\.venv\Scripts\python.exe -m migrationproof.doctor
.\.venv\Scripts\python.exe -m migrationproof.deployment --workspace work --evidence work/evidence
.\.venv\Scripts\python.exe -m migrationproof.evidence
```

The doctor returns exit 0 with `ready: true` when the runtime, packages, Git, the expected local Docker daemon, local evaluator image and writable directories are available. Missing SIE credentials are normal for this demonstration. Check `checks` on exit 2. For a path-length error use a shorter workspace such as `C:\mp\w`. For an unavailable image, build it on the same daemon used by the verifier.

## Demonstration and evidence

1. Show the doctor output and evaluator image ID. The CLI starts a new evidence directory and disposable workspace for every run.
2. Open a prepare report. It records SQLGlot revision `2e86ded7d0f6474e9041882058358616fb911464`. The orchestrator checks each saved proposal's revision, fingerprint and exact diff.
3. Show the three accepted cases and the failed `004805` rerank in `summary.json`. The negative control must fail with `typed_results_differ` while regressions satisfy their documented policy. An unavailable verifier fails the demonstration.
4. Inspect `offline-safety.json` for the refused shell tool, unapproved edit and hash-chain check. The missing-approval and wrong-digest attempts also leave the Git target clean.
5. Demonstrate a simulated outage with the project interpreter: `python -m pytest -q tests/test_deployment.py -k provider_refusal` and `python -m pytest -q tests/test_orchestration_time_limits.py -k timeout_is_retried_once`. Use the virtual-environment Python path shown above. These tests inject errors locally.
6. For a live human decision, append `--review` to the deployment command. Read the displayed patch and digest. Type its digest only if you approve it. The apply command verifies the same diff on another isolated copy before touching the disposable target. An empty response declines. Windows also retains its original `.\scripts\run-safety-demo.ps1` workflow.

The public summary has an execution ID, pinned revisions, image, per-case verdict and duration, model-call count, regression totals, exceptions and approval outcome. Full local reports contain private fixture and assertion details. The hash-chained action history serves as an integrity check on the recorded sequence; there is no external timestamp or anchor. Live-agent reports carry model identity, retrieval mode, observed token and credit usage, action timings and attempts when available. Missing usage remains unknown. The deployment replay has zero inference calls; its elapsed time measures verification, not repair generation.

## Interruption and restart

Ctrl+C stops the foreground CLI. Handled interruptions return 130. Completed deployment reports remain in the execution's evidence directory. The deployment command removes its generated temporary workspace on normal or handled exit. Single repository runs checkpoint the action history; a hard kill may leave the last checkpoint marked running. A completed JSON report is written by replacement after its diff. A full disk can prevent even the error report from being written.

After a crash, preserve the evidence, confirm the recorded process is gone, and inspect `docker ps -a --filter name=migrationproof-`. Identify the specific orphan container before using `docker rm -f CONTAINER_ID`. Discard only the affected disposable workspace. Never resume an interrupted apply against a shared target. Restart with a fresh checkout, new output path and new approval. An interrupted multi-file write is not a crash-safe transaction. Historical or running reports cannot authorize a new apply.

Run the low-level phase2 CLI with a distinct workspace, cache and output filename per execution. The portable deployment command allocates fresh directories automatically. The supported operating policy is one job per host. Concurrent isolated-copy and complete-file replacement are tested; host-wide scheduling, coordinated shared-target mutations, and multi-tenant capacity are unverified.

After a successful demonstration the process exits and its scratch tree is removed. Retain the printed evidence directory; restrict access to full reports. If the local evaluator is no longer needed, run `docker image rm migrationproof-eval:phase2` in either shell. A tagged image can be rebuilt on demand. No global Docker prune or workspace-wide deletion is required.
