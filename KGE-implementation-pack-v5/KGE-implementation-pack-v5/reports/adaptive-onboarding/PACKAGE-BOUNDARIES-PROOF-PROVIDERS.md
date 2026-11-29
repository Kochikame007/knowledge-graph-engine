# KGE subsystem packages · proof and providers

Implementation pin `a7403696cc23f9f90566d48e95e732e5e980902c` on `af8aa1958cfeaa6767fe9250dc861b2014e50459`. The candidate's `kge_v5` Git tree is `0753e1eb7c6b4842504cf8c525b66298a0002bc4`. This checkpoint covers the [approved proof and provider move](../../tasks/KGE-package-boundaries.md#active-developer-handoff--proof-and-providers).

## Baseline dependencies and move map

- `kge_v5.proof` owns `adaptive_verification`, `go_grpc_proof`, `node_grpc_proof`, `source_witness`, and `verification`. At the baseline, adaptive acquisition imports the verifier, which consumes the existing investigation producer, observations, semantic validation and source witnesses. The source witness uses the Go and Node proof modules. Publication imports the verification ledger on store construction, and ledger methods import the existing storage primitives when needed. Both deferred edges stay deferred.
- `kge_v5.providers` owns `fixture_qualification`, `model_codex`, `model_ollama`, and `supervised_exchange`. The CLI host creates provider adapters with the existing factory. Both adapters use the existing `RoleAdapter`, `AdaptiveReply` and `ModelProviderError` contracts. The adaptive executor and guided lifecycle consume fixture accounting and supervised exchange. Supervised exchange imports the existing usage types and functions.
- `execution.py` remains the shared adapter-factory and extraction-review unit. `agents.py` still joins role contracts and candidate-only review. `evidence.py` still joins snapshot reading, content protection and evidence records. `semantic.py` still joins semantic verification, identity and graph projection. Their existing boundaries and data contracts are needed by more than one group.

The baseline import listing was captured before the move. To reconstruct it, run `rg -n '^\s*(from|import) kge_v5' kge_v5` in the baseline tree. Normalizing just the new package prefixes gave the same AST and import edges for all 84 baseline Python modules. The package initializers contain only docstrings, and the nine public legacy paths alias the canonical module objects. Canonical callers use the new paths. The existing CLI entry point, host injection, explorer resource lookup and checkout benchmark entry point follow the [first-group map](PACKAGE-BOUNDARIES.md#baseline-dependencies-and-entry-points).

Existing tests patch `kge_v5.model_codex._run`, `kge_v5.model_ollama.http.client.HTTPConnection`, `kge_v5.fixture_qualification.monotonic`, `kge_v5.supervised_exchange.time`, and `kge_v5.execution.Thread`. The original patch paths are exercised by the focused suite. The compatibility probes also check the old serialized names for `VerificationLedger` and `ReportedUsage` and the shared `ModelProviderError` type.

## Reproduction

From the candidate root, archive the baseline and retain absolute paths to the report and local checkout pins. Developer used Windows x64 and Python 3.14.3.

```powershell
$env:GIT_CONFIG_COUNT = '0'
$root = (Get-Location).Path
$reports = 'KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding'
$baseline = Join-Path $env:TEMP 'kge-proof-providers-baseline'
New-Item -ItemType Directory -Path $baseline | Out-Null
git archive --format=tar --output="$baseline.tar" af8aa19
tar -xf "$baseline.tar" -C $baseline
python -B -m unittest discover -s tests/v5 -v
python -B -m unittest discover -s tests/v5 -p test_package_boundaries.py -v
```

The final discovery pass used an isolated `git archive a740369` and five disjoint `unittest discover` selections to cover all test modules in parallel. From the frozen candidate root, the same selections can be run sequentially.

```powershell
$env:PYTHONPATH = '.'
$groups = @{
    cli = @('test_cli')
    scale = @('test_large_acquisition')
    adaptive = @('test_adaptive_v1r', 'test_adaptive_guided', 'test_supervised_exchange')
    workflows = @('test_end_to_end', 'test_declarative_acquisition',
                  'test_semantic_foundation', 'test_shared_ownership')
}
$dedicated = @($groups.Values | ForEach-Object { $_ })
$groups.remaining = @(Get-ChildItem -File -LiteralPath 'tests/v5' -Filter 'test_*.py' |
    ForEach-Object { $_.BaseName } | Where-Object { $_ -notin $dedicated })
foreach ($group in $groups.Values) {
    $filters = foreach ($module in $group) { '-k'; "$module.*" }
    python -B -m unittest discover -s tests/v5 -v @filters
}
```

Run the relevant proof and provider slice on both engine pins. The second run reads the baseline files after changing directories.

```powershell
$env:PYTHONPATH = 'tests/v5;.'
$modules = @('test_adaptive_verification', 'test_adaptive_source_witness', 'test_go_grpc_proof',
             'test_node_grpc_proof', 'test_fixture_qualification', 'test_model_codex',
             'test_model_provider', 'test_supervised_exchange', 'test_agents', 'test_evidence')
python -B -m unittest -q @modules
Push-Location -LiteralPath $baseline
python -B -m unittest -q @modules
Pop-Location
```

Run the saved-exchange probe in separate Python processes. The baseline persists one generation packet and one verification packet in distinct synthetic workspaces. The candidate reopens both and compares each packet with the saved copy before completing the four-attempt exchange and approved publication.

```powershell
$probe = "$root/$reports/package_pending_exchange_replay.py"
$state = Join-Path $env:TEMP 'kge-proof-providers-pending'
New-Item -ItemType Directory -Path $state | Out-Null
Push-Location -LiteralPath $baseline
python -B $probe seed $state
Pop-Location
python -B $probe resume $state
```

Use the [first-group CLI, benchmark and governed replay commands](PACKAGE-BOUNDARIES.md#reproduction) on both roots. Resolve the checkout and registry paths once from the shared repository root so both variants use the same input. Compare the stored graph files directly with the existing graph probe. Compare benchmark reports after removing only `durationMs`. The Windows source-redirection test requires a shell that permits creation of the temporary fixture junction, as described in the same reproduction section.

The Online Boutique checkout was clean at `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712` with tree `a74a104f4f41aad8d50bbb479c1313f4b08dfbbc`. The input registry SHA-256 was `94b0805ba0556a9ef3c2664e662ec53187f68c7e1ecc8eaadad385d804fa3510`, and the independent payment reference SHA-256 was `70874b3dc2cd3f7426d09ee49bd37cf62daab7c555ef5689db039c995e00c3fd`.

## Developer results

- During the initial full run, the shared worktree's `kge_v5/benchmark.py` acquired the pre-group scorer contents. The committed candidate still held the compatibility alias. The live-worktree run consequently failed both benchmark alias subtests, and the temporary junction fixture could not be created in the ordinary sandbox. The frozen rerun uses the committed contents. The shared worktree edit was preserved outside the candidate and evidence commits.
- The frozen candidate ran all 269 V5 tests across five discovery selections. CLI passed 10, scale passed two, adaptive passed 25, workflow passed 13, and the remaining selection passed 218 of 219 in the ordinary sandbox. Both benchmark alias orders passed in the frozen tree. The one Windows source-redirection case passed separately on the frozen candidate and the baseline with permission to create its temporary junction.
- All five package compatibility tests passed. They cover 32 module pairs in both cold import orders, provider and proof legacy class lookups, legacy and canonical patch paths, lazy proof and provider imports, and CLI isolation from benchmark and test packages.
- The focused 88-test proof and provider suite passed on both engine pins. It covers proof and receipt checks, adapter guards, scoped usage and deadlines, and supervised restart and denial behavior.
- The candidate reopened the baseline's pending generation and verification packets in separate processes. Both retrieved packets matched their saved contents. Each workflow finished with two generation and two verification attempts, 13,725 reported tokens, 72,000 unreconciled tokens and approved synthetic publication.
- Both runs passed all 20 BENCH-02R comparator tests. Both archived modes reproduced 79 of 376. Archive parity JSON, top-level help, explorer help and synthetic explorer HTML matched byte for byte. The two public checkout benchmark reports matched after removing only `durationMs`.
- The frozen baseline and candidate Online Boutique replays reproduced the accepted handler revision `rev:f5ebad9f5cde52d94b17a771bba44b3193b72c5840d49647b9251aef0f3cb34b` (222,839 bytes, Windows SHA-256 `bcff2ce58e7ff8d6af80cc96ca9155e1220d27b96aaa64cc9620a13002db2874`) and checkout revision `rev:0e313dd312638bf9c8874d0bd9762aef3a84943d2ffeee221d2f62456495a598` (236,562 bytes, Windows SHA-256 `365c7d31cfd809b580764b9acfc85e4c3a20715ab577f28db1538751e4fc3254`). Both stored graph files matched byte for byte across the frozen runs and reproduced the accepted graph hashes. The Charge traversal matched six payment facts with both source readers blocked, zero query source reads and the previous handler and schema checks.

Independent QE should freeze the candidate, replay the import and pending-state checks, rerun the governed graph byte comparison, and record platform limitations. Native Linux and macOS, interactive browser rendering and external metadata access are outside this Windows offline qualification.
