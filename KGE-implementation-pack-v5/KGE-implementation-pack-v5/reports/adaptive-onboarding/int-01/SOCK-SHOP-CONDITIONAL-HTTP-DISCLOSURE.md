# INT-01 conditional HTTP caller citation disclosure

This checkpoint corrects the [independent caller-side citation denial](SOCK-SHOP-CONDITIONAL-HTTP-CONTROL-QE.md) recorded at `3d01ea66586313515b97ee8a8388a2bfa56142aa`. Opt-in HTTP traversal checks the visible evidence of the raw call and its caller before enumeration. A missing decisive caller citation withholds that invocation before query counting or pagination. The graph does not reach the raw external reference through the withheld call. The same policy applies to an unbound call, preventing the fallback from signaling that a hidden conditional binding exists. A separately authorized call site sharing the same reference can still reach it. Provider-only citation denial preserves the authorized raw fallback. Default readers retain their original traversal behavior.

All 23 focused graph, compiler, reconciliation and query tests passed. The pinned script re-published `rev:b583e572c473275067502208174b699a878a01458c5e30cdf1f23cc1df01b029` and reproduced both conditional directions with eight decisive citations. Denying each of the five caller citations individually removed the raw invocation from opt-in enumeration and traversal. Denying each of the three provider citations removed the composed hop while preserving the authorized caller fallback. Both snapshot readers recorded zero calls. The focused two-call-site test also confirms that a suppressed call cannot consume a page slot or expose a next cursor.

```powershell
$env:PYTHONPATH = '.;tests/v5'
$env:GIT_CONFIG_COUNT = '0'
python -m unittest test_conditional_http test_query test_compiler test_reconcile
python KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-01/sock_shop_conditional_http_control.py demo-output/sock-shop-pinned
```

Use the absolute pinned source root from a frozen engine checkout. The native guided HTTP admission gate remains separate. No model or application ran.
