# Application topology integration review

Baseline `894b99616eabbf10fcd2d8ef5ea7e94f52f9e7d3`. The [active task](iteration-1-application-topology.md) authorizes one bounded static Flask, Jinja, Compose and Gunicorn proof.

- **Intake.** Extend the normal `go-graph build` at `kge_v5/local_go/source.py` after Git tree admission and before checkout cleanup. Reuse pinned object verification and ordinary tracked-path checks. Bind each proof to one repository, commit and tree. Report an incomplete candidate inventory when an eligible file cannot be inspected or a bound is exhausted. Withhold any relationship whose uniqueness relies on that inventory.
- **Projection.** Preserve `bundle.json` and `declarations.json` through a separately versioned local topology addendum. Reuse the existing opaque ID, exact Git line-byte digest and base revision conventions. Scope page, endpoint and service keys by their proved application owner and declaration identity. Use one directed edge per resolved relationship with ordered decisive evidence IDs, rather than an edge per citation. This allows reverse traversal to return the same edge and evidence without reversing its canonical endpoints. Record typed gaps separately from proved edges.
- **Viewer.** The accepted viewer already indexes both directions and uses the same edge object for keyboard and canvas paths. Its citation functions currently consume one `evidenceId`. The reusable integration is to support both legacy single citations and the topology's complete evidence list in the same inspector, then seed the overview with a continuous two-edge topology when one is proved. Preserve existing search, category navigation and bounded expansion. Display source labels as text.
- **Controls.** Use fabricated declarations and rename or shift the whole positive chain. Rehash each decisive citation from pinned Git and compare canonical edge IDs and evidence in both directions. Independently withhold a wrong method, dynamic or off-origin request, ambiguous page ownership or endpoint, wrong deployment entry point, and truncated competitor inventory. Check that a failed link does not create a topology path from two unrelated declarations. Keep legacy output comparisons and offline browser controls in the same replay.

The existing Go CLI traversal validates the legacy schema and filters by legacy predicates. The initial topology should reuse the viewer's bounded graph lookup from both endpoints, preserving that CLI contract. A separate machine traversal command would need a scoped query contract if required. The graph artifact itself should carry all IDs and evidence required for independent reader-side verification.

## Implementation

An ordinary local Git build with a Compose candidate emits `topology.json` and adds a `topology` section to `summary.json`. The `kge-application-topology/1` artifact binds to both accepted graph revisions and the exact Git commit and tree. Its additive vocabulary is `UIPage`, `APIEndpoint`, `Service`, and supporting `File` nodes, plus `PAGE_CALLS_ENDPOINT` and `ENDPOINT_RUN_BY`. The viewer opens with the connected application path when proved and renders the same canonical edge and complete ordered citations from either end.

The bounded lane proves a Flask constructor with default or directly resolved pathlib roots, unconditional registrar use, imported unprefixed Blueprints, explicit verb/path rules and literal aliases. A tracked Jinja child can override an existing named block in one literal parent. Child script ownership is distinct from shared parent scripts. Boolean branch conditions come from the route's literal rendering arguments. The supported browser request is a root-relative literal default GET, including the classic IIFE and directly invoked named helper. Static deployment follows a named Compose unit, local build context, literal Docker copy and exec-form Gunicorn target to the exact WSGI factory assignment. A supported ignore file must include every decisive application file, and a supported Gunicorn configuration may set worker options and ordinary logging hooks.

The entry point is a declared launch, with runtime and authentication outcomes unknown. Unsupported forms such as ambiguous Blueprint registration, dynamic script ownership, inherited launch overrides, unexplained import or build context and computed request URLs are withheld and counted where encountered. The supported grammars leave general Python initialization, JavaScript evaluation, Jinja and Docker semantics to their respective runtimes. A checkout without a Compose candidate keeps the legacy machine artifact set.

## Preparatory validation

```powershell
$env:PYTHONPATH='.;tests/v5;demo-output/clock-tree-sitter-trial/deps'
$env:GIT_CONFIG_COUNT='0'
python3.14 -B -m unittest test_local_application_topology test_local_go_declarations test_local_go_coverage test_local_go_graph test_local_go_answer test_local_go_reader test_source test_evidence test_query test_compiler test_explorer test_extraction test_declarative_acquisition
```

The broad run passed 106 tests. After tightening the factory bootstrap and implicit HTTP-method competitor checks, the 38 topology and local Go tests passed again. The unchanged minimal schema validator passed 22 checks. The fabricated generic controls cover pinned working-tree isolation, both page aliases, line-shifted stable topology identities, same-path distinct verbs, overlapping dynamic rules, a shadowed source request, wrong origin or method, an uninvoked helper, false or unknown branch selection, a competing route, a missing module, Compose override, Docker exclusion, Gunicorn override, and bounded graph exhaustion. The fixture is defined in `tests/v5/test_local_application_topology.py` as `composed_sample()`.

The fabricated ordinary build used `2a345f20cfc988e7e8de6b6e22883c5b989e38de`, tree `48a1911788e6ede47f6a072c11829e4f2172ebd7`. It produced two UI pages, two API endpoints, one service and four directed edges. All 51 citations rehashed from pinned Git. `bundle.json` and `declarations.json` were byte-identical to `894b996` on the same fixture. The only parsed summary addition was `topology`. Offline Edge passed the connected initial view, path continuity, exact citation sets in both directions, search, keyboard focus and zero HTTP(S) page resources. [Fabricated evidence](../demo-output/iteration-1-topology-developer-frozen/verification.json) · [Open the viewer](../demo-output/iteration-1-topology-developer-frozen/fabricated/viewer.html)

## Independent replay

Run the ordinary checkout build with the independently frozen commit and keep the reference separate from the inputs.

```powershell
python3.14 -B -m kge_v5 go-graph build --checkout $qualifiedCheckout --commit $qualifiedCommit --output demo-output/application-topology-qe
```

Check `summary.json` topology coverage and omissions, exact `topology.json` and embedded viewer identity, and both directions of the expected graph path. Rehash each decisive citation from pinned Git. Replay the nearby false-link control and use offline Edge for connected first view, types, navigation, all citations and network resource checks. The Developer used fabricated sources. QE owns the fresh held-out verdict.
