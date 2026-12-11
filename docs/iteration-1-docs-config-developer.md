# Cited repository declarations and mixed overview

Implementation `dd262860f297d8f3d06fe5ff5cb59d672def0810`, tree `0e3a6b56c5d869b0a602c81ce99b881fb759a623`. Accepted Go baseline `13f98f7d32ccde637b14e0026d6cb081c6315ada`.

The ordinary `go-graph build` emits `declarations.json` alongside `bundle.json`, `summary.json` and the offline `viewer.html`. The versioned declarations artifact binds to the exact base revision, commit and tree. It carries typed directed relationships, evidence with exact pinned line spans and digests, and distinct linked, external, ambiguous, protected and unresolved references. The existing Go bundle, schema and graph-only read commands retain their contract. The mixed view opens with real relationships, and its legend and inspector expose type, source name, context, direction and evidence. Search covers the full artifact and expansion is bounded.

## Developer verification

```powershell
$env:PYTHONPATH='.;tests/v5;demo-output/clock-tree-sitter-trial/deps'
$env:GIT_CONFIG_COUNT='0'
python3.14 -B -m unittest test_local_go_declarations test_local_go_coverage test_local_go_graph test_local_go_answer test_local_go_reader test_source test_evidence test_query test_compiler test_explorer test_extraction test_declarative_acquisition
python3.14 -B docs/iteration-0-schema/validate_minimal_repository.py
(Get-Content -Raw kge_v5/local_go/viewer.html).Split('<script>')[1].Split('</script>')[0] | node --check -
git diff --exit-code 13f98f7 dd26286 -- docs/iteration-0-schema/minimal-repository.schema.json .github/workflows
```

All 100 regressions passed on Windows with the existing local Git fixture transport and junction creation available. The sandbox-only attempt reported two setup errors at those fixture boundaries. The controls cover nested list and quote fences, ambiguous anchors, protected and unsupported input, dynamic workflow targets, duplicate local action metadata, and refusal of a forged reference target. The legacy schema validator passed 22 controls. The ordinary fabricated CLI build added 37 nodes and 35 edges. Git blob extraction during the Developer replay rehashed all 32 citations. Docs represented 2 of 2 tracked files, modules 2 of 2 and workflows 2 of 3. The remaining workflow used unsupported syntax. The controlled Clock rebuild retained byte-identical `bundle.json`.

The fabricated Edge replay verified all four first-view categories, real directed links, full versus visible counts, full-catalog lookup, selection of a cross-file edge with its exact digest, keyboard focus transfer and expansion. Resource Timing showed zero HTTP(S) resources. The pinned fabricated source is `ad06dc73eb7ce891ee1274091a61c5a6ffe5d967`, tree `aa2053bdf89f9ee5450ebf2260749053acd09c65`. Results, `mixed.png` and `fabricated/viewer.html` are under `demo-output/iteration-1-declarations-dev-dd26286/`. [Verification record](../demo-output/iteration-1-declarations-dev-dd26286/verification.json)

Markdown covers the bounded heading and single-line explicit link subset. Module directives are declarations, with no dependency resolution. The Actions subset inventories workflow and job declarations and local file references. Dynamic or unsupported forms can be withheld. Relationship proofs bind static declarations and their destinations. Workflow execution and deployment state are outside the proven facts. [Operator instructions](iteration-1-go-repo-graph-operator.md#inspect-repository-declarations)

## Independent go-git replay

Use the existing clean approved checkout and pinned Tree-sitter dependencies described in the operator instructions. The held-out checkout was reserved for QE. Run the ordinary build from the exact implementation commit.

```powershell
python3.14 -B -m kge_v5 go-graph build --checkout $checkout --commit ad9a3a542e845d368853848ef5a2de9ec1f79b1a --include-tests --include-examples --target linux/amd64 --go-release 1.24 --tag sha256 --output demo-output/go-git-declarations-qe
```

Check the exact tree `c9ca74a889dd9cc0f9a7ae421865afdd927f1ed4`, compare `bundle.json` to the accepted artifact by digest, and independently rehash representative declarations and relation citations from each category. Record stage and unresolved counts, confirm the mixed view and exact inspector direction in offline Edge, and rerun the accepted graph-only Go queries. [Accepted coverage baseline](iteration-1-go-coverage-and-explorer-qe.md#measured-coverage-and-identity)

## Vocabulary correction

`summary.json` now exposes `declarations.vocabulary` with the declaration schema version, ten supported node kinds and eleven predicates with directed endpoint kinds. It derives all entries from the validator's endpoint map. The summary field keeps the original declaration revision and graph bytes intact.

```powershell
$env:PYTHONPATH='.;tests/v5;demo-output/clock-tree-sitter-trial/deps'
$env:GIT_CONFIG_COUNT='0'
python3.14 -B -m unittest test_local_go_declarations test_local_go_graph
```

All 13 focused tests passed. The normal CLI fixture advertises `NEEDS` and `REPLACES` with their exact allowed endpoint kinds while emitting neither predicate. Before-and-after CLI builds on the same fabricated checkout, using `dd26286` and the correction, produced byte-identical `bundle.json`, `declarations.json` and `viewer.html`. Removing the new vocabulary field made the parsed summaries equal. For the independent replay, compare those three files to the prior `dd26286` outputs from the exact go-git profile above and verify the summary field against the complete validator vocabulary. Developer reused the prior browser evidence based on viewer byte parity. The real go-git checkout was reserved for QE.
