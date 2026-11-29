# GATE-01 declared deployment impact · Developer handoff

Implementation pin `3abc3d7e7c2c91df3b490e71fb0ca6f366375dc7`, engine tree `fb00fdf83b0d5b28a7fc20a0eab143a93fa81eb0`, on the approved contract checkpoint `491563157fb412db6e1aca94a9a786ff2a4b39cc`. [Active task](../../../tasks/GATE-01-deployment-impact.md) · [Approved graph contract](DEPLOYMENT-IMPACT-CONTRACT.md#architect-disposition)

## Source and publication contract

The engine reuses the already independently verified unary RPC invocation and implementation. It proves both registered context owners using the literal Skaffold artifacts and their Dockerfile declarations. It recognizes a supported, complete and untransformed Kustomization resource list, and checks all listed declarations when matching the exact image and ruling out ambiguous pod template selectors. These joins use repository, manifest set, declared namespace, literal image, container and labels. A missing, unreadable or unsupported member withholds manifest-set-dependent conclusions while preserving separately proven build facts.

The Go proof follows the call's receiver field to its direct initialization in one ordinary Go source file. It checks the exact loader and client constructor, the literal environment key, the same receiver allocation and registration, and rejects extra writes, shadowing patterns, explicit environment mutations and explicit startup exits in the supported path. The image-matched caller container must declare a unique literal environment value. The Service must have a literal TCP port for its same-namespace short name. Its selector must identify one eligible pod template, with an explicit numeric target port declared by the selected image container alone.

The contribution stores proof records and current pinned citations. Reconciliation projects those records after checking approved module ownership and the existing RPC binding, and publication recompiles the verified contribution before approval and activation. New facts use ontology 1.3 only where typed Kubernetes facts are admitted. The prior 1.2 rules for semantic validation, bindings and evidence disclosure apply to 1.3. All decisive citations and both endpoints must be visible for each new assertion. Query path composition requires identical Service port and protocol in either direction. Legacy build IDs and previous graph revisions retain their representation.

The scope is local, offline declared configuration. The proof covers the selected base Skaffold declaration and direct Kustomization resources, explicitly excluding overlays, transformed manifests, selectors outside the admitted workload kinds, dynamic addresses, named or implicit target ports, and wider Go initialization shapes. Runtime traffic, active rollout state and configuration changes required by a future contract revision remain unknown. Native Linux and macOS execution and live providers were outside Developer validation.

## Reproduction

Use Windows x64 with Python 3.14.3 and the pinned public checkout already on disk. These commands use a frozen archive so the separate shared working edit to `kge_v5/benchmark.py` stays outside qualification.

```powershell
$env:GIT_CONFIG_COUNT = '0'
$root = (Get-Location).Path
$reports = 'KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding'
$source = (Resolve-Path -LiteralPath 'demo-output/qa-2026-11-28/online-boutique').Path
$registry = (Resolve-Path -LiteralPath 'demo-output/online-boutique-supervised-qe/deterministic/knowledge/config/scope.json').Path
$probe = "$root/$reports/online-boutique/deployment_impact_replay.py"
$frozen = Join-Path $env:TEMP ('kge-deployment-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $frozen | Out-Null
git archive --format=tar --output="$frozen.tar" 3abc3d7e7c2c91df3b490e71fb0ca6f366375dc7
tar -xf "$frozen.tar" -C $frozen
Set-Location -LiteralPath $frozen
$env:PYTHONPATH = 'tests/v5;.'
python -B -m unittest test_deployment_impact test_ontology test_compiler test_publication test_query test_structure test_go_grpc_proof test_node_grpc_proof -v
$env:PYTHONPATH = '.'
python -B -m unittest discover -s "$reports/bench-02r" -v
python -B "$reports/bench-02r/replay_archive.py" $source
python -B $probe $source $registry "$reports/bench-02r/online-boutique-payment-reference.json"
```

The replay uses `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`, tree `a74a104f4f41aad8d50bbb479c1313f4b08dfbbc`. Registry SHA-256 is `94b0805ba0556a9ef3c2664e662ec53187f68c7e1ecc8eaadad385d804fa3510`, with the reference at `70874b3dc2cd3f7426d09ee49bd37cf62daab7c555ef5689db039c995e00c3fd`. It uses the existing scripted roles, approved mapping and review and publish roles. The separate graph checks block both snapshot readers before querying. The second replay phase independently rehashes graph citations against pinned blobs and runs missing, stale and revoked evidence and controlled declaration mutations. The controlled inputs exercise proof and partial-fact behavior without publication.

The full regression uses the five disjoint discovery selections from [package proof/provider reproduction](../PACKAGE-BOUNDARIES-PROOF-PROVIDERS.md#reproduction). The unchanged source-redirection fixture requires a shell that permits Windows junction creation.

## Developer results

- The frozen candidate passed all 62 targeted tests. They include differently named declarations, incomplete and transformed manifest sets, namespace and selector checks, missing and wrong ports, unrelated Go connections, wrong-port path composition, decisive citation denial, stale or mis-scoped evidence and raw 1.3 publication rejection.
- All 20 BENCH-02R comparator tests passed. Both previous archived modes retained 79 of 376. Comparator v2 admits 1.3 with the inherited semantic rules.
- Full V5 discovery on implementation checkpoint `83364887542ce0f6ee47d95e42085a78c48f5fba` ran 280 tests, with 279 passing in the managed Windows sandbox. The unchanged source-redirection test stopped during junction setup. It passed separately on frozen `3abc3d7` with permission to create its temporary junction. The final delta guards explicit startup exits and adds controls inside the same Go proof test. The exact final pin passed the focused engine and comparator suites above.
- The frozen run activated ontology 1.3 revision `rev:1ffc951db3482d2f86dac26723883139e72031b00b2795f2874b28a4fe9369eb` after separate source approval, review and publication. It preserved handler revision `rev:f5ebad9f5cde52d94b17a771bba44b3193b72c5840d49647b9251aef0f3cb34b` and all six scored payment facts.
- The exact graph-only result walks the Charge operation backward through `INVOKES` to the checkout invocation, then forward through `CONFIGURED_TARGET` to the payment Service and `SELECTS_WORKLOAD` to its uniquely selected declared Deployment. Starting from the request schema adds the incoming `REQUEST_SCHEMA` step. Both build units follow `BUILD_DEFINED_BY`, `PRODUCES` and `DECLARED_IMAGE_OF`. The address is `paymentservice:50051`, protocol TCP, with explicit target port 50051 on container `server`. The complete checked result includes eight deployment-related assertions and 20 independently rehashed citations. Query source reads were zero.
- Denying the caller manifest citation withheld the configured path while preserving the existing invocation. Stale and revoked citations returned `EVIDENCE_CHANGED` and `ACCESS_DENIED`. The three relevant manifest read failures withheld dependencies and retained the two builds. Eleven controlled source mutations withheld their dependent relationships while retaining independently proven builds or configured targets where applicable. The name-only control had neither builds nor deployment links. [Exact graph-only path, citation and control results](deployment-impact-result.json)
