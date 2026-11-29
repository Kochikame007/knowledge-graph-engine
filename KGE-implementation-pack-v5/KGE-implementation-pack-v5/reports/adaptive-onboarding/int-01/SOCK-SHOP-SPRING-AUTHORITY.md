# INT-01 Sock Shop Spring annotation authority

The provider correction implements the [documented QE hold](SOCK-SHOP-POST-HTTP-PROOF-QE.md) at `fff1a0d645261dded9aaf5acd22c71a06d18ea98`. The conditional HTTP contract and caller proof are separate.

The narrow pathless JSON POST recognizer now reads the whole package and import prefix. It rejects another import of a protected type, any static import on demand, and competing named static imports. It recognizes comments and line breaks inside import declarations. The checked-in static logger import remains eligible. The same compilation unit cannot redeclare protected types or use the protected constant qualifier names outside the supported annotation positions.

Trusted extraction checks a complete bounded Java inventory under the same authorized snapshot before admitting the declaration. A possible same-package declaration of a protected name, or incomplete authority because of omitted, unreadable or unsupported source, withholds the route. The name scan is conservative about declarations in competing compilation units. It checks the checked-in Java source and supported Spring import names. It does not execute generators, resolve an installed classpath, infer deployed code or prove that a build ran. The standalone file decoder lacks the package authority required for the new declaration. The operational fingerprint changes so saved extraction cannot be reused under the old rule. Provider refresh rechecks package authority when Java changes or the change list is incomplete.

The real provider replay reproduced byte-identical revision `rev:f36dca672046d68c88dbe4e3cac8601af20cd6d91e76a91a5cc4c0691ab1bb90`, the same operation and handler IDs, the same controller digest, both graph-only directions and zero cross-repository bindings. The preserved fabricated `Good.java` passed governed publication. The original `Shadowed.java` with a competing static import published zero target operations and zero handler edges. Adding a same-package competitor under a different filename, while keeping the controller intact, removed the previously published route and handler on governed refresh. All graph-only controls made zero snapshot reads.

## Offline replay

All 45 focused extraction, reconciliation, query and end-to-end tests passed under Python 3.14.

Run from the frozen candidate root with the existing Python interpreter. Supply absolute paths when the source checkouts or QE scratch fixture live outside that root. The second probe reads only the preserved synthetic Java source files under `demo-output/sockpostqe/shadow`. It makes temporary Git repositories and never invokes Java.

```powershell
$env:PYTHONPATH = '.;tests/v5'
$env:GIT_CONFIG_COUNT = '0'
python -m unittest test_extraction test_reconcile test_query test_end_to_end
python KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-01/sock_shop_post_control.py demo-output/sock-shop-pinned
python KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-01/sock_shop_spring_authority_control.py demo-output/sockpostqe/shadow
```
