# Iteration 1 cited-answer Developer checkpoint

Implementation `64141405eab7e5a80aa1925c587b7824878526d8`, engine tree `4123b8b1c4a31e2dc1ac452c4e9c32b783f9c73f`. The approved read command consumes the existing validated minimal bundle and compares its computed revision to the trusted requested pin. [Scope](iteration-1-chi-cited-answer-follow-up.md) · [Operator commands and read contract](iteration-1-go-repo-graph-operator.md#read-a-cited-answer)

## Independent replay entry points

```powershell
$env:PYTHONPATH = '.;tests/v5;demo-output/clock-tree-sitter-trial/deps'
$env:GIT_CONFIG_COUNT = '0'
python3.14 -B -m unittest test_local_go_answer test_local_go_graph test_source test_evidence test_query test_compiler test_explorer
python3.14 -B docs/iteration-0-schema/validate_minimal_repository.py
$bundlePath = 'demo-output/iteration1-qe/chi-80e4238/checkout/bundle.json'
$revision = 'rev:8cf71aa4b9bd8576d92422e3e2e7b70f1bc51d47cd5cdb3c725190df06dd9f93'
python3.14 -B -m kge_v5 go-graph answer $bundlePath --revision $revision path $seed $target --depth 3
python3.14 -B -m kge_v5 go-graph answer $bundlePath --revision $revision callers $target --file $relativePath
python3.14 -B -m kge_v5 go-graph traverse $bundlePath $seed --direction outgoing --relation CALLS --depth 1
python3.14 -B -m kge_v5 go-graph answer $bundlePath --revision $revision runtime
```

For a target-free outgoing request, the existing traversal command accepts only the seed and returns the original edges and citations. Its legacy `truncated` flag includes matching edges beyond the requested depth. If a target-free packet needs an explicit complete-one-hop result, use `kge_v5.local_go.bundle.traverse(document, seed, direction="outgoing", relation="CALLS", budget=TraversalBudget(depth=1), depth_is_scope=True)` and verify the returned revision against the frozen revision before using the packet. This limits the scope to direct calls and reserves truncation for budget omissions within that scope. The cited `callers --file` mode applies its exact caller citation file before budgets and echoes both the file and completeness in the result.

## Developer validation

- All 50 focused and compatibility tests and 22 unchanged schema checks passed. Fabricated controls check full path continuity, reverse orientation, multiple routes and cycles, parallel call occurrences, file scope before limits, resource bounds, missing nodes/files, static no-match and runtime abstention. The trusted revision rejected omitted hops, fabricated endpoints and altered or swapped citations. Bundle validation rejected missing evidence.
- The accepted Chi bundle rehashed to SHA-256 `b3bdf3f651ab009e7a1d373d5befa551b4decd35e283ebf9be907acd10dc0e63`. An artifact-derived two-hop path returned the same canonical ordered chain from either end. A file-scoped target returned both in-scope call edges at their exact citations. The read also exercised bounded callers, target-free outgoing traversal, scoped no-match and runtime unknown. Every result named the accepted revision and snapshot. [Developer packet replay](../demo-output/iteration-1-go-dev-6414140/artifact-read.json)
- The schema, graph, prior benchmark artifacts and GitHub workflow files stayed intact. Developer used fabricated fixtures and the accepted bundle only. The independent benchmark reference, raw model replies, scoring and any rendering remain separate from the canonical answer packets and belong to QE's one integrated gate.
