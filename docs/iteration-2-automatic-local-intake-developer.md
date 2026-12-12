# Automatic local intake Developer handoff

The ordinary `repo-graph build --input` entry accepts one explicit local Git checkout or standalone Markdown file. It discovers a single applicable adapter without a required language or objective. A repository with both eligible root manifest and production source pairs returns `ambiguous` without reading either manifest. Unsupported documents and repositories return typed reasons. The separate explicit Java and Go entry points and governed lifecycle remain available. [Active scope and independent gate](iteration-2-automatic-local-intake.md)

## Commands and machine contracts

Engine baseline `987f5adcdb57511d2218486e2c1599b74d554f6d`. Developer ran CPython 3.14.3 and Git 2.45.1.windows.1. The Go control uses the existing pinned Tree-sitter 0.25.2, Tree-sitter Go 0.25.0 and jsonschema 4.26.0 with grammar ABI 15. The Java and Markdown lanes use existing KGE and standard-library code.

```powershell
$case = 'demo-output/iteration2-automatic-intake-dev'
python3.14 -B -m kge_v5 repo-graph build --input "$case/piggymetrics-pin" --output "$case/java-replay" --json
python3.14 -B -m kge_v5 repo-graph build --input "$case/operating-notes.md" --output "$case/markdown-replay" --json

$plan = python3.14 -B -m kge_v5 repo-graph build --input "$case/operating-notes.md" --objective 'Review cited sections' --plan-only --output "$case/plan-replay" --json | ConvertFrom-Json
python3.14 -B -m kge_v5 repo-graph build --input "$case/operating-notes.md" --plan "$case/plan-replay/plan.json" --plan-id $plan.planId --output "$case/resumed-replay" --json
$status = Get-Content "$case/resumed-replay/status.json" -Raw | ConvertFrom-Json
python3.14 -B -m kge_v5 repo-graph read-document "$case/resumed-replay" --revision $status.revision --json
```

Each automatic result has canonical `kge-local-intake/1` `plan.json` and `status.json`. A plan hashes its exact explicit local path, repository commit/tree or document digest, tracked inventory, selection and adapter version, resource limits and optional objective. It records each tracked Git path's mode, kind, object ID and size. The objective stays in plan metadata. Replay requires both the explicit local input and the expected `planId` from the original run. A changed file type or Git HEAD is denied before adapter admission. Documents are rehashed from the one ordinary file and the builder uses those exact checked bytes. Git builders consume the revalidated pinned tree, and the checkout and repository identity are checked again before output is published.

`plan-ready` and `completed` return exit 0. `ambiguous`, `unsupported` and `stale` return exit 4 and a reason and coverage record. A rejected or stale plan produces no graph. A malformed, edited or mismatched saved plan fails with a typed error before extraction. The Git lane uses existing output and read contracts. Markdown uses `kge-local-markdown/1` with one `Document`, zero or more `Section` nodes, and directed `HAS_SECTION` edges. `read-document` validates the exact revision and returns the complete bounded graph or the exact node's adjacent records and citations via `--node`. Citations include the file name, whole-file or heading-line extent, half-open byte range, SHA-256 and stable ID. The viewer embeds the graph and exposes heading search and citation inspection. It never interprets the document as HTML.

The classifier requires an ordinary bounded root `go.mod` or `pom.xml` paired with corresponding tracked production source paths. It validates the selected root manifest and checks the installed Go parser pins if applicable. Unsupported manifests and missing dependencies do not trigger an alternate adapter. Checkout scope is explicit and local. The intake rejects linked or redirected roots and tracked path ancestors, unsafe paths, dirty checkouts and index flags that could hide changes. Standalone Markdown accepts up to 1 MiB, UTF-8 with optional BOM, LF or CRLF, and the existing bounded heading grammar. The 512-heading cap and omitted fenced blocks, links and unsupported markup are reported separately. Section citations anchor heading lines. No external links, body text, inferred facts or cross-source links enter the Markdown graph.

## Frozen-input and output evidence

The PiggyMetrics run used a separate local checkout constructed with `git clone --local --no-hardlinks --no-checkout --no-tags --template=` from the retained approved Git objects. Git was limited to the local file protocol. The copy used the accepted GitHub origin string as a local identity label and detached at commit `6bb2cf9ddbca980b664d3edbb6ff775d75369278`, tree `2326353f9eecdd136ba8a6a21ec13ceef61313b5`. The existing checkout was neither used for the automatic build nor changed. The selected Java lane inventoried 204 paths and represented 14 of its 82 admitted paths. Both `GET /current` links retain their exact canonical handlers, edge IDs and evidence.

| Output or input | SHA-256 |
| --- | --- |
| [Automatic Java graph](../demo-output/iteration2-automatic-intake-dev/piggymetrics-final/graph.json) | `262349024801d569b2323acb1d5e181a2407b0bade61aff25f3a726ddf59bbab` |
| [Automatic Java summary](../demo-output/iteration2-automatic-intake-dev/piggymetrics-final/summary.json) | `4879aaf6fd7081b907d7692d1fd2b66650c660c23653e777733c82886be224c7` |
| [Automatic Java viewer](../demo-output/iteration2-automatic-intake-dev/piggymetrics-final/viewer.html) | `0d803e38ef50ef33fc017aebfbc6a939f4e289be5614aaa0685a6d0d95ccb395` |
| [Neutral Developer Markdown fixture](../demo-output/iteration2-automatic-intake-dev/operating-notes.md) | `a3bb722d96ef766a829e28c456395ae3e1d1539692e9aa6dd0bc07b596316d47` |
| [Markdown graph](../demo-output/iteration2-automatic-intake-dev/markdown-final/graph.json) | `31ce61c633d97471feb21765ae2e955357b696c4b8fa21a83c4b20b2a49772f9` |
| [Markdown viewer](../demo-output/iteration2-automatic-intake-dev/markdown-final/viewer.html) | `6fc05f1f6e7c3f8d8482fce9841b3ccb858e9053aa3541c69ca25a3501243701` |

The automatic Java graph, coverage summary and viewer matched their accepted counterparts byte-for-byte. The Markdown graph represented three headings and withheld the fenced false heading. The audit rehashed 24 Java citations and four Markdown citations from exact source bytes, trapped artifact-query source reads, subprocesses and networking, and retained evidence for both directed Java reads and the Markdown packet. Edge 158.0.4370.61 at 1440 and 390 px verified both cited Java routes and the Markdown outline, heading selection, precise citation and keyboard return. Neither page made HTTP(S) requests. [I/O and machine audit](../demo-output/iteration2-automatic-intake-dev/intake-audit.json) · [Java browser replay](../demo-output/iteration2-automatic-intake-dev/browser-review.json) · [Markdown browser replay](../demo-output/iteration2-automatic-intake-dev/markdown-browser.json) · [Narrow Markdown screenshot](../demo-output/iteration2-automatic-intake-dev/markdown-cited-390.png)

## Offline regression and QE handoff

The 64-test suite passed. The new cases cover Markdown byte extents across BOM, CRLF, multibyte text and final lines; reading after source removal; stale, altered and displaced plans; dirty and advanced Git pins; hidden index assumptions; unsupported binary and oversize refusal before content reads; no adapter selection on mixed evidence; Java byte parity; and definite Go applicability with missing-parser refusal.

```powershell
$env:PYTHONPATH='.;tests/v5;demo-output/clock-tree-sitter-trial/deps'
$env:GIT_CONFIG_COUNT='0'
python3.14 -B -m unittest test_local_intake test_local_java_graph test_local_go_graph test_local_go_declarations test_local_go_coverage test_reconcile test_ontology test_context test_source
```

The Developer scripts save output beside themselves. Review the retained results or copy the scripts and their explicitly named inputs into a fresh sibling directory for replay. Independent QE freezes its own neutral Markdown reference outside the engine's inputs and owns the integrated verdict. [Audit script](../demo-output/iteration2-automatic-intake-dev/audit-intake.py) · [Markdown Edge script](../demo-output/iteration2-automatic-intake-dev/verify-markdown.cjs)
