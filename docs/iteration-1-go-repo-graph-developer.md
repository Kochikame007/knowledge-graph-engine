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

## Build-variant correction

Replacement `0633ec0f8bcb68a7c1c8de003fe00eeefb1cefcd`, engine tree `0d4774ae7e3527b279638a2366c4a7b2362a4780`. On Chi commit `23c395f8524a30334126ca16fb4d37b88745b9b9`, three build-conditional files in two package directories caused the original analyzer to mark all 475 otherwise eligible call candidates `incomplete_package`. This occurred before name resolution. The replacement inventories the possible names of parsed variants, withholds affected caller, target, receiver type and qualified selector bindings, and keeps the full package gate for incomplete authority. Variant bodies and declarations stay out of the export.

The same pinned local checkout emitted 46 static call edges and retained the exact original 168 declaration edges and 201 nodes. Two fresh builds produced identical artifacts. All 214 citations rehashed from the pinned Git objects and the checkout remained clean. The Clock bundle, viewer and summary were byte-identical to the original checkpoint. Focused and compatibility tests passed 41/41 and schema checks passed 22/22. The existing local Git fixture fetch needed a rerun with the Windows sandbox's disposable fixture controls enabled. [Chi replacement artifacts](../demo-output/iteration-1-go-dev-0633ec0/chi-a/) · [Digests and coverage](../demo-output/iteration-1-go-dev-0633ec0/verification.json)

```powershell
$env:PYTHONPATH = '.;tests/v5;demo-output/clock-tree-sitter-trial/deps'
$env:GIT_CONFIG_COUNT = '0'
python3.14 -B -m unittest -v test_local_go_graph test_source test_evidence test_query test_compiler test_explorer
python3.14 -B docs/iteration-0-schema/validate_minimal_repository.py
python3.14 -B -m kge_v5 go-graph build --checkout demo-output/iteration1-qe/chi-v5.2.2 --commit 23c395f8524a30334126ca16fb4d37b88745b9b9 --output demo-output/go-chi-variant-replay
```

The Chi revision is `rev:c867e400ed929cf562af579759779c0849f76b5228043eb447980fce989ef80d`. Bundle SHA-256 `eee0a49b289b745c355b89709a089df09b3fc7f661464aede86d231fcad51c1c`. This replay measured extraction and artifact compatibility. The held-out benchmark remained with QE and the Developer replay used no model.

## Combined variant and explicit field-receiver candidate

Replay `66d994b84708ed3d322d300a5cf7db9c3d877f4c` (engine tree `2a619965eb8d7f9a08894b8d1fca7a5d1c6e1cc0`) for the combined correction. This supersedes the intermediate 0633ec0 checkpoint for the integrated gate. The additional proof covers a single explicitly named field on the caller's concrete receiver and a unique exact local concrete method on the field's declared type. It checks caller/field/target variant competition and withholds lexical shadowing, ambiguous or unsupported fields, and receiver or field changes that can precede dispatch. Supplemental field and concrete-type locators use exact pinned bytes and stay in the summary outside the unchanged schema.

Use the same commands and dependency pins above on the replacement checkout. All 43 focused and compatibility tests and 22 schema checks passed. Fabricated positive fixtures used different names from the retained repository. The negative controls covered same-name wrong targets, duplicate declarations, embedded fields, interface or unproved types, variants, unavailable inventory, shadowing, direct receiver/field reassignment, address escape and loop-carried writes.

Two local Chi builds matched byte for byte, preserving all 201 nodes, 168 declarations and 46 previously proved calls. Six proved field call occurrences yielded five canonical additional edges under the unchanged same-line rule. The checks rehashed all 219 bundle citations and 10 supplemental locators, then traversed each of the five new edges in both directions. The Clock bundle and viewer stayed byte-identical. Its summary uses new field-proof omission reasons while retaining the same graph and revision. [Combined build output](../demo-output/iteration-1-go-dev-66d994b/chi-a/) · [Verification and hashes](../demo-output/iteration-1-go-dev-66d994b/verification.json)

Chi revision `rev:c6dab497860d4bafb557574add8edb7aab0f6661ef14aa83b792082e5e69f1f8`, bundle SHA-256 `c76daf4768a40831b356cbfdc891838be71281ea5b1e7963b8977b0e736bcca1`. The exact HTTPS replay, held-out questions, real browser and model comparison remain with independent QE.

## Early-return reachability replacement

Implementation `80e423872b904109d3961b9fb550d350620fd494`, engine tree `ef492f8d1923ef37580aa265df19585be4c9ce57`. QE's sanitized diagnostic isolated the first receiver effect inside a braced `if` arm that directly returned. The old guard counted the effect before a separate later field call even though that arm left the method. The replacement excludes such an effect only when one simple arm of an earlier top-level sibling `if` ends in a direct unconditional return. Initializers, conditions, fallthrough and call-path effects remain in the guard. Loops, labels and jumps retain the previous conservative rule.

The renamed fixture reproduced `unproved_field_receiver_stability` on the old resolver. The replacement passed mirrored `if` and `else` cases, plus negatives for fallthrough, conditional return, initializer, condition, same-path effect, later reaching write, both arms returning, loop and label. Existing variant, type, reassignment and shadow controls passed. Rerun the six suites and the neutral schema runner from the preceding reproduction section. Results were 44/44 and 22/22.

Two local builds at the same Chi pin matched byte for byte. The replacement emitted 52 calls and 168 declarations, retained every prior node and edge, and added one field-call edge. All 220 graph citations and 12 supplemental locators rehashed from pinned Git objects. Each of the six field-call edges traversed in both directions. The pinned checkout stayed clean, and the Clock bundle and viewer matched byte for byte. [Chi artifacts](../demo-output/iteration-1-go-dev-80e4238/chi-a/) · [Rehashed evidence and artifact digests](../demo-output/iteration-1-go-dev-80e4238/verification.json)

Chi revision `rev:8cf71aa4b9bd8576d92422e3e2e7b70f1bc51d47cd5cdb3c725190df06dd9f93`, bundle SHA-256 `b3bdf3f651ab009e7a1d373d5befa551b4decd35e283ebf9be907acd10dc0e63`. The Developer replay used the retained local checkout and fabricated fixtures. The frozen benchmark reference and integrated qualification remain with QE.
