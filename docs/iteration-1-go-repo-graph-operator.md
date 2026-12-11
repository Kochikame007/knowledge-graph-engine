# Build and read a local Go repository graph

Run from the Knowledge Graph Engine checkout with Git and CPython 3.14. Developer verified Windows x64 and Python 3.14.3. The standalone lane uses Tree-sitter 0.25.2, Tree-sitter Go 0.25.0 (grammar ABI 15) and jsonschema 4.26.0. The retained Clock trial includes the two Windows wheels. With jsonschema 4.26.0 already installed, add the verified wheels to a new local dependency directory and point `PYTHONPATH` at it:

```powershell
$wheelDir = 'demo-output/clock-tree-sitter-trial/wheels'
$depsDir = 'demo-output/iteration-1-go-deps'
python3.14 -m pip --isolated install --disable-pip-version-check --no-index --no-deps --no-compile --target $depsDir --find-links $wheelDir tree-sitter==0.25.2 tree-sitter-go==0.25.0
$env:PYTHONPATH = $depsDir
```

Verify `tree_sitter-0.25.2-cp314-cp314-win_amd64.whl` against SHA-256 `4973b718fcadfb04e59e746abfbb0288694159c6aeecd2add59320c03368c721` and `tree_sitter_go-0.25.0-cp310-abi3-win_amd64.whl` against `30d4ada57a223dfc2c32d942f44d284d40f3d1215ddcf108f96807fd36d53022`. The CLI checks the installed package versions, grammar ABI and [unchanged bundle schema](iteration-0-schema/minimal-repository.schema.json).

## Build

```powershell
python3.14 -B -m kge_v5 go-graph build --checkout C:/approved/source --commit FULL_COMMIT --output demo-output/go-local
python3.14 -B -m kge_v5 go-graph build --github-url https://github.com/OWNER/REPOSITORY --commit FULL_COMMIT --output demo-output/go-url
```

Use an existing parent and a new or empty output directory. Put output outside the source checkout. A local pin checks the checkout's current committed HEAD. An exact URL pin asks GitHub for that full commit alone, checks the returned commit, and cleans its disposable Git directory. Omit `--commit` to pin the input's current HEAD. An unavailable public pin or HTTPS connection produces a typed failure. The URL form accepts only public HTTPS GitHub repository URLs and uses a blank credential profile, without submodule fetch, working-tree checkout or Git server redirects.

The build reads tracked Git objects and verifies each selected blob against its Git object ID. Local worktree changes are outside the snapshot. `bundle.json` is the closed minimal graph, `summary.json` records the exact tree, revision, dependencies, supported scope, outcomes and bounds, and `viewer.html` embeds the same graph and pin for offline use. Open the HTML file in a browser, search for a file or symbol, choose direction and relationship, and open an edge's pinned citation. Output is staged locally before the directory is installed.

## Build separate Go coverage profiles

```powershell
python3.14 -B -m kge_v5 go-graph build --checkout $source --commit $commit --output demo-output/go-default
python3.14 -B -m kge_v5 go-graph build --checkout $source --commit $commit --output demo-output/go-linux --include-tests --include-examples --target linux/amd64 --go-release 1.24
python3.14 -B -m kge_v5 go-graph build --checkout $source --commit $commit --output demo-output/go-windows --include-tests --include-examples --target windows/amd64 --go-release 1.24
python3.14 -B -m kge_v5 go-graph coverage-union demo-output/go-default/summary.json demo-output/go-linux/summary.json demo-output/go-windows/summary.json
```

The default graph retains its ordinary scope. Test inclusion gives internal test files access to ordinary declarations in their own package. External tests have distinct declaration IDs, and verified imports can only reach independently resolved ordinary targets. Ordinary callers are always proved without test files. Example declarations use their tracked paths. Example call proof requires an identified containing Go module and keeps module import resolution within that module.

Each explicit target produces its own graph. Supply a release from 1.17 through 1.27 and optional repeated `--tag` values. Supported targets include amd64 and arm64 on Linux, Windows, macOS and FreeBSD, arm64 on Android and iOS, and wasm on JS and WASI. The profile establishes the `gc` compiler tag and disables cgo. It checks recognized platform filename suffixes, leading modern and legacy constraints, and agreement between dual directives. Unsupported toolchain tags, malformed headers and incomplete relevant packages withhold proof. These are static profiles, with no application or test execution. [Go build constraints](https://pkg.go.dev/cmd/go#hdr-Build_constraints)

The coverage summary records every tracked path and groups Go files by ordinary, test, example, or example test. Conditional membership is a separate dimension. A path is admitted when it reaches ordinary extraction, parsed when it has a valid parsed Go header/body, represented when the graph contains its file node, and linked when it owns a proved outgoing call citation. Declaration edges and proved calls are counted separately. Legacy conditional files can have a valid parse without representation. The union combines file-stage membership only and requires the same pinned snapshot, tree and inventory.

The browser opens a bounded directed neighborhood. Select a node and expand incoming or outgoing connections, or center on it for a fresh neighborhood. The graph catalog searches the full artifact. Its paginated relationship list offers keyboard access to canonical edge IDs and exact pinned citations.

## Inspect repository declarations

The ordinary build also writes `declarations.json`. This additive `kge-declarations/1` file identifies the exact Go base revision, Git snapshot and tree. Existing Go `bundle.json`, `traverse`, `answer` and `read` keep their existing contract. The offline viewer combines the bundle and extension. **Overview** shows real links in Go, Docs, Modules and Workflows with full totals and visible counts. Category buttons navigate to an existing node. The node inspector gives its declaration type, source name, context and exact evidence.

The bounded Markdown reader recognizes headings and ordinary one-line links. Exact tracked file targets and unambiguous simple anchors can resolve. Fenced and unsupported markup has no proved edges. The module reader exposes declared module names, Go versions, requirements and replacement scope from each tracked `go.mod`. The Actions reader exposes workflow and job declarations, job needs and uses annotations. It resolves exact tracked local action metadata and reusable workflow paths, while external, dynamic and unresolved references have separate statuses.

The extensions describe committed source declarations. Link destinations appear as inert text. The viewer uses no application server, GitHub workflow execution, dependency resolution, or runtime observations. The summary reports per-file outcomes, declaration coverage and the additive node, edge and citation totals. In `summary.json`, `declarations.vocabulary` lists the supported `kge-declarations/1` node kinds and predicates with their allowed source and target kinds. This list includes types with no instances in the current graph.

## Traverse from any node ID

```powershell
$graph = Get-Content demo-output/go-local/bundle.json -Raw | ConvertFrom-Json
$seed = ($graph.nodes | Select-Object -First 1).id
python3.14 -B -m kge_v5 go-graph traverse demo-output/go-local/bundle.json $seed --direction both --depth 1 --nodes 40 --edges 80 --work 500
```

The JSON result carries the bundle revision, repository/commit, seed, direction, optional relation, reached nodes and canonical edges. Each returned edge records traversal orientation and the exact citation and relative path. Incoming traversal preserves the canonical `from` and `to`. Use `--relation CALLS`, `DECLARES` or `REFERENCES` to filter. Status is `match`, `no_match`, `unknown` for a seed absent from the artifact, or `truncated` when a search limit prevents an exhaustive result. A known node with zero matching edges remains in the result. Traversal needs only the bundle, the installed schema and the validator. The bundle contains citation coordinates and digests, so independent rehashing uses the separately pinned Git objects.

## Read a cited answer

Use exact node IDs from the artifact and the trusted recorded revision from its build summary. The CLI accepts structured traversal intent. It leaves natural-language interpretation to the caller.

```powershell
python3.14 -B -m kge_v5 go-graph answer $bundlePath --revision $revision path $seed $target --depth 3
python3.14 -B -m kge_v5 go-graph answer $bundlePath --revision $revision path $target $seed --direction incoming --depth 3
python3.14 -B -m kge_v5 go-graph answer $bundlePath --revision $revision callers $target --file $relativePath
python3.14 -B -m kge_v5 go-graph answer $bundlePath --revision $revision runtime
python3.14 -B -m kge_v5 go-graph traverse $bundlePath $seed --direction outgoing --relation CALLS --depth 1
```

- `path` returns simple paths within the requested depth. Each path keeps canonical source-to-target order and its exact edges and citations, even when searching from the destination. Use the final `traverse` command to inspect cited direct outgoing calls when the target is unknown.
- `callers` returns direct incoming `CALLS`, grouped by caller ID while retaining every distinct observed call edge. The optional `--file` scopes callers by exact relative citation file before applying search bounds. The result echoes that scope and reports whether the list is complete within it.
- `supported` means evidence was found and the search finished within scope. `no_match` applies only to this graph and the requested scope/depth. `incomplete` means a resource or path count bound was reached, and any returned items still carry evidence. `unknown` covers absent nodes or files and runtime questions. The graph carries static source evidence.
- Output records the input revision, snapshot, query, limits and consumed work. `--work` caps traversal and path enumeration independently. A different revision is rejected before output. Keep the result JSON separate from any model response or rendered answer.

## Open the verified reader

```powershell
python3.14 -B -m kge_v5 go-graph read $bundlePath --revision $revision --output demo-output/read-path path $seed $target
python3.14 -B -m kge_v5 go-graph read $bundlePath --revision $revision --output demo-output/read-callers callers $target --file $relativePath
```

Open `reader.html` in the chosen output directory. Its canonical `canonical.json` uses the same structured answer as the `answer` command. The page shows the actual graph revision, pinned commit, query scope, ordered canonical relationships and exact citation ranges and hashes. Static extraction limits, scoped graph no-match, incomplete query results and unknown runtime behavior have separate wording.

To request one optional explanation for reviewed licensed public symbol labels, add `--ollama-url http://127.0.0.1:PORT --allow-public-labels` before the query mode. Use the independently qualified disposable cloud-disabled Windows Ollama 0.40.21 daemon and pinned Llama 3.2 profile. The ordinary reader is offline. The optional transport checks model identity, host memory, GPU headroom, deadline, and reported context and usage. With `--retain-model-evidence`, the output also keeps the exact request and raw reply text as separate evidence files. `explanation.json` records validation status and the canonical evidence attached to each accepted sentence.

The model returns one or two ordered sentences using offered wording about adjacent calls or scoped caller inclusion. Each sentence must match its claim and complete support handles exactly. KGE displays the accepted sentences in reply order and attaches their citations from the graph. The prompt uses verified symbol names and opaque support handles. Source snippets, source paths and line ranges stay out of it. Unsupported labels, unknown or incomplete results, ambiguous paths and cases outside the explanation budget remain readable through the canonical view.

## Coverage

The graph contains parsed Go files and unique callable definitions, with exact raw Git declaration and call-line hashes. Supported call proof covers unqualified same-package functions, selectors on a declared concrete method receiver and qualified functions in an independently resolved package of the same tracked module. In the default profile, parsed build variants contribute a conservative inventory of possible name collisions. A possible collision with the caller, callee, receiver type or package selector withholds the affected link. An incomplete inventory, including an unsupported variant, cgo, missing content or a read limit, can withhold calls for the directory. Dependency folders stay outside the graph. The graph describes static source bindings within those limits. Absence from the graph establishes only a scoped result.

One explicit field selection on a concrete caller receiver can also resolve to a method on a unique local concrete struct. Proof withholds embedded or promoted fields, interfaces, ambiguous types or methods, lexical shadows, and possible receiver or field changes before dispatch. When emitted, `summary.json.fieldReceiverProofs` lists exact field and concrete-type declaration locators and byte digests keyed by canonical edge ID. The bundle keeps its original call and callable declaration citations.

An effect inside a simple earlier `if` or `else` arm can be excluded when that arm ends in a direct unconditional return and the call is in a later statement. Initializer and condition effects, arms that can fall through, and receivers under loop, label or jump uncertainty retain conservative withholding.
