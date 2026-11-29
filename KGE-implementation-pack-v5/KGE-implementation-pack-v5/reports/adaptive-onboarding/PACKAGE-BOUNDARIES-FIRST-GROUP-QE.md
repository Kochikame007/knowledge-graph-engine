# Independent QA for the first KGE package group

## Disposition

Recommend scoped acceptance of the benchmark, orchestration and acquisition package moves at `f36d46c8378f37b7481bab8ed6c65cd7ef63ff2c` on `78665b9d6370b27f9a52ff6d42ea2798ac8292b5`. QE ran isolated Git archives on Windows with Python 3.12.14. The separate Developer evidence commit `c2f6e22a9c20673cc068659effc33cce02f24c56` has the same engine and tests.

## Imports, entry points and persisted state

- All 23 legacy and canonical module pairs shared the same module object in both cold import orders. The compatibility suite passed the legacy and canonical monkeypatch locations, the legacy serialized class lookup and the CLI benchmark and test import isolation check.
- An independent AST comparison found 57 original engine modules unchanged after normalizing the moved import paths. It also checked the thin alias files and found no production dependency on benchmark or test modules.
- Top-level CLI help, explorer command help and the rendered synthetic explorer HTML matched byte for byte. The cross-version guided test used 49 CLI calls on the baseline and nine on the candidate. It resumed the baseline checkpoint in the same workspace and passed the recovery, cancellation and publication checks.
- Of 267 tests in candidate discovery, 266 passed in the sandbox. The remaining test stopped at Windows temporary junction creation before its KGE assertions. The unchanged source-redirection test passed on both the baseline and candidate in the permitted host context.

## Benchmark parity

Both legacy checkout benchmark commands reproduced their full baseline reports after excluding only `durationMs`. PiggyMetrics matched 3 of 3 sampled facts and Spring PetClinic matched 4 of 4. Each matched both cited evidence digests. All 20 BENCH-02R comparator tests passed. Archive-parity output was byte-identical across the versions and both archived modes reproduced the historical score of 79 of 376.

The two fresh governed Online Boutique runs used clean commit `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`, tree `a74a104f4f41aad8d50bbb479c1313f4b08dfbbc`. The input registry SHA-256 was `94b0805ba0556a9ef3c2664e662ec53187f68c7e1ecc8eaadad385d804fa3510`. The frozen reference SHA-256 was `70874b3dc2cd3f7426d09ee49bd37cf62daab7c555ef5689db039c995e00c3fd`.

- Both stored handler files for `rev:f5ebad9f5cde52d94b17a771bba44b3193b72c5840d49647b9251aef0f3cb34b` were byte-identical. Each was 222,839 bytes with raw Windows SHA-256 `bcff2ce58e7ff8d6af80cc96ca9155e1220d27b96aaa64cc9620a13002db2874`.
- Both stored checkout files for `rev:0e313dd312638bf9c8874d0bd9762aef3a84943d2ffeee221d2f62456495a598` were byte-identical. Each was 236,562 bytes with raw Windows SHA-256 `365c7d31cfd809b580764b9acfc85e4c3a20715ab577f28db1538751e4fc3254`.
- With both snapshot readers blocked in each version, the canonical Charge trace resolved the approved checkout invocation and reached `(*checkoutService).chargeCard` with zero source reads. Both schema links and the Node handler assertion were preserved. Six of six payment facts matched, and all six checkout citations independently rehashed. Publication approval, absent and unapproved provider mappings, and stale, absent and revoked evidence were checked in both replays.

## Reproduction and limits

Follow the [Developer commands](PACKAGE-BOUNDARIES.md#reproduction) from the isolated engine roots. QE retained the full discovery log, checkpoint split, stored revision files and audit scripts under `demo-output/pbqe`. [Structured results](package-boundaries-first-group-qe-results.json)

The governed runs used scripted providers. Native Linux and macOS, interactive browser rendering and external metadata access are outside these checks. No live inference or workflow dispatch occurred. GitHub smoke remains disabled. This disposition covers the first three package moves.
