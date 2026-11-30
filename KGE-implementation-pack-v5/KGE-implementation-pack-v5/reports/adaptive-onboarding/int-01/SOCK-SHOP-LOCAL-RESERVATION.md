# INT-01 Sock Shop dummy transport reservation

This checkpoint adds a distinct `sock-shop-local-http/dummy/1` enrollment to the existing guided HTTP path. It binds the immutable caller and provider scope, four role-visible extents, role identities and destinations, run and session identity, approved runtime and deployment digests, and original expiry. A host-registered dummy role is required. `LocalHost` has no path to register this profile and an ordinary Ollama adapter is rejected. A deployment digest is an approval input. It supplies no evidence that an operating-system boundary is active.

The existing guided run lock and current-session check serialize the enrolled job. Every dummy call saves an ordinal, exact Ollama-shaped packet digest, source-byte charge, token reserve and call deadline before invoking the callback. The role sees an exact four-to-one countdown. The role and aggregate caps are four and eight calls, with zero retries. A request may contain up to 4,852 approved excerpt bytes, each role may send up to 14,556 and the run up to 29,112. The host-side investigation separately reads at most the exact four Git blobs, totaling 9,002 bytes on the real pin. Request and synthetic response envelopes are limited to 16 KiB each.

Rechecking authorization and the absolute deadline before the callback and after the response prevents late admission. The first job deadline is retained under the original eligible expiry, with a stricter 600-second job limit and 180-second call limit. Uncertain clock continuity withholds restart. A durable reservation without a trusted reply holds the run. A checked reply saved before plan application can resume without dispatching it again. Valid dummy usage is kept even when a response is rejected after measurement. The callback is synchronous and local. The real rendered-token gate, actual daemon response telemetry including rejected replies, and exact daemon and runner containment require separate independent qualification before any live release.

## Offline reproduction

```powershell
$env:PYTHONPATH='.;tests/v5'
$env:GIT_CONFIG_COUNT='0'
$replay='KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-01/guided_http_control.py'
python $replay --local-benchmark --restart --pinned demo-output/sock-shop-pinned
python $replay --local-benchmark --restart
python -m unittest test_local_http_qualification test_ollama_role_budget test_offline_qualification test_conditional_http
```

The unit controls cover both four-call roles and an exhausted aggregate, oversize request and response, retained rejected-response usage, expiry during a durable claim, ambiguous claims withheld across restart, recovery of a checked reply, and refusal of ordinary live-capable adapters. The guided controls use ordinary approved source and registry state, independent callbacks, proof, separate approval and publication, and graph-only reads. The crash fixture interrupts the first checked reply after its save and before its application, then resumes using a new `GuidedSessions` object. The role tape must contain only the original four calls.

All 26 focused regression tests passed on Windows with Python 3.14. The fabricated and pinned restart controls completed four dummy calls. The pinned control reproduced revision `rev:dc2a04bbfc88d7287ccb98d8fbd0860791d7975474f0e43bce8535e615ffd604` and conditional binding `binding:6b3a465e1972402a36893b00f7fd03eed599a12257808a2c4d285b42c2eaf118` with zero graph source reads.
