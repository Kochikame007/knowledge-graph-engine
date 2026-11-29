# BENCH-02R semantic comparator v2

**Developer handoff for independent QE.** Engine baseline `44c844b5eccf74289cd2f4e2e95ee0684da199af`. This benchmark tool reads a published canonical graph and an independently prepared reference. It supports ontology 1.0 through 1.2 and does not read acquisition prompts, transcripts or candidate model output. [Approved task](../../../tasks/BENCH-02R-semantic-comparator.md)

## Supported mappings

- **Declarations and associations.** `InterfaceContract`, `InterfaceOperation`, legacy `APIOperation` and `DataContract` use exact canonical IDs and owners. Semantic asset IDs are checked against their namespace, name, version and technical owner. `DECLARES_OPERATION`, `REQUEST_SCHEMA` and `RESPONSE_SCHEMA` retain the exact direction and roles.
- **Implementation and calls.** `IMPLEMENTS_OPERATION`, legacy `HANDLED_BY`, `CALLS` and `INVOKES` keep their predicate and directed endpoints. Calls also require the exact canonical call-site identity. A cross-asset external target is normalized only through one approved, identity-compatible published binding with usable reference and target proof. The edge's own evidence must support the independently expected occurrence. Containment and display-name similarity supply no implementation, invocation or delivery facts.
- **Declared delivery.** `DELIVERED_BY` and `PRODUCES` are scored only with the graph's explicit `claimClass: declared` and pinned proof. They represent delivery and artifact-production declarations. Canonical ontology 1.0–1.2 does not encode a typed Kubernetes deployment-to-service connection, typed Kubernetes or Terraform resource identities, or runtime rollout observation. Those expectations are reported as unscored. Unsupported engineering record kinds are listed separately.

## Reference and denominators

Keep the reference independent of the publication and frozen before comparison. Use the existing `assertions` inventory with `semanticReferenceVersion: 1`, an explicit list of `sourceScopes` entries (`enterpriseId`, `repositoryId`, `commit`), and optional `completeRelations`. For a comparable assertion, add `canonical` with `type`, `from`, `to` and, only for calls, `callSite`. For node declarations, use the canonical kind as `type`, with owner in `from` and asset ID in `to`. Use known canonical identities constructed from the independently established ownership and source facts. Each required evidence locator has `repositoryId`, `path`, `startLine`, `endLine` and `sha256`. See the [independent fixture expectations](test_compare.py).

Each family reports matched, missing, incorrect, unresolved and unscored rows. Recall divides matches by unique, supported reference identities. A unique expected claim remains in this denominator if its graph candidate is ambiguous or lacks proof. Duplicate reference identities and unsupported or underspecified reference claims are excluded and reported explicitly. For precision, list a predicate in `completeRelations` only when the reference exhaustively judges it over the supplied repository snapshots. The denominator is matched plus incorrect, proof-bearing predictions for these predicates. Predictions outside complete predicates are unscored unless positively matched. Unresolved predictions are visible and are excluded from precision. A zero denominator yields null. Coverage gaps and publication-level unresolved references remain visible and supply no hits.

Evidence records preserve repository, computed snapshot, path, range and digest. With `--checkout`, the comparator validates reference anchors against the local pinned blobs before admitting a fact to recall, even if the graph has no prediction. Digest mismatches, out-of-range spans and failed blob reads are reported as unscored reference proof. A supported, valid expectation with no prediction remains missing. Graph evidence is validated separately and cannot remove an otherwise valid reference from recall. If a repository has no blob reader, both sides report `not_rehashed` and require exact locator and digest alignment for a match. A broader line span can support a narrower independent anchor only when both digests verify against the same pinned blob. A valid digest by itself never establishes a semantic match.

Comparator v2 also accepts verified whole-file coverage of a valid independent line anchor for `InterfaceContract`, `InterfaceOperation`, `DataContract`, `REQUEST_SCHEMA` and `RESPONSE_SCHEMA`. Both digests must rehash against the same pinned repository, snapshot and path. Existing identity, ownership, direction and attached-evidence checks still apply, and every required anchor must be covered. Each match lists the proof modes in `proofModes`, drawing from `exact_anchor`, `bounded_range_coverage` and `whole_file_coverage`. The comparator prefers the narrowest valid match for each anchor. Whole-file coverage does not extend to occurrence-specific claims, deployment or other predicates. The independent reference format remains v1.

Archive mode uses the archived publication metadata for its source scope. For the pinned root-owned, unversioned shared `protos/demo.proto` declarations, it derives canonical identities and scores the reference's declarations and request/response associations. Archive implementation and call samples lack fully specified canonical symbol or call-site IDs. They remain unscored, along with legacy HTTP samples lacking exact owner identity and Kubernetes/Terraform expectations lacking graph predicates. A future independently authored reference can supply the supported exact keys. Archive mode treats predictions as open scope and produces no precision denominator.

## Reproduction and observed results

Windows x64, Python 3.14.3. From the repository root, with an already-present local Online Boutique checkout at `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`:

```powershell
$env:PYTHONPATH = (Get-Location).Path
$bench = 'KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding'
python -B -m unittest discover -s "$bench/bench-02r" -v
python -B "$bench/bench-02r/replay_archive.py" <pinned-local-checkout>
python -B "$bench/bench-02r/compare.py" "$bench/bench-02/deterministic/published-graph.json" "$bench/bench-02/reference-graph.json" --archive-result "$bench/bench-02/deterministic/result.json"
```

For a new independently authored inventory, pass its path and the published graph without `--archive-result`. To rehash cited ranges, repeat `--checkout REPOSITORY_ID=LOCAL_PATH` for each available repository. The comparator writes JSON to stdout. The parity replay invokes the unchanged historical scorer with real blobs from the local pin and checks its returned fields against the checked-in scores. It does not write benchmark artifacts.

All 14 focused tests passed. The two denominator findings reproduced against the previous comparator with and without predictions. The correction excludes both invalid references while keeping valid missing facts comparable, with or without rehashing. The archive mutation still scores the independently anchored synthetic `ChargeRequest`; the historical L4 score stays unchanged. The controls also exercise all seven semantic families, reversed and unrelated calls, distinct same-name owners, incorrect implementations, duplicate or invalid bindings, duplicate references, open scope and unrepresentable claims.

Both archived published modes reproduced **79 of 376** with the same graph revision and all historical scoring fields equal. A separate comparator run with `--checkout` verified the reference anchors and retained 0 of 86 comparable assertions, comprising 9 contracts, 15 operations, 32 schemas and 30 associations. Implementation, call and deployment had zero comparable reference rows in this archive view. They remain outside the recall figure. No new graph was acquired. [Historical replay output](archive-parity.json)

## Whole-file citation correction

Base `9219daf43c834081a9ad5fa38d24a47f7a321608`. All 20 offline comparator tests passed. The new controls cover both digest failures, invalid ranges, wrong snapshot/path/repository, absent rehashing, incorrect relation and direction, detached proof, mixed proof modes and excluded predicates. The unchanged pilot with its pinned reader scored six matches, all as `whole_file_coverage`, with a recall denominator of six and an open precision scope. Omitting `--checkout` yielded six unresolved pilot claims. Both results preserve denominator behavior. The five pre-existing unresolved deployment predictions in the pinned replay stayed unchanged. Both archived modes retained historical 79/376 parity and 0/86 semantic matches with the pinned reader. The new version does not rerun or qualify the full public benchmark or GATE-01. [Approved scoring handoff](../../../tasks/BENCH-02R-semantic-comparator.md#active-developer-handoff--whole-file-citation-compatibility) · [Unchanged pilot evidence](ONLINE-BOUTIQUE-LIVE-PREFLIGHT.md)

The unchanged pilot graph SHA-256 is `b4d8631ab906b51f7f0fc3601085cc4a13f16cf798f2e3913e30c6344cc57fba`. The independently prepared six-fact reference SHA-256 is `70874b3dc2cd3f7426d09ee49bd37cf62daab7c555ef5689db039c995e00c3fd`. From the repository root, use the existing local checkout at `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`. When scoring from an archive, substitute absolute paths to the existing pilot graph, frozen reference and checkout. Run the same pilot command without the checkout option for the unresolved control.

```powershell
$env:GIT_CONFIG_COUNT = '0'
$env:PYTHONPATH = '.'
$bench = 'KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding'
$pilot = 'demo-output/ob-prep-qe/pilot-graph.json'
$reference = "$bench/bench-02r/online-boutique-payment-reference.json"
$checkout = (Resolve-Path 'demo-output/qa-2026-11-28/online-boutique').Path
$repo = (Get-Content -Raw $reference | ConvertFrom-Json).sourceScopes[0].repositoryId
python -B -m unittest discover -s "$bench/bench-02r" -v
python -B "$bench/bench-02r/compare.py" $pilot $reference --checkout "$repo=$checkout"
python -B "$bench/bench-02r/compare.py" $pilot $reference
python -B "$bench/bench-02r/replay_archive.py" $checkout
foreach ($mode in @('deterministic', 'declarative')) {
    $record = "$bench/bench-02/$mode/result.json"
    $archiveRepo = (Get-Content -Raw $record | ConvertFrom-Json).repo
    python -B "$bench/bench-02r/compare.py" "$bench/bench-02/$mode/published-graph.json" `
        "$bench/bench-02/reference-graph.json" --archive-result $record --checkout "$archiveRepo=$checkout"
}
```
