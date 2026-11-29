# INT-01 Spring authority refresh parity

This checkpoint addresses the [incremental restoration hold](SOCK-SHOP-SPRING-AUTHORITY-QE.md) recorded in `4b21de7d66280fb4aee7d31db77f5edd92a557e1`. A recognized route remains in contribution provenance while package or import authority is withheld. A later Java addition, removal or rename rechecks that authority within the existing inventory budget even when no supported route survived the preceding revision. Unrelated source changes retain existing refresh behavior.

A still-declared but unproved operation and its related handler and entry group are withheld from publication without marking their identities permanently retired. A retired declaration continues to use the existing tombstone path. Bookkeeping is sealed in the contribution. The extractor's operational fingerprint changes to avoid reuse of old authority state. Historical graphs and existing tombstones remain intact. The correction does not remove an already persisted tombstone from an earlier defective run.

## Evidence

- All 53 focused extraction, reconciliation, graph query, agent and publication tests passed.
- The original QE add-then-remove probe reproduced both the denial and same-pin restoration. The extended replay compared an incremental and a fresh publication for every tested pin. Operations, handlers, links and decisive citations matched for an added shadow, a removed shadow, an unrelated package, and renames into, within and out of the controller package. Every graph-only probe made zero source reads. Incremental and fresh revisions can differ because incremental publication retains historical evidence.
- The original static import negative still withheld the route. The genuine pinned provider replay reproduced `rev:f36dca672046d68c88dbe4e3cac8601af20cd6d91e76a91a5cc4c0691ab1bb90` and both directions to `addToCart`.

## Reproduce

```powershell
$env:PYTHONPATH = '.;tests/v5'
$env:GIT_CONFIG_COUNT = '0'
python -m unittest test_extraction test_reconcile test_query test_agents test_publication
python KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-01/sock_shop_spring_authority_control.py demo-output/sockpostqe/shadow
python KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-01/sock_shop_post_control.py demo-output/sock-shop-pinned
```

Use absolute source paths from a frozen engine checkout. Neither probe executes Java or a model.
