# Historical review of reported live failures before merging PR 9

This report is a 1 December snapshot. Later commits added DeepSeek runs and source
repairs; use [inferathon-status.md](inferathon-status.md) for current results. Keep
the diagnosis below as failure history rather than current status.

Reviewed 1 December 2026 against the screenshots in the chat, saved local benchmark
reports, and the implementation. No credentialed generation was performed during
this review. Historical reports were read without modification.

## Repeated records versus distinct causes

- Python import failure appeared in both the initial runner and a later direct
  `python -m` command. Both used the global Python rather than the installed
  virtual environment. The runner now selects the local virtual environment and
  checks imports; direct commands must still use `.venv/Scripts/python.exe`.
  The subsequent missing report file was a consequence of the failed import,
  not a second engine defect.
- The early silent benchmark recorded 12 `model_request_failed` outcomes for
  each of 8541 and 8315, plus three unsupported deterministic source-patch
  baselines per case. These are repeated observations of an undiagnosed failure
  boundary. Those reports lack the fields needed to equate them with a later
  truncation, HTTP error or timeout. Their underlying cause remains unknown.
- GLM truncation recurred: a SQL smoke failed at a smaller cap, later succeeded
  at 4096, while repository trials and the single-step repository probe still
  truncated at 4096. The 20:29 benchmark has two `finish_reason=length` records.
  SQL smoke success never established repository-agent compatibility. The
  later repository probe reported 4096 completion tokens and no tool call.
- The 20:44 benchmark has two request HTTP 400 records after PR 6 injected
  `reasoning_effort=low`. That was an implementation mistake: native-provider
  support was incorrectly assumed to imply gateway support. PR 7 removes the
  field; offline SDK transport tests and subsequent live calls show that
  specific rejection no longer occurs under provider_default.
- The bare Qwen route produced a different HTTP 400 after three successful
  reads, with input token counts 1451, 2776 and 3900. Its configured context is
  8192 tokens and requests reserved 4096 output tokens. Context overflow is a
  supported hypothesis, not a confirmed diagnosis: the saved error has neither
  a provider code nor a message identifying overflow. Do not classify every
  HTTP 400 as the earlier unsupported-field error.
- The larger Qwen profile first failed with SIEConnectionError/ReadTimeout
  before a read. The 150-second configuration subsequently completed 12 model
  decisions in about 33 seconds. This establishes that the latest run did not
  reproduce the timeout; it does not prove whether the earlier cause was cold
  start, generation latency, or a service problem.
- The latest run exhausted 12 decisions: five reads and seven finds, no patch.
  Its empty error field was a reporting defect, not successful completion.
  Observation hashes cannot establish that the repeated finds had identical
  arguments, because the old find observations omitted file/query identity.

## Consolidated changes on PR 9

The branch retains all earlier fixes and limits. It adds explicit step exhaustion,
find request identity, current/remaining step counts, a warning and stop for
repeated identical investigation results, and a stop for repeated deterministic
tool refusals. It removes the required-first-read instruction once an editable
file has actually been read, replacing it with phase-appropriate guidance.
Read-before-patch permission checks still apply to every provider. Offline tests
exercise inspection followed by a patch and independent verification, so the
new loop control must not prevent legitimate progression.

Existing regression tests cover unsupported gateway fields, truncated replies,
credential-safe diagnostics, SDK timeout forwarding, no generation retries,
permission checks, the one-call read-only probe, and repeated benchmark failures.
These are offline protocol/regression tests, not qualifying engineering cases.

## What is and is not established

There is no evidence that later fixes reintroduced the original import or
unsupported-field failures in the latest live run. Independent upstream baseline
verification still reproduces the defect while 58 upstream tests pass.
No live source patch has been proposed or independently accepted. Provider
availability and future model behavior cannot be guaranteed by local changes.
PR 9 addresses diagnosed feedback/reporting gaps; it does not resolve GLM's
reasoning budget or prove that Qwen can repair the case.

Do not merge on the assumption that all screenshots show one error, or that
138+ offline tests amount to a successful competition case. Keep comparative
runs on the same explicit model/profile, phase timeout, token budget and agent
budget. Changing model or profile is an experimental condition change; never
combine those trials into one retrieval comparison.

## Combined integration review

The SIE adapter's appended instruction is now phase-aware as well as the agent's
task message; it no longer tells an agent with completed source inspection to
keep investigating. Initial request timeout is part of model_settings, so a
comparative evaluation refuses timeout changes between conditions. The PowerShell
benchmark runner now forwards -WallSeconds to the same CLI scheduling budget.
Changing a process environment or opening a fresh terminal can still restore the
original GLM/30-second defaults; configuration changes are not silently persisted.

Review configuration used for the latest larger-context trial (not an automatic
fallback and not a claim that this model can repair all cases): provider=sie,
model=Qwen/Qwen3.8-27B-FP8:h100-256k-batch-no-spec,
reasoning_effort=provider_default, phase timeout=150 seconds, output cap=4096,
agent scheduling budget=600 seconds and patch attempts=2. Keep these fixed when
comparing retrieval modes. Do not pool the prior GLM and bare-Qwen runs.

An independent offline Docker recheck of all three pinned checkouts reproduced
the expected defects while unchanged upstream tests passed 58/58, 13/13 and
51/51. Those are baseline reproductions, not autonomous repairs. See
sie-support-evidence.md for the redacted provider questions and known limitations.
