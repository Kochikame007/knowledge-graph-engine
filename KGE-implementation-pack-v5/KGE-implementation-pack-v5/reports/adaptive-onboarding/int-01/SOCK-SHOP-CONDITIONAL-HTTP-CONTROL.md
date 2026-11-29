# INT-01 conditional HTTP 1.4 offline control

This candidate implements the [approved conditional binding](../../../tasks/INT-01-governed-model-provider-integration.md#conditional-http-binding--architect-approval) from `56b0b4005555a7820b70700eabf5e0bf337a0980`. The prior [design](SOCK-SHOP-CONDITIONAL-HTTP-DESIGN.md) describes the condition and the independent proof prerequisites.

## Governed static result

The pinned script inspected full caller modules, confirmed the CommonJS imports, export and direct Express mount, and selected the exact POST waterfall callback through its enclosing registration. The bounded leaf parser established the explicit HTTP method, options flow, default authority declaration and one dynamic slot. The separate provider extractor proved the Carts POST and `addToCart`, and the script inspected the pinned Java route declaration scope for competing POSTs. Both sides were approved as separate local source scopes. The mapping had a separate reviewer. The fixed-pin script issued the trusted proof inputs and then used normal revision proposal, approval and publication. This establishes the declaration-level control on the approved pins. It has no application execution or runtime routing claim.

- Revision `rev:b583e572c473275067502208174b699a878a01458c5e30cdf1f23cc1df01b029`.
- Binding `binding:6b3a465e1972402a36893b00f7fd03eed599a12257808a2c4d285b42c2eaf118`.
- Handler `symbol:10ab583419647d7d0f2ef2eadbf1a13c241e32b1d6fc95cb2d9d10b26e219a42`.
- Eight decisive citations across the two snapshots. Denying any one withheld the conditional hop in both directions. Both graph-query source readers recorded zero calls.
- Default queries retained the unresolved caller reference. Explicit outgoing and incoming queries returned the same two-hop caller, operation and handler path and condition. The raw caller `/carts/{custId}/items` and provider `/carts/{customerId:.*}/items` remain separately visible.

Only `connections` and `traverse` accept `--include-conditional` in the CLI. Python `connections`, `paths` and `traverse` accept `include_conditional=True`. Existing query policy applies to all endpoints, decisive assertions, both owning repositories, binding, reference state and evidence. The returned conditional resolution includes its rule, explanation and evidence, with the raw assertion still pointing to the external reference. Existing consumers of unconditional `resolvedTargetId` keep their behavior.

The verifier recomputes the versioned binding from sealed proof inputs, two current contribution snapshots and the independently approved owner mapping. Equal raw method and version, one supported route shape and a unique possible provider are mandatory. The public graph validator rejects a forced condition, an unequal method or version, missing paired evidence, impossible source ownership, and activation under the wrong ontology version. Publication checks the recomputed graph and rejects a standalone submitted 1.4 graph. Neither model clients nor the ordinary legacy intake can issue these proof records.

## Validation and remaining gates

The 39 graph, CLI query, reconciliation, publication and shared-ownership tests passed. Another 19 deployment, Go proof and semantic tests passed. They cover default compatibility, both directions, shared-reference call-site isolation, wrong identities and mapping, route competitors, hidden endpoint and evidence, replacement, direct unverified 1.4 submission and exact historical restoration. The approved provider-only graph is checked by the independent pinned replay with its original revision `rev:f36dca672046d68c88dbe4e3cac8601af20cd6d91e76a91a5cc4c0691ab1bb90`. The implementation inherits the 1.2 proof filtering and accepts existing 1.3 deployment records.

Ordinary guided acquisition still needs a reviewed native HTTP proposal/witness contract and a trusted source producer for the two proof inputs. Current RPC-only native proof prevents role agreement from creating the HTTP record. The next offline work is the scoped extent and digest controls, independent role submission and registered same-snapshot CommonJS mount, package and eligibility proof described in the design. The fixed-pin control stays in replay tooling. No inference, source relay, dependency fetch or host configuration was used. The real-source Windows filtering authority and loopback gate remain separately unresolved. [Host boundary status](OLLAMA-REAL-SOURCE-BOUNDARY-QE.md)

## Reproduce

Run in the frozen KGE checkout with the existing Python interpreter. Pass the absolute pinned source root if the checkouts live outside the frozen engine.

```powershell
$env:PYTHONPATH = '.;tests/v5'
$env:GIT_CONFIG_COUNT = '0'
python -m unittest test_conditional_http test_ontology test_compiler test_query test_reconcile test_publication test_shared_ownership
python -m unittest test_deployment_impact test_go_grpc_proof test_semantic_foundation
python KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-01/sock_shop_conditional_http_control.py demo-output/sock-shop-pinned
python KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-01/sock_shop_post_control.py demo-output/sock-shop-pinned
```
