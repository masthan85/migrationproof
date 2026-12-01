# Delivery plan
- Dec 1: validate live SIE and pin a public upstream repository revision; identify three historical migration defects.
- Dec 2: index relevant code and compare lexical retrieval against SIE embeddings/reranking.
- Dec 3: implement isolated migration execution with source/target engines.
- Dec 4: independent verification, bounded repair, approvals and audit trail.
- Dec 5: run three real cases and an unsafe action refusal; measure retrieval, tokens, latency and accuracy.
- Dec 6: reproducibility, demo and submission preparation.
- Dec 7: submit before confirmed organiser cutoff.

## Architecture
Public repository -> parse and chunk -> SIE retrieve/rerank -> reasoning agent -> restricted tools -> independent reconciliation -> repair or verified patch.

## Safety requirements
No production connections, arbitrary shell execution, destructive actions or shared branch writes by the agent. Isolate workloads, disable external database access, use explicit approvals and record actions. These are requirements, not implemented controls.

## Evidence gaps
No verified upstream cases yet. No live credentials or benchmark measurements. Compare identical cases with the same reasoning model and controlled context budgets. Preserve upstream commit IDs and licences. Synthetic smoke tests are not real cases.
