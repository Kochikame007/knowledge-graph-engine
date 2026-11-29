# GATE-01 declared deployment impact · namespace correction

Implementation pin `8a55af9bfea84254762d557edbc63c9bdad4a3f3` on the Architect's hold checkpoint `72131f9683ac01cae5365441ef9f5d4c84d34a31`. The engine tree is `076d687e9e1bb7b96925df9a431d1a5c3dd7138d`. [Approved correction](../../../tasks/GATE-01-deployment-impact.md#architect-disposition--namespace-overlap) · [Independent defect evidence](DEPLOYMENT-IMPACT-QE.md#mixed-namespace-proof-defect)

The proof preserves each literal namespace and requires equality for the selected caller and Service or Service and workload. Within the same supported base manifest set, an omitted declaration may overlap any explicit namespace. A potentially colocated declaration only competes when its Service name or pod template labels satisfy the corresponding lookup. Distinct explicit namespaces exclude each other. Neither a competing Service with a different port nor a second matching pod template can establish uniqueness. Independent build evidence still projects. If only the selector is ambiguous, the proven configured target still projects.

## Reproduction

Developer used Windows x64 with Python 3.14.3 and the existing pinned local source and approved registry. Run these commands from the shared repository, keeping the frozen archive and evidence under a fresh directory directly inside `demo-output`. This gives the existing QE lifecycle audit access to its accepted comparison file in the sibling `gsqe` directory.

```powershell
$env:GIT_CONFIG_COUNT = '0'
$root = (Get-Location).Path
$qe = "$root/demo-output/deployqe"
$scratch = "$root/demo-output/deploy-namespace-check"
$frozen = "$scratch/frozen"
$reports = 'KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding'
$source = "$root/demo-output/qa-2026-11-28/online-boutique"
$registry = "$root/demo-output/online-boutique-supervised-qe/deterministic/knowledge/config/scope.json"
$probe = "$frozen/$reports/online-boutique/deployment_impact_replay.py"
$reference = "$frozen/$reports/bench-02r/online-boutique-payment-reference.json"
New-Item -ItemType Directory -Path $frozen | Out-Null
git archive --format=tar --output="$scratch/engine.tar" 8a55af9bfea84254762d557edbc63c9bdad4a3f3
tar -xf "$scratch/engine.tar" -C $frozen
Set-Location -LiteralPath $frozen
$env:PYTHONPATH = 'tests/v5;.'
python -B -m unittest test_deployment_impact test_ontology test_compiler test_publication test_query test_structure test_go_grpc_proof test_node_grpc_proof -v
python -B "$qe/namespace-controls.py"
$env:PYTHONPATH = '.'
python -B -m unittest discover -s "$reports/bench-02r" -v
python -B "$reports/bench-02r/replay_archive.py" $source
```

Run the original governed replay in a retained workspace. Compare the complete JSON result to the checked-in [deployment result](deployment-impact-result.json), and compare the stored graph files byte for byte to the independently retained publication. Then reuse the unchanged QE scripts to check the pinned namespace substitutions, approved rollback and inherited 1.2 disclosure.

```powershell
Copy-Item -LiteralPath "$qe/source-oracle.json" -Destination "$scratch/source-oracle.json"
@'
import json
from pathlib import Path
import runpy
import sys

probe, source, registry, reference, scratch, qe = map(Path, sys.argv[1:])
result = runpy.run_path(str(probe))["replay"](scratch / "work", source, registry, reference)
expected = json.loads(probe.with_name("deployment-impact-result.json").read_text(encoding="utf-8-sig"))
assert result == expected
for key in ("revision", "baselineRevision"):
    filename = result[key].split(":")[1] + ".json"
    stored = Path("published") / "revisions" / filename
    assert (scratch / "work" / stored).read_bytes() == (qe / "work" / stored).read_bytes()
'@ | python -B - $probe $source $registry $reference $scratch $qe
python -B "$qe/recover-results.py" $probe $source $reference $scratch
python -B "$qe/lifecycle-audit.py" $scratch $probe $source |
    Set-Content -LiteralPath "$scratch/lifecycle-audit.json"
python -B "$qe/inherited-view.py" $scratch
```

## Developer results

- The unchanged synthetic QE probe reproduced all four false positives on `3abc3d7`. On frozen `8a55af9`, both Service competitor cases withheld the configured target, and both pod competitor cases retained it while withholding selection. The all-unqualified, same-explicit, distinct-explicit and nonmatching-label controls retained their positive results.
- All 64 focused engine tests passed on frozen `8a55af9`. New controls also cover mixed namespaces with only one candidate, unrelated Service names, and same-name Services with different ports.
- All 20 comparator tests passed. The archive replay matched QE's prior output byte for byte, with both historical modes scoring 79 of 376. An independent read-only check on the retained 1.2 and 1.3 graphs confirmed the same authorized invocation, zero disclosed invocations when its decisive citation was denied, and zero query source reads.
- The fresh governed replay at source `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712` matched the complete checked-in result. The stored handler and deployment graphs matched the prior QE files byte for byte. Deployment revision `rev:1ffc951db3482d2f86dac26723883139e72031b00b2795f2874b28a4fe9369eb` had raw Windows SHA-256 `4018d18f4ef6b8d4c59da3c51896e0b454fc6deef9454c65bb4da5d5226c0dd4`. All six comparator facts and 20 rehashed deployment citations were preserved with zero graph query source reads.
- QE's unchanged pinned substitutions produced two builds and zero configured targets or selections with the competing Service. The competing pod kept both builds and the configured target and withheld selection. A pod with unrelated labels preserved both builds, the configured target and selection.
- The unchanged lifecycle audit rejected the raw 1.3 proposal, rejected activation before approval, rolled back to the 1.2 handler revision and restored the 1.3 revision with separate reviewer and publisher roles. Both graph files kept their exact bytes. Freshness remained unknown after both rollbacks.

This is an offline Windows qualification of the supported base declarations. Native Linux and macOS, cluster namespace assignment, runtime traffic and deployment state remain outside the verified scope.
