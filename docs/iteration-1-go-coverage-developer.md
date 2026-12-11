# Go coverage and offline explorer Developer checkpoint

Integrated implementation `13f98f7d32ccde637b14e0026d6cb081c6315ada`, engine tree `2ab13a91e87d2f9782bc2be5ff9cb8ae126a7562`. The coverage implementation is in ancestor `199b33fa1b3b7265994accf0f25fc6438c53f627`. Use the integrated pin for QE. [Approved scope](iteration-1-go-coverage-and-explorer.md) · [Operator profile commands](iteration-1-go-repo-graph-operator.md#build-separate-go-coverage-profiles)

## Reproduction

```powershell
$env:PYTHONPATH = '.;tests/v5;demo-output/clock-tree-sitter-trial/deps'
$env:GIT_CONFIG_COUNT = '0'
python3.14 -B -m unittest test_local_go_coverage test_local_go_graph test_local_go_answer test_local_go_reader test_source test_evidence test_query test_compiler test_explorer
python3.14 -B docs/iteration-0-schema/validate_minimal_repository.py
$pin = 'ad9a3a542e845d368853848ef5a2de9ec1f79b1a'
python3.14 -B -m kge_v5 go-graph build --checkout $checkout --commit $pin --output demo-output/go-coverage-qe-default
python3.14 -B -m kge_v5 go-graph build --checkout $checkout --commit $pin --output demo-output/go-coverage-qe-linux --target linux/amd64 --go-release 1.24 --include-tests --include-examples
python3.14 -B -m kge_v5 go-graph build --checkout $checkout --commit $pin --output demo-output/go-coverage-qe-windows --target windows/amd64 --go-release 1.24 --include-tests --include-examples
python3.14 -B -m kge_v5 go-graph coverage-union demo-output/go-coverage-qe-default/summary.json demo-output/go-coverage-qe-linux/summary.json demo-output/go-coverage-qe-windows/summary.json
```

## Developer validation

- The compatibility run passed 63 tests and the unchanged schema runner passed 22. At the integrated pin the focused coverage and reader suites passed 13 tests. Controls withheld ordinary-to-test-only links, cross-package imports of test-only names, mismatched test packages, competing active variants, and unsafe conditions. Compatible internal and external test calls retained distinct source identities. A nested fabricated example resolved a call through its own declared module. Its invalid nested module withheld calls.
- Three ordinary builds on the fabricated fixture produced pinned default, Linux and Windows artifacts. Their unique union accounts for all ten tracked paths, with seven represented Go files across contexts. All 19 emitted citations across the three artifacts rehashed from exact pinned Git blobs. The retained controlled Clock default bundle matched the prior bytes, and the fabricated source stayed clean. The repository fixture and proof controls are reproducible from the test suite. [Fabricated profile and citation results](../demo-output/iteration-1-go-dev-199b33f/verification.json) · [Unique path union](../demo-output/iteration-1-go-dev-199b33f/coverage-union.json)
- The final fabricated viewer opened in a disposable Edge profile with a connected canvas neighborhood and arrowheads. Browser controls checked initial display, incoming and outgoing lists, full-catalog lookup of an external test symbol, expansion, keyboard focus and a selected connection whose displayed digest matched the embedded canonical citation. The canvas caps visible nodes and links, and the catalog and relationship lists paginate separately. [Openable fabricated viewer](../demo-output/iteration-1-go-dev-13f98f7/viewer.html) · [Edge screenshot](../demo-output/iteration-1-go-dev-13f98f7/explorer.png)

Explicit profiles use a bounded static subset of Go build conditions. Toolchain feature tags outside that subset or incomplete competing content can withhold a package's calls. Independent QE owns the same pinned go-git checkout comparison, representative citation rehashes and real large-graph browser qualification. Developer used fabricated fixtures and the previously approved controlled Clock checkout. The go-git source and benchmarks were outside development input. No model or GitHub workflow ran.
