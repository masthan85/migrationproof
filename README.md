## Infer-a-Thon project definition
Workflow: Data engineers migrate SQL transformations and reconcile results across engines.
Input: Public engineering repositories, SQL, schemas and regression tests.
Action: Use SIE retrieval to support migration, diagnosis and repair.
Proof: Independent execution, reconciliation and measured comparisons.

## Development setup
Python 3.12+ required. Run `python -m pip install -e ".[test]"` in a virtual environment. Set SIE_API_KEY privately in your environment and run `python -m migrationproof.sie`, then `python -m pytest`.

See [delivery plan](docs/plan.md). The restricted execution/repair engine and historical replay tests are implemented. Live SIE benchmarking and submission qualification remain unverified.

## Original introduction
# migrationproof
An autonomous AI-powered data migration and verification agent using Superlinked SIE to discover dependencies, migrate SQL pipelines, detect silent data discrepancies, repair defects and prove functional equivalence.

## Implemented engine
See [implemented phase and reproducibility](docs/implemented-phase.md) for supported queries, commands, evidence, and remaining blockers.
