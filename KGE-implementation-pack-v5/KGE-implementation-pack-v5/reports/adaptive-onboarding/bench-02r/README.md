# BENCH-02R semantic comparator v1

**Developer handoff for independent QE.** Engine baseline `44c844b5eccf74289cd2f4e2e95ee0684da199af`. This benchmark tool reads a published canonical graph and an independently prepared reference. It supports ontology 1.0 through 1.2 and does not read acquisition prompts, transcripts or candidate model output. [Approved task](../../../tasks/BENCH-02R-semantic-comparator.md)

## Supported mappings

- **Declarations and associations.** `InterfaceContract`, `InterfaceOperation`, legacy `APIOperation` and `DataContract` use exact canonical IDs and owners. Semantic asset IDs are checked against their namespace, name, version and technical owner. `DECLARES_OPERATION`, `REQUEST_SCHEMA` and `RESPONSE_SCHEMA` retain the exact direction and roles.
- **Implementation and calls.** `IMPLEMENTS_OPERATION`, legacy `HANDLED_BY`, `CALLS` and `INVOKES` keep their predicate and directed endpoints. Calls also require the exact canonical call-site identity. A cross-asset external target is normalized only through one approved, identity-compatible published binding with usable reference and target proof. The edge's own evidence must support the independently expected occurrence. Containment and display-name similarity supply no implementation, invocation or delivery facts.
- **Declared delivery.** `DELIVERED_BY` and `PRODUCES` are scored only with the graph's explicit `claimClass: declared` and pinned proof. They represent delivery and artifact-production declarations. Canonical ontology 1.0–1.2 does not encode a typed Kubernetes deployment-to-service connection, typed Kubernetes or Terraform resource identities, or runtime rollout observation. Those expectations are reported as unscored. Unsupported engineering record kinds are listed separately.

## Reference and denominators

Keep the reference independent of the publication and frozen before comparison. Use the existing `assertions` inventory with `semanticReferenceVersion: 1`, an explicit list of `sourceScopes` entries (`enterpriseId`, `repositoryId`, `commit`), and optional `completeRelations`. For a comparable assertion, add `canonical` with `type`, `from`, `to` and, only for calls, `callSite`. For node declarations, use the canonical kind as `type`, with owner in `from` and asset ID in `to`. Use known canonical identities constructed from the independently established ownership and source facts. Each required evidence locator has `repositoryId`, `path`, `startLine`, `endLine` and `sha256`. See the [independent fixture expectations](test_compare.py).

Each family reports matched, missing, incorrect, unresolved and unscored rows. Recall divides matches by unique, supported reference identities. A unique expected claim remains in this denominator if its graph candidate is ambiguous or lacks proof. Duplicate reference identities and unsupported or underspecified reference claims are excluded and reported explicitly. For precision, list a predicate in `completeRelations` only when the reference exhaustively judges it over the supplied repository snapshots. The denominator is matched plus incorrect, proof-bearing predictions for these predicates. Predictions outside complete predicates are unscored unless positively matched. Unresolved predictions are visible and are excluded from precision. A zero denominator yields null. Coverage gaps and publication-level unresolved references remain visible and supply no hits.

Evidence records preserve repository, computed snapshot, path, range and digest. An exact locator and digest match can establish alignment to an independently captured reference without a fresh blob read. Its graph integrity is reported as `not_rehashed`. With `--checkout`, the comparator reads only local pinned Git blobs and reports verified digests or integrity errors. A broader line span can support a narrower independent anchor only when both digests verify against the same pinned blob. A mismatched or missing required locator cannot score. A valid digest by itself never establishes a semantic match.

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

All 12 focused tests passed. The archive mutation showed the old scorer counting the synthetic `ChargeRequest` node while leaving L4 matches unchanged. The new comparator scored the same independently anchored declaration as a hit. The positive fixture passed all seven semantic families, including declared delivery. Negative controls exercised proof gaps, reversed and unrelated calls, same-name owners, wrong implementations, duplicate and invalid bindings, duplicate references, open scope and unrepresentable claims.

Both archived published modes reproduced **79 of 376** with the same graph revision and all historical scoring fields equal. Separately, their new open-scope report found 0 of 86 comparable semantic reference assertions, comprising 9 contracts, 15 operations, 32 schemas and 30 associations. Implementation, call and deployment had zero comparable reference rows in this archive view. They remain outside the recall figure. No new graph was acquired. [Replay output](archive-parity.json)
