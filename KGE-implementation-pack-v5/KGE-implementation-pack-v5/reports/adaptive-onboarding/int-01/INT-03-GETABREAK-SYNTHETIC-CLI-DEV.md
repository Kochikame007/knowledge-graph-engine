# INT-03 GetaBreak synthetic guided CLI checkpoint

The `getabreak-synthetic` profile brings the accepted direct Angular GET and Spring slot proof into the existing deterministic guided CLI. Deployment config `syntheticDirectHttp` version 1 binds one fabricated caller and one fabricated provider. Each entry requires its repository ID, exact local commit and tree, and a reserved `https://fixture.invalid/…git` origin. The exact known GetaBreak commit and tree IDs are denied. The profile also pins the caller path, reviewed objective, literal-authority service key and guided file and timeout settings. Source approvals and scoped `qualify_guided_http` grants remain independently required for both pins.

`guide prepare-native` builds both extractions and the exact conditional candidate. The native request binds the plan, session, objective, active base, registry revision, enrolled proof and limits, both approved source scopes and checkout identities, extraction receipts, and the exact binding and citations. A distinct reviewer selects that immutable candidate using the ordinary `guide review-native` and `guide approve-native` commands. Each `guide run` or restart requires the same approval and re-establishes the pair. The final graph must reproduce the reviewed binding, and both staged contributions carry the sealed approval linkage. Knowledge approval and publication recheck the current plan, scoped source authority and reviewer authority.

The existing graph-only `traverse --include-conditional` returns the binding in either direction, preserving both raw path identities and the literal authority and 1–64 character `[A-Za-z0-9_-]` segment condition. Its visibility remains subject to existing concept, assertion, binding, reference-state and evidence policy.

## Offline reproduction

Run from a clean checkout at this candidate. The synthetic CLI test creates and cleans its own Git repositories, host profile, approvals and publication store. It invokes each CLI command in a separate process, with transport and model-visible source reads trapped. Reader commands also trap ordinary source reads.

```powershell
$env:PYTHONPATH = '.;tests/v5'
python -B -m unittest -v test_cli.CliTests.test_synthetic_direct_http_rejects_real_origin_and_known_real_tree test_cli.CliTests.test_synthetic_direct_http_requires_paired_review_across_processes
python -B -m unittest -q test_direct_angular_http test_conditional_http test_petclinic_guided
$env:KGE_PETCLINIC_PINS = '<absolute path to local petclinic-source-pins>'
python -B -m unittest -v test_cli.CliTests.test_pinned_native_petclinic_requires_exact_review_across_processes
```

If a Windows desktop shell injects indexed remote Git config into its environment, clear only those variables in the disposable test shell before running the suites.

```powershell
Get-ChildItem Env:GIT_CONFIG* |
    Where-Object Name -Match '^GIT_CONFIG_(COUNT|KEY_\d+|VALUE_\d+)$' |
    ForEach-Object { Remove-Item -LiteralPath ('Env:' + $_.Name) }
```

## Scope

The complete synthetic inventory must fit the enrolled file cap. The timeout setting is bound to plan identity and retains the existing deterministic execution semantics. This checkpoint uses static extraction and independent human review of the exact native binding. The fixture origin and exact real-pin denylist delimit the supported fixture enrollment. Deployment owners remain responsible for choosing fabricated fixture contents. The evidence is for the synthetic CLI and the existing Petclinic regression only. Actual GetaBreak guided enrollment, source transfer, model dispatch and public publication require separate approval.

## Developer validation

Both synthetic CLI tests passed on Windows in 46.835 seconds. The renamed and shifted positive retained distinct raw caller and Spring paths and one cited conditional traversal in each direction. Controls withheld the binding with an absent registry mapping, denied reader binding permission, one denied decisive provider citation, default traversal, or a collection lookup. The replay also rejected missing and mismatched approval, stale registry state, denied source access, and revoked reviewer authority after the first job and after knowledge approval. Denied publication retained the previous active revision. The real-origin and known-real-tree controls attempted enrollment only and performed no source access.

- **Frozen engine `85327b899525a5a5d41facd6e71e36a020c8a702`.** An extracted `git archive` ran `python -B -m unittest -q test_direct_angular_http test_conditional_http test_petclinic_guided test_cli test_adaptive_guided` with both optional pin variables unset. 47 passed and four pin-dependent tests skipped in 291.841 seconds.
- **Pinned Petclinic regression.** With `KGE_PETCLINIC_PINS` pointing at the previously approved local pair, `python -B -m unittest -q test_direct_angular_http test_conditional_http test_petclinic_guided test_cli.CliTests.test_pinned_native_petclinic_requires_exact_review_across_processes` completed in the shared checkout. 35 passed and the optional GetaBreak source comparison skipped in 481.033 seconds. The Petclinic native CLI activated `rev:977da63da5604d2b5608e71465ba9e04ac27aaece813f055bd83db10fd106039` in a disposable store. Reader export SHA-256 was `b4c859a81b4e652f9151a1f001988fd5d31a3f62286aea76fd94ab0b168b8f4f`.
