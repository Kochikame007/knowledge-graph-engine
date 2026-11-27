# Knowledge Graph Engine

An offline, file-based toolkit for building and querying application knowledge bundles. It uses Python 3.10+ and the standard library. Use Git to pin source repositories to commits. The [skill](.agents/skill/SKILL.md) documents the evidence and extraction workflow.

## Test the engine

```sh
python -B -m unittest discover -s .agents/skill/scripts -v
```

The tests create temporary fixtures. They need no target application checkout. The [GitHub Actions workflow](.github/workflows/kge-tests.yml) runs the same suite on Windows, Linux, Apple Silicon macOS, and Intel macOS when changes are pushed to `main` or `staging`. Once the workflow is on the default branch, you can also start it from the Actions tab.

## Run a synthetic demo

```sh
python -B .agents/skill/scripts/kg_poc.py init --output ./demo-output --app-code TEST-KGE --project mutual-fund
python -B .agents/skill/scripts/kg_poc.py seed-demo --output ./demo-output
python -B .agents/skill/scripts/kg_poc.py validate --output ./demo-output
python -B .agents/skill/scripts/kg_poc.py compile --output ./demo-output
python -B .agents/skill/scripts/kg_poc.py diagram --output ./demo-output
```

Explore the resulting graph with exact lookup, text search, one-hop neighbors, bounded traversal, or explicit paths:

```sh
python -B .agents/skill/scripts/kg_poc.py find --output ./demo-output --text account
python -B .agents/skill/scripts/kg_poc.py neighbors --output ./demo-output --node code:get-account-list --direction both
python -B .agents/skill/scripts/kg_poc.py paths --output ./demo-output --start code:get-account-list --target ext-api:ccp-list --direction out
```

## Analyze a public repository

Clone an explicitly selected Git repository separately. Pin it to the commit you want to inspect, then give the engine its local path. A GitHub-hosted runner can perform the same steps in a separate checkout. For source inspection, keep the checked-out project read-only and skip its build, installer, and scripts.

```sh
git clone https://github.com/OWNER/REPOSITORY.git ../source-fixture
git -C ../source-fixture checkout --detach FULL_COMMIT_SHA
python -B .agents/skill/scripts/kg_poc.py init --output ./knowledge-output --app-code TEST-FIXTURE --project fixture --repo ../source-fixture
python -B .agents/skill/scripts/kg_poc.py inventory --output ./knowledge-output
```

Inventory lists permitted files. Extracting a source-backed graph also requires reviewing source files and recording relationships, provenance, and coverage. The engine takes a local path and does not fetch URLs or perform semantic extraction on its own. The default CI workflow tests the engine and does not clone an external fixture.

See the [V2 task pack](knowledge-graph-engine-council-tasks-v2/knowledge-council-tasks/README.md) and [test evidence](knowledge-graph-engine-council-tasks-v2/knowledge-council-tasks/TEST-EVIDENCE.md) for implementation and platform status.
