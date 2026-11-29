# KGE subsystem packages · graph and sources

Implementation `7836d9d21754038ba68b4ad357d431f1e0013fd7` on `aac8ea68f956d23a7037e97313c5b9c8106c51ed` has engine tree `ab847b6d4a8b0ff2911ae5071fd88d8be9d65ef3`. This checkpoint covers the [approved graph and sources move](../../tasks/KGE-package-boundaries.md#active-developer-handoff--graph-and-sources).

## Baseline dependencies and move map

- `kge_v5.graph` owns `compiler`, `context`, `engineering`, `explorer`, `git_audit`, `knowledge_layout`, `ontology`, `publication`, `query`, `reconcile`, and `traces`. The compiler consumes ontology, and query and explorer use the approved graph projection. Reconciliation consumes engineering and semantic projection, while publication verifies, compiles and activates an approved contribution. Publication still loads the verification ledger on construction, and ledger methods still load publication's storage primitives only when needed.
- `kge_v5.sources` owns `evidence`, `inventory`, `onboarding`, `registry`, `source`, and `structure`. Registry approval establishes authority for source binding and pinned Git reads. Evidence keeps snapshot reading, protection and evidence verification together. Onboarding uses publication's existing storage primitives. Publication consumes the existing `SourceScope`. These module imports keep their original order and timing. Both package initializers contain only docstrings.
- `__main__.py` and `cli_host.py` remain the root CLI and host composition facades. The root `execution.py` and `agents.py` still bind adapter contracts to existing review operations. `semantic.py` still combines semantic proof and graph projection. `freshness.py` still spans source changes, extraction and publication. `observations.py` and `yaml_subset.py` remain the shared acquisition and proof records and parsing utility.
- The canonical explorer implementation now loads the original `kge_v5/explorer.html` from the root resource path. Keeping a single template there preserves direct resource references and existing rendering. The legacy `kge_v5.explorer` still shares the canonical module, including `_TEMPLATE` patches.

The baseline import graph was captured with `git grep -n -E '^\s*(from|import) kge_v5' aac8ea6 -- kge_v5` before moving modules. Syntax trees and import edges matched in all 95 original Python modules after reversing just the package paths and explorer template path expression. The 17 moved modules use the existing same-object alias pattern. The root template and committed benchmark alias matched the baseline byte for byte. The unrelated working copy of `kge_v5/benchmark.py` was preserved and excluded from both commits and both qualification archives.

## Reproduction

Run from the shared checkout with the candidate and evidence commits available. Windows Developer tests used Python 3.14.3. The pinned Online Boutique, PiggyMetrics and Spring PetClinic checkouts are local. Use a fresh destination for both archives.

```powershell
$env:GIT_CONFIG_COUNT = '0'
$root = (Get-Location).Path
$reports = 'KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding'
$probe = "$root/$reports/package_graph_sources_replay.py"
$pending = "$root/$reports/package_pending_exchange_replay.py"
$pins = (Resolve-Path -LiteralPath 'demo-output/qa-2026-11-28').Path
$registry = (Resolve-Path -LiteralPath 'demo-output/online-boutique-supervised-qe/deterministic/knowledge/config/scope.json').Path
$scratch = Join-Path $env:TEMP ('kge-graph-sources-' + [guid]::NewGuid().ToString('N'))
$baseline = "$scratch/baseline"
$candidate = "$scratch/candidate"
New-Item -ItemType Directory -Path $baseline,$candidate | Out-Null
git archive --format=tar --output="$scratch/baseline.tar" aac8ea6
git archive --format=tar --output="$scratch/candidate.tar" 7836d9d
tar -xf "$scratch/baseline.tar" -C $baseline
tar -xf "$scratch/candidate.tar" -C $candidate
```

Run V5 discovery from the frozen candidate. The Developer used the five disjoint module selections documented in the [proof and provider reproduction](PACKAGE-BOUNDARIES-PROOF-PROVIDERS.md#reproduction). Use the exact junction test command from the [first-group reproduction](PACKAGE-BOUNDARIES.md#reproduction) in a shell permitted to create its temporary Windows junction on both versions.

```powershell
$env:PYTHONPATH = '.'
Push-Location -LiteralPath $candidate
python -B -m unittest discover -s tests/v5 -v
python -B -m unittest discover -s tests/v5 -p test_package_boundaries.py -v
Pop-Location
```

The process split uses the baseline through the first confirmed guided checkpoint or knowledge publication. The candidate then uses the same workspace, registry and source approvals. For the publication split it reads the baseline's active revision before any candidate publication. The existing test verifies source and registry resume, stale proposal rejection, approved refresh, and rollback.

```powershell
$env:PYTHONPATH = 'tests/v5;.'
Push-Location -LiteralPath $candidate
python -B $probe cli $baseline
Pop-Location
$state = "$scratch/pending"
New-Item -ItemType Directory -Path $state | Out-Null
Push-Location -LiteralPath $baseline
python -B $pending seed $state
Pop-Location
Push-Location -LiteralPath $candidate
python -B $pending resume $state
Pop-Location
```

Run the governed replay from each frozen root, with both versions reading the same absolute source checkout and registry. Compare the two stored revision files and the complete graph-only result.

```powershell
$env:PYTHONPATH = '.'
foreach ($variant in ('baseline','candidate')) {
    Push-Location -LiteralPath "$scratch/$variant"
    python -B $probe graph "$reports/online-boutique/checkout_consumer_replay.py" "$pins/online-boutique" $registry "$reports/bench-02r/online-boutique-payment-reference.json" "$scratch/$variant"
    Pop-Location
}
Push-Location -LiteralPath $scratch
python -B -c "from pathlib import Path; assert all(Path(f'baseline.{key}.json').read_bytes() == Path(f'candidate.{key}.json').read_bytes() for key in ('baselineRevision','revision','query'))"
Pop-Location
```

The Online Boutique checkout was clean at `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`, tree `a74a104f4f41aad8d50bbb479c1313f4b08dfbbc`. The registry SHA-256 was `94b0805ba0556a9ef3c2664e662ec53187f68c7e1ecc8eaadad385d804fa3510`, and the independent reference SHA-256 was `70874b3dc2cd3f7426d09ee49bd37cf62daab7c555ef5689db039c995e00c3fd`.

Run [CLI, explorer and benchmark reproduction](PACKAGE-BOUNDARIES.md#reproduction) from both frozen roots, with absolute source paths and distinct explorer output files. Compare the public checkout reports after removing only `durationMs`.

The focused graph and sources slice runs from both frozen roots.

```powershell
$env:PYTHONPATH = 'tests/v5;.'
$modules = @('test_onboarding','test_evidence','test_publication','test_explorer','test_query',
             'test_reconcile','test_structure','test_knowledge_layout','test_freshness',
             'test_source.SourceTests.test_persisted_approval_and_binding_resume_in_a_new_host_instance')
foreach ($version in ($baseline,$candidate)) {
    Push-Location -LiteralPath $version
    python -B -m unittest -q @modules
    Pop-Location
}
```

## Developer results

- All eight package compatibility tests passed, covering 49 pairs in both cold import orders, patch paths, serialized class and exception identity, lazy verification loading and root explorer template lookup.
- The frozen candidate ran all 272 offline V5 tests. The five selections ran 10 CLI, two scale, 25 adaptive, 13 workflow and 222 remaining tests. Of these, 271 passed in the managed sandbox, including the 50-repository regression. The unchanged source-redirection test stopped at temporary junction setup and passed separately on both frozen pins with permission to create that fixture.
- All 59 focused graph and sources tests passed on both pins.
- All 20 BENCH-02R comparator tests passed on both pins. Archive parity JSON, CLI help, explorer help and generated explorer HTML matched byte for byte. Both archived modes reproduced 79 of 376, and both public checkout reports matched the baseline after excluding `durationMs`.
- The cross-version guided checkpoint test passed with 49 baseline and nine candidate CLI calls. The publication and source-state test passed with 26 baseline and 63 candidate calls. The candidate read the baseline's active revision and queried the published journey immediately after the split, then reused the saved registry and source approvals and passed the refresh and rollback checks.
- Both pending exchange roles were seeded on the baseline. The candidate retrieved matching packet data and completed both through approved synthetic publication. Both retained the four-attempt sequence, usage accounting and verifier separation.
- The frozen Online Boutique runs reproduced the prior accepted handler revision `rev:f5ebad9f5cde52d94b17a771bba44b3193b72c5840d49647b9251aef0f3cb34b` (222,839 bytes, raw Windows SHA-256 `bcff2ce58e7ff8d6af80cc96ca9155e1220d27b96aaa64cc9620a13002db2874`) and checkout revision `rev:0e313dd312638bf9c8874d0bd9762aef3a84943d2ffeee221d2f62456495a598` (236,562 bytes, raw Windows SHA-256 `365c7d31cfd809b580764b9acfc85e4c3a20715ab577f28db1538751e4fc3254`). Both graphs and the complete replay result matched byte for byte across the versions. The 5,627-byte result had SHA-256 `0744e83f92eaec364b54be52f56af5c8bfb13f5ab965842037095decd1ea7f08`. Both source readers were blocked during query, all six facts matched and all six citations rehashed. The handler, schema, denied mapping and invalidated evidence checks passed.

Native Linux and macOS, interactive browser rendering and external metadata access remain outside this Windows offline qualification. Independent QE should freeze the implementation and verify both import orders, prior state compatibility, generated explorer HTML and the graph-only query before package disposition.
