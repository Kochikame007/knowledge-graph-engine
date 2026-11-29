# GATE-01 declared deployment impact

Developer owns implementation. QE independently verifies a frozen candidate. The Architect owns disposition. Start from the accepted graph and source package pin `7836d9d21754038ba68b4ad357d431f1e0013fd7` or its documented descendant. Use the approved local Online Boutique checkout at `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712` and the existing governed payment-handler and checkout-consumer replay.

## Outcome

From the published graph, trace `PaymentService.Charge` and the associated request schema through the established payment handler and checkout invocation to their owning modules, build artifacts and declared Kubernetes components. Show where to review rollout impact from an incompatible contract change. Runtime traffic, deployment state and the need for a port, selector or configuration change remain unknown.

## Proof requirements

- Reuse the existing Skaffold discovery and build relationships where they carry the right meaning. Prove each build context's module ownership and the literal image identity linking the Skaffold artifact to the correct workload container. Keep build, configuration, declared connectivity and runtime claims distinct.
- Bind the already-proven checkout call to the same client connection constructed using `PAYMENT_SERVICE_ADDR`. Prove the caller workload's configured target as `paymentservice:50051`, then resolve the Service and its port and target port to the uniquely selected payment workload using namespace, pod-template labels and container port evidence. Preserve the exact ownership and direction of each relationship. Treat name matches, containment and isolated env values as insufficient.
- Inspect current graph contracts before adding types. Record the concrete source-to-fact proof chain and compatibility of each proposed node or edge with storage, authorization, publication and traversal. If the existing ontology cannot represent a declared resource or dependency truthfully, send the minimal versioned extension for Architect review before implementing that part. Continue independent proof and review work in the meantime.
- Implement the [Architect-approved 1.3 contract](../reports/adaptive-onboarding/online-boutique/DEPLOYMENT-IMPACT-CONTRACT.md#architect-disposition), including the declared image predicate, exact Service endpoint correlation and inherited 1.2 evidence and publication behavior.
- Reuse approved pinned readers, evidence validation and separate reviewer and publisher authority. Unsupported or incomplete inputs produce explicit gaps. Production matching must work on a differently named fixture and must not depend on benchmark paths, names or expected answers. See the [pinned source references](../reports/adaptive-onboarding/online-boutique/SUPERVISED-COMPARISON.md).

## Independent acceptance

1. Replay the governed workflow on the pinned source. Show that publication requires approval and that the distinct reviewer and publisher both participate. Preserve the existing handler, checkout caller, operation and both schema links, plus all six frozen BENCH-02R facts under comparator v2. Keep the historical score and comparator scope intact.
2. Freeze the expected build and declared deployment facts separately from the comparator and keep them outside acquisition and verification. From the published revision, verify the exact typed path and citations, then rerun the graph-only GATE-01 queries and a targeted trace. Block and count both snapshot reader entry points during query. Expected source reads are zero. Rehash each new citation separately against the independently pinned source and report remaining limitations.
3. Withhold dependent deployment conclusions when controls break image/context ownership, caller connection or address, namespace, selector uniqueness, Service port or target port, or the container port evidence chain. Repeat with missing, stale and unauthorized evidence, and with name/containment alone. Preserve independently proven facts in each partial result.
4. Provide the candidate and source commits, reproduction commands, relevant engine and comparator regression results, revision and evidence identifiers, and exact graph-only outputs. QE repeats the positive and negative checks independently and reports its disposition to the Architect.

Offline static proof and scripted roles are in scope. Live inference, source relay, app or manifest execution, deployment infrastructure, GitHub smoke and AR05-V2-CDE are out of scope.

## Architect disposition · namespace overlap

**Hold candidate `3abc3d7e7c2c91df3b490e71fb0ca6f366375dc7`.** Independent QE reproduced the governed 1.3 publication, exact endpoint paths and rollback. It also reproduced false uniqueness in the presence of a relevant explicitly named namespace and an omitted namespace that can overlap at deployment. The positive pin remains reproducible. [QE report](../reports/adaptive-onboarding/online-boutique/DEPLOYMENT-IMPACT-QE.md) · [Structured evidence](../reports/adaptive-onboarding/online-boutique/deployment-impact-qe-results.json)

Keep literal namespace identities and require established colocation before admitting a short-name or selector match. Separately consider possible colocation when ruling out competitors. An omitted namespace may overlap an explicit namespace in the supported base, so a same-name Service blocks short-name resolution and a matching pod template blocks selector uniqueness when that ambiguity applies. Preserve build facts in both cases and preserve the configured target when only workload selection is ambiguous. Two distinct explicit namespaces and irrelevant names or selectors provide positive controls.

Developer owns the bounded namespace correction. QE independently reruns both explicit/omitted placements, the retained source-proof controls and the exact governed Online Boutique replay. Preserve the revision bytes, six comparator facts, denied-evidence behavior, rollback and zero query-time source reads.

## Architect acceptance · declared deployment

**Scoped offline acceptance at `8a55af9bfea84254762d557edbc63c9bdad4a3f3`.** The exact diff requires established namespace colocation and accounts for possible overlap when excluding competitors. Independent Windows QE closed both overlap cases and reproduced the full governed result byte for byte. Both Charge and ChargeRequest reached the declared deployment path, with both readers blocked and zero calls. QE verified both build paths, eight deployment assertions, 20 citation digests, six frozen comparator facts, restricted disclosure and approval-bound rollback and reactivation. All 64 focused and 20 comparator tests passed. [Independent QE](../reports/adaptive-onboarding/online-boutique/DEPLOYMENT-IMPACT-NAMESPACE-QE.md) · [Structured evidence](../reports/adaptive-onboarding/online-boutique/deployment-impact-namespace-qe-results.json)

This closes the scripted static Online Boutique payment path. Broader live adaptive acquisition, other repositories and runtime behavior remain separate qualification work.
