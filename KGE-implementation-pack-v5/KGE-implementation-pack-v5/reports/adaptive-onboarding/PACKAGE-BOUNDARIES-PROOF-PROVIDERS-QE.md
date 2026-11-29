# Independent QA for the KGE proof and provider package moves

## Disposition

Recommend scoped acceptance at `a7403696cc23f9f90566d48e95e732e5e980902c` on `af8aa1958cfeaa6767fe9250dc861b2014e50459`. QE used clean Git archives on Windows with Python 3.12.14. The separate evidence commit `bc687609b919bfe63ffcfd6d9163a601ec4840aa` has the same engine and tests.

## Compatibility and offline tests

- All five package compatibility tests passed. The 32 legacy and canonical pairs shared module identity in both cold import orders. Legacy and canonical patches reached the same modules. The old ledger and usage class names resolved, provider errors shared class identity, and standalone imports left publication, runtime and CLI host unloaded.
- Independent AST comparison matched all 84 baseline Python modules after reversing the new import prefixes. Nine moved modules had thin aliases. The engine did not import benchmark or test modules. Both benchmark alias orders passed in the frozen candidate. The unrelated shared-worktree benchmark edit was left in place.
- Each exact pin passed all 88 focused proof and provider tests and 20 BENCH-02R comparator tests. The five disjoint candidate discovery selections covered 269 unique tests, including the 50-repository recovery and publication regression. Within the sandbox 268 passed and the source-redirection case stopped at temporary Windows junction creation. The unchanged case passed on each exact pin in the permitted host context.

## Pending exchanges and entry points

The supplied exchange probe seeded separate generation and verification fixtures in a baseline process and resumed both in a candidate process. Each retrieved packet matched its saved contents. The probe verified the two-generation and two-verification sequence and usage accounting of 13,725 reported tokens and 72,000 unreconciled tokens. QE checked both active publication records for separate reviewer and publisher identities.

CLI help, explorer help, rendered explorer HTML and archive replay JSON were byte-identical across the two versions. Both archived modes reproduced the historical 79 of 376. The pinned PiggyMetrics and Spring PetClinic reports matched across versions after excluding only `durationMs`. They matched three and four sampled facts respectively and two evidence digests apiece.

## Governed Online Boutique replay

Both fresh offline runs used clean source `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`, tree `a74a104f4f41aad8d50bbb479c1313f4b08dfbbc`. The registry SHA-256 was `94b0805ba0556a9ef3c2664e662ec53187f68c7e1ecc8eaadad385d804fa3510` and the payment reference SHA-256 was `70874b3dc2cd3f7426d09ee49bd37cf62daab7c555ef5689db039c995e00c3fd`.

- The stored handler revision `rev:f5ebad9f5cde52d94b17a771bba44b3193b72c5840d49647b9251aef0f3cb34b` was byte-identical across the variants and matched accepted Windows SHA-256 `bcff2ce58e7ff8d6af80cc96ca9155e1220d27b96aaa64cc9620a13002db2874`.
- The stored checkout revision `rev:0e313dd312638bf9c8874d0bd9762aef3a84943d2ffeee221d2f62456495a598` was byte-identical and matched accepted Windows SHA-256 `365c7d31cfd809b580764b9acfc85e4c3a20715ab577f28db1538751e4fc3254`.
- Both query readers were blocked. The Charge trace reached the same checkout caller with zero source reads and preserved the handler and both schema links. All six citations independently rehashed and all six frozen facts matched. Approval, absent and unapproved mapping, stale evidence, missing evidence and revoked evidence controls held.

## Reproduction and limits

Follow the [Developer commands](PACKAGE-BOUNDARIES-PROOF-PROVIDERS.md#reproduction) from the isolated engine roots. Logs, synthetic pending fixtures, stored revision files and independent probes are under `demo-output/ppqe`. [Structured results](package-boundaries-proof-providers-qe-results.json)

The Windows replay used scripted providers. Native Linux and macOS, interactive browser rendering, external metadata access and live providers were outside these checks. No workflows were dispatched. GitHub smoke remains disabled. This disposition covers the proof and provider moves.
