# INT-01 Sock Shop collection POST proof

**Developer disposition: partial.** The provider declaration publishes through normal review. The exact cross-repository binding is held at the current graph contract. This report covers the offline implementation slice approved at `6eb670ac727adb36f966bf3841946919d26990c8`. It uses the [three public source pins](SOCK-SHOP-ENGINEERING-PREFLIGHT.md#inputs-and-replay). Independent reference material stayed outside Developer inputs.

## Provider publication

Spring mechanism v6 recognizes a narrow pathless `@RequestMapping` with an explicit `RequestMethod.POST` and JSON consumes clause under a literal constrained class route. The parser checks the recognized annotation imports, controller and method depth, and the correspondence between the named path variable and the handler parameter. The evidence record covers the whole controller. Other method annotation shapes retain partial coverage. The selected operation keeps the class route `/carts/{customerId:.*}/items` and handler `works.weave.socks.cart.controllers.ItemsController.addToCart`. The distinct item DELETE remains available. The neighboring collection GET stays unproved by this mechanism.

The offline replay published the pinned Carts contribution using normal deterministic ingestion, a separate publication reviewer and a publisher. With both snapshot readers blocked, graph queries traversed the `HANDLED_BY` relationship from the operation to `addToCart` and in reverse. Both readers recorded zero calls.

- Published revision `rev:f36dca672046d68c88dbe4e3cac8601af20cd6d91e76a91a5cc4c0691ab1bb90`.
- Operation `api:c8d898289adf0527adee39fd18234da862ba833649a4450eae5c1533ca713d0e`.
- Handler `symbol:10ab583419647d7d0f2ef2eadbf1a13c241e32b1d6fc95cb2d9d10b26e219a42`.
- Normalized whole-file evidence SHA-256 `5655d2a9b1b7d1fbbd7381badfe28f1c18d3dd37b79c5d0f2319ce85976b1918`.

## Caller declaration and binding blocker

The replay reads and rehashes exact approved ranges in `server.js`, `api/cart/index.js`, `api/endpoints.js` and `package.json`. The pinned server imports and mounts the exported cart app. That app declares an inbound `POST /cart` and its add-item waterfall passes the `request` package an options object with explicit `POST`, JSON and the path expression `endpoints.cartsUrl + "/" + custId + "/items"`. The nearby collection GET invokes a different overload and has no explicit method. The endpoint module selects `http://carts/carts` with its empty-domain default and can change the authority via `--domain`. Source review and range rehashing establish these declarations on the pin. They do not establish runtime reachability, dependency behavior under monkey-patching, deployment identity, or bound values for `custId`. The replay withholds a caller contribution. The existing combined-mode call evidence verifier expects a different call form, and normal adaptive invocation proof only covers gRPC.

An engineering representation of the caller template is `/carts/{custId}/items`. An approved mapping can identify the provider owner. It cannot prove the caller's runtime value satisfies Spring's `.*`, that the value remains one URI segment, or that the two path forms are identical. The existing legacy matcher leaves this template unresolved when tested against the actual published provider operation. Forcing the binding with the same approval ID fails canonical model validation with `BINDING_CONFLICT`. A synthetic reference with a copied provider key proves the exact matcher mechanics only. The production graph emitted zero cross-repository bindings.

The disposable mapping had `serviceKey=carts` and `repositoryId=repo:carts`. The proposer could not approve it. The separate reviewer approved registry revision and proposal digest `5172d09bbdac65f4fa54f304233459a38700d2a2c3c47e3f02f75cb0f99e7686` and receipt `approval:5172d09bbdac65f4fa54f304233459a38700d2a2c3c47e3f02f75cb0f99e7686`. The synthetic exact-key control also withheld resolution for missing or wrong ownership mapping, wrong method, extra path segment, wrong version and competing operation. The provenance checks cover cross-snapshot citation, revoked source permission and stale registry authorization.

## Decision required for the next slice

Approve the smallest way to express and validate a conditional, evidence-bearing HTTP relationship between two distinct path forms. The caller proof needs to establish the unique CommonJS import and mount, the actual request binding and options flow, the default authority condition and the single-slot concatenation independently of the provider. The provider keeps its raw route identity. The join must require exact method and version, an independently reviewed unique provider mapping, and an explicit compatibility rule with its value-domain and authority conditions. Unknown overrides, shadowed imports, route constraints outside that rule and ambiguous targets withhold resolution. Citation denial must withhold a composed claim whose caller or provider proof is hidden. Legacy exact-key bindings must keep their existing interpretation. Do not generate a graph-only cross-repository positive until this rule and its independent negative controls are approved.

For Qwen, first approve a path and extent allowlist enforced on offered files and reads. Adapt existing separate generation and verification candidate intake to carry just the HTTP method, caller site, authority/path shape and source locators. A trusted, source-rereading proof must derive the caller independently, reject unsupported claims and attach the decisive citations to the verified projection before ordinary governed publication. Agreement between models is insufficient. An offline scripted replay should check that same admission, evidence, join and graph-query boundary before live use. Deployment linkage and the wider live Ollama budget remain separate.

## Replay

The final replay passed 38 extraction, reconciliation and query tests under Python 3.14. Run from the exact candidate checkout root using the existing Python interpreter. Pass an absolute source root when keeping the clean public pins outside that checkout. The disposable control denies model-facing policy actions, executes no fixture application code and removes its runtime and source approval state on exit.

```powershell
$env:PYTHONPATH = '.;tests/v5'
$env:GIT_CONFIG_COUNT = '0'
python -m unittest test_extraction test_reconcile test_query
python KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-01/sock_shop_post_control.py demo-output/sock-shop-pinned
```
