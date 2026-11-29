# Independent QA for the KGE graph and sources package moves

## Disposition

Recommend scoped acceptance of the graph and sources moves at `7836d9d21754038ba68b4ad357d431f1e0013fd7` on `aac8ea68f956d23a7037e97313c5b9c8106c51ed`. QE used clean Git archives on Windows with Python 3.12.14. Evidence commit `604d23299a4f20d469c7a59b6b677084ccdb5c91` has the same engine and tests. The unrelated shared benchmark edit was preserved outside the qualification archives.

## Compatibility and offline tests

- All eight package compatibility tests passed. The 49 legacy and canonical pairs shared module identity in both cold import orders. Patch locations, old serialized names, error identity and lazy publication and verification passed. The root explorer template was byte-identical and remained accessible through both modules.
- An independent AST comparison matched all 95 baseline modules after normalizing the import routes and the explorer template path expression. The 17 moved legacy modules were thin aliases. Production did not import benchmark or test modules.
- Both versions passed 59 focused graph and source tests and 20 BENCH-02R comparator tests. Five disjoint candidate discovery selections ran 272 unique tests. The managed Windows sandbox passed 271, including the 50-repository regression. The remaining case stopped at temporary junction creation before the KGE assertions. The unchanged source-redirection test passed on both exact pins in the permitted host context.

## Persisted state and entry points

The cross-version guided scenario resumed the baseline checkpoint with 49 baseline and nine candidate CLI calls. The publication scenario used 26 baseline and 63 candidate calls. Immediately after the split, the candidate read the baseline active revision and queried its published journey. It then reused the saved registry and source approvals and passed the stale proposal, refresh and rollback checks.

Both synthetic pending exchange roles were seeded on the baseline and reopened in a candidate process. Each retrieved packet matched its saved contents. Both completed the four-attempt sequence and reached publication. The active records retained separate reviewer and publisher identities.

CLI help, explorer help, generated explorer HTML and archive replay JSON matched byte for byte. The two archived modes reproduced 79 of 376. PiggyMetrics and Spring PetClinic matched their baseline checkout reports after excluding only `durationMs`. They matched three and four sampled facts respectively and two evidence digests apiece.

## Governed Online Boutique replay

Both exact roots ran the packaged graph probe against clean Online Boutique `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`, tree `a74a104f4f41aad8d50bbb479c1313f4b08dfbbc`. The input registry SHA-256 was `94b0805ba0556a9ef3c2664e662ec53187f68c7e1ecc8eaadad385d804fa3510`. The payment reference SHA-256 was `70874b3dc2cd3f7426d09ee49bd37cf62daab7c555ef5689db039c995e00c3fd`.

- Handler `rev:f5ebad9f5cde52d94b17a771bba44b3193b72c5840d49647b9251aef0f3cb34b` matched byte for byte, 222,839 bytes with raw Windows SHA-256 `bcff2ce58e7ff8d6af80cc96ca9155e1220d27b96aaa64cc9620a13002db2874`.
- Checkout `rev:0e313dd312638bf9c8874d0bd9762aef3a84943d2ffeee221d2f62456495a598` matched byte for byte, 236,562 bytes with raw Windows SHA-256 `365c7d31cfd809b580764b9acfc85e4c3a20715ab577f28db1538751e4fc3254`.
- The complete graph-only replay record was byte-identical, 5,627 bytes with SHA-256 `0744e83f92eaec364b54be52f56af5c8bfb13f5ab965842037095decd1ea7f08`. With both snapshot readers blocked, the Charge trace reached the same checkout caller with zero reads. All six facts matched and an independent audit rehashed all six citations. The handler, both schema links, and the approval, mapping and evidence denials were preserved.

## Reproduction and scope

Follow the [Developer commands](PACKAGE-BOUNDARIES-GRAPH-SOURCES.md#reproduction) from the isolated engine roots. The full discovery logs, CLI splits, saved exchange fixtures, stored graph files and query audits are under `demo-output/gsqe`. [Structured results](package-boundaries-graph-sources-qe-results.json)

The governed and synthetic runs used scripted roles. Native Linux and macOS, interactive browser rendering, external metadata access, live providers and deployment-impact proof were outside these checks. GitHub smoke remains disabled. No workflow dispatch occurred.
