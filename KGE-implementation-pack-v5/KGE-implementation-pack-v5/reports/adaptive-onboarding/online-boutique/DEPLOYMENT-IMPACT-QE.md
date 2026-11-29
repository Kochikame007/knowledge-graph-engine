# Independent GATE-01 declared deployment impact review

## Disposition

Recommend **hold** at `3abc3d7e7c2c91df3b490e71fb0ca6f366375dc7`. The pinned Online Boutique declarations, publication, graph traversal and rollback reproduced. The reusable proof can still assert a unique short-name Service or selected workload when a relevant explicit and omitted namespace could overlap under the same base deployment. The evidence-only Developer handoff is `acdec5238781a193c2d04622e1ce01f899933761`. QE used a frozen Git archive on Windows with Python 3.12.14.

## Mixed namespace proof defect

The bounded proof must establish that a Service name and pod selector are unambiguous within the deployment namespace they can affect. The recognized manifest set permits both explicit namespaces and omissions. `configured_service` and `selected_service_port` currently compare exact namespace values. This drops a potentially colocated competitor before checking uniqueness.

- In a differently named synthetic base, a second Service with the same short name preserved the configured target in both explicit/omitted placements. Two matching pod templates in potentially overlapping namespaces also preserved a unique selected target in both placements. All-unqualified, same-explicit, disjoint-explicit and nonmatching-label controls preserved the expected valid results.
- Using the retained Online Boutique contribution and a controlled pinned-reader substitution, QE added a same-name Service declared in `accounts` to an existing manifest-set member. The original caller and Service both omit namespace, so their deployment namespace could also be `accounts`. The proof still produced two builds, one configured target and one selection with no gap. An explicit `accounts` Deployment with matching pod labels and a different image independently preserved the same false uniqueness. A nonmatching pod label was the positive control. These substitutions exercised proof only and were kept outside publication.
- Withhold the affected short-name resolution when a same-name Service might share the unqualified namespace, and withhold selection when a potentially colocated workload matches the selector. Preserve the independent build facts, and preserve the configured target when only the selection is ambiguous.

## Independent source reference and governed replay

QE froze the expected rows from the local Git objects before running acquisition. The [structured results](deployment-impact-qe-results.json) contain the source oracle and its SHA-256 `d7bfd16123d948bbe91f91c8afde6a2d3f4ad76b0094243aa23624390b07ebcc`. The two expected build contexts were `src/checkoutservice` and `src/paymentservice`, each with its own Dockerfile, literal artifact image and declared workload container named `server`. The separately frozen network expectation was `PAYMENT_SERVICE_ADDR=paymentservice:50051`, TCP, with port 50051 and explicit target port 50051 on the payment container. Both pinned resources omit namespace, and the Service selector matches `app: paymentservice`.

The clean pinned repository was `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`, tree `a74a104f4f41aad8d50bbb479c1313f4b08dfbbc`. Early activation required approval. Distinct reviewer and publisher identities activated ontology 1.3 revision `rev:1ffc951db3482d2f86dac26723883139e72031b00b2795f2874b28a4fe9369eb`. The graph audit found both build and image paths and eight deployment assertions. The Charge trace went backward over `INVOKES`, then forward through `CONFIGURED_TARGET` and `SELECTS_WORKLOAD`. The ChargeRequest trace added the incoming `REQUEST_SCHEMA` hop. The existing handler and schema links remained intact. Both snapshot readers were blocked throughout the queries and recorded zero calls. All 20 distinct deployment citations independently rehashed against pinned blobs. BENCH-02R retained all six frozen payment facts.

The graph and proof controls reproduced the exact recorded paths and citation IDs, the 11 controlled input mutations, and the three manifest read denials. Each dependency stopped where its proof failed. Independent build facts survived manifest failures, and name-only inputs produced zero deployment evidence. The engine suite also exercised wrong-port composition in both directions and decisive citation authorization.

## Disclosure and rollback

QE denied the checkout Dockerfile citation in the published 1.3 graph. The invocation, Service and workload endpoints stayed visible, but the dependent configured path disappeared and the existing invocation remained. Denying the existing caller citation separately withheld the typed invocation in both the accepted 1.2 checkout graph and the 1.3 graph. Raw 1.3 proposal without verified contributions returned `VERIFICATION_REQUIRED`.

Both rollback proposals required separate approval. The permitted publisher switched first to the previous 1.2 handler revision, then restored the 1.3 revision by history. Both stored graph files retained identical bytes throughout. The previous 1.2 graph also matched the earlier accepted raw handler file. The reader's unrestricted and citation-denied 1.3 views reproduced after reactivation. Both rollback receipts marked source freshness unknown.

## Regression and reproduction

All 62 focused engine and 20 comparator tests passed. Both archived modes retained 79 of 376. The source-redirection fixture passed in the permitted Windows host context. The broader 280-case discovery belongs to the Developer's earlier checkpoint.

Use the [Developer replay](DEPLOYMENT-IMPACT.md#reproduction) from the exact engine archive. QE retained the approved workspace and separate scripts in `demo-output/deployqe`. The initial local result exporter failed after the replay had published and completed its assertions, so QE recovered the paths and control results directly from the retained publication. The independent probes are `namespace-controls.py`, `recover-results.py`, `lifecycle-audit.py`, and `inherited-view.py`. The replay used scripted roles. Runtime connectivity, rollout state, overlay processing, native Linux and macOS and live providers are outside this result. No application or manifest execution or workflow dispatch occurred. GitHub smoke remains disabled.
