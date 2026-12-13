# Studio setup

Use a trusted, writable clone on a single-user workstation with Python 3.12, Git, Node 22.12+ (tested with 24), npm and a default graphical browser. On Ubuntu install Python's venv support. On Windows make Python and npm available on PATH. Avoid an existing virtual environment from another operating system.

1. From the repository root run `./studio.sh` on Ubuntu or `.\studio.ps1` in Windows PowerShell. The first run downloads Python and npm dependencies. Later runs reuse local installations and rebuild the frontend. Leave the launcher running. Stop with Ctrl+C after jobs finish.
2. The browser opens automatically. Keep the launch URL private. Refreshing the same tab restores the selected execution. If the tab loses its session, restart the launcher. Ports 8765 and 8766 must be free on loopback.
3. **Overview → Guided demo** and **Workspace → Evidence replay** are available offline after setup. Select a repository case and its saved execution. Dialects are fixed by the case. Expand an activity row to inspect its recorded payload.
4. For fresh verification or engineering start Docker with Linux containers and build the trusted evaluator once from the root using `docker build -t migrationproof-eval:phase2 evaluator`. Refresh **Settings** to inspect the immutable image ID. Git must be able to fetch public GitHub commits without credentials. Studio uses the repository's restricted Git environment. The verification itself runs offline.
5. For live modes inject `SIE_API_KEY` privately into the launcher process environment before launch. Never use a Vite variable, paste a key into the UI or store one in a tracked file. The key indicator checks presence only. Use a separate provider-enforced allowance for a hard spending limit.
6. **Live SIE demonstration** fixes #8946 and submits up to three encodes and one score, with cache disabled and a 90-second retrieval deadline. Provisioning and polling may add HTTP requests. **Live engineering** uses DeepSeek via SIE Relay even with retrieval disabled. Budgets are 30 steps, three repair attempts and 1,800 seconds of agent time. Preparation is separate. See the [SIE guide](../sie-demonstration.md) for costs. Closing the tab does not cancel work.
7. **Verification → Re-verify in Docker** starts a fresh job for an eligible saved proposal. **Approvals** shows the exact diff and SHA-256. Only approve after review. New evidence and disposable checkouts live under `work/studio/<job-id>/`. Preserve any required evidence before cleaning these directories.

## Developer checks

Install the test extra into the project venv with `python -m pip install -c constraints.txt -e '.[studio,test]'` using the environment's Python. Run `python -m pytest -q -rs` and `python -m migrationproof.evidence`. In `studio/`, run `npm ci`, `npm run build`, `npx playwright install chromium` and `npm test` with the normal server stopped. Alternatively set `CHROMIUM_PATH` to the system Chromium executable. Playwright uses a temporary data directory, disables provider access and refreshes screenshots under this folder. Avoid committing workstation-specific screenshots unintentionally.

[Architecture](../architecture.md) · [Demo](../demo-runbook.md) · [Results](results.md)
