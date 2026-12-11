# Iteration 1 Go graph Developer checkpoint

Implementation `fae26c7552a6d4cc3ed430b2396df684667dfaae`, engine tree `0d72fc7b5dde47507b126a41792f0ca75cbc91b9`. This checkpoint implements the [approved scope](iteration-1-go-repo-graph.md). The [operator guide](iteration-1-go-repo-graph-operator.md) gives the normal CLI, exact URL fetch and offline traversal syntax, dependency setup, wheel hashes and coverage contract.

## Frozen validation

- 40 focused and compatibility tests passed. The normal CLI used a fabricated Git checkout with a changed worktree, preserved its state, exported two identical sets and traversed every emitted node after the checkout was detached. Synthetic proof covered same-package, same-receiver and in-module calls, with withheld controls for shadowing, duplicate definitions, a same-name alternate receiver, incomplete packages and tampered citations or proof. URL tests examined anonymous HTTPS arguments, strict validation and exact returned-pin rejection. A disposable local Git transport exercised the real exact-commit fetch, detached HEAD and snapshot check.
- The neutral unchanged-schema runner passed 22 checks. The SHA-256 of the committed schema bytes is `154fb8da4975f65dfb8d064ef8d990051ebb3198eb05ea8e3fccaf5e813bde2b`. Node accepted the viewer script, and the CLI test checked that its embedded data equals the exported bundle and pins.
- The retained Clock checkout at `fa525c8ac4e629b5385b7b6546d69e0e7de0560e` and tree `24ab2cc73744b3dcd0436d48fa0424bfccdb1c4d` remained clean. Two builds produced byte-identical bundles, summaries and viewers. They emitted 2 ordinary Go files, 48 symbols, 48 declaration edges and 14 supported call edges. Coverage flagged 127 call candidates outside proof. All 61 distinct citation digests rehashed from exact Git objects.
- `(*Mock).Sleep → (*Mock).After` at `clock.go:225` returned the same canonical edge and citation in both directions. The same-name `(*clock).After` was absent from Sleep’s outgoing result. An absent seed returned `unknown`, and a zero-depth lookup on the proved caller returned `truncated`.

[Clock bundle](../demo-output/iteration-1-go-dev-fae26c7/clock-a/bundle.json) · [Viewer](../demo-output/iteration-1-go-dev-fae26c7/clock-a/viewer.html) · [Verification, coverage and hashes](../demo-output/iteration-1-go-dev-fae26c7/verification.json)

Bundle SHA-256 `b49fc1b1b07effe71c3f364aa19a62d7555f6b9d6b2ba3321486236c027ac971`, revision `rev:53a14a3f72b2cecd2affd8fa44e38b0f4e56622f6c1abbd41f213e6f12dcd049`. Validator dependencies in this Windows replay were jsonschema 4.26.0, jsonschema-specifications 2025.9.1, referencing 0.37.0, rpds-py 2026.6.3 and attrs 26.1.0. The existing Windows source redirection test initially could not create a junction in the sandbox. It passed on the rerun with disposable junction creation permitted.

## Reproduce

```powershell
$env:PYTHONPATH = '.;tests/v5;demo-output/clock-tree-sitter-trial/deps'
$env:GIT_CONFIG_COUNT = '0'
python3.14 -B -m unittest -v test_local_go_graph test_source test_evidence test_query test_compiler test_explorer
python3.14 -B docs/iteration-0-schema/validate_minimal_repository.py
$out = 'demo-output/go-clock-replay'
python3.14 -B -m kge_v5 go-graph build --checkout demo-output/minrepo-qe/source --commit fa525c8ac4e629b5385b7b6546d69e0e7de0560e --output $out
$bundle = Get-Content "$out/bundle.json" -Raw | ConvertFrom-Json
$caller = ($bundle.nodes | Where-Object name -eq '(*Mock).Sleep').id
$callee = ($bundle.nodes | Where-Object name -eq '(*Mock).After').id
python3.14 -B -m kge_v5 go-graph traverse "$out/bundle.json" $caller --direction outgoing --relation CALLS
python3.14 -B -m kge_v5 go-graph traverse "$out/bundle.json" $callee --direction incoming --relation CALLS
```

## Independent gate

QE owns the chosen Chi pin and reference, its normal public HTTPS checkout and local parity, the real offline browser, graph-only question and citation controls, and the separately approved bounded local model comparison. Developer used the retained Clock checkout and fabricated inputs. Actual GitHub access, Chi, the browser interaction and local inference were outside the Developer replay.
