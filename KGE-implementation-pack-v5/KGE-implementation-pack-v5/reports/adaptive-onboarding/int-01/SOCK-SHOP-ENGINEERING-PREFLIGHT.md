# INT-01 Sock Shop engineering preflight

Status **ready for Architect review**. The proposed first implementation slice is an offline, proof-backed HTTP caller-to-operation control. The existing engine has no native proof for the selected HTTP invocation, and its Spring adapter withholds the selected collection GET. A successful preflight alone therefore cannot qualify the dependency, controlled publication, or the wider local Qwen run.

The engine replay used `2138baf4665d88b010bb2986c84b5ffe1e5949f1`, the production tree at the time of review. Owner-approved milestone inputs are recorded at `860b1a40cd816c3c3bf0862c3e1d1a7e55b25567`. The collection GET below is an engineering witness chosen directly from source. Independent reference material and role outputs were outside this review.

## Inputs and replay

The probe checks the commit, tree and clean status for each locally available checkout before inspecting it.

- Front-end commit `52dee656f4423be041619bbb090205f912e00113`, tree `c6af37e72e9194d926f433fdb9162ac4dfd7562c`.
- Carts commit `f4e80051668c6a83359c41b03a27baefa590adc8`, tree `719295945b54ceb23df335590a4c39fc584209ca`.
- Deployment commit `9dff06fae4981921caec6a62393a6ebfce4b3e3f`, tree `176646b694c35ce328b0949f7acd0001bbc7a6e3`.

Replay from the repository root in PowerShell with the existing KGE test interpreter. The disposable store and role adapter callbacks are local and the callbacks fail if invoked. To reproduce against the frozen engine, set the import path to its exported package.

```powershell
$sourceRoot = (Resolve-Path 'demo-output/sock-shop-pinned').Path
$probe = (Resolve-Path 'KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-01/sock_shop_engineering_probe.py').Path
$engine = Join-Path $env:TEMP ('kge-sock-eng-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $engine | Out-Null
git archive --format=zip -o "$engine/engine.zip" 2138baf4665d88b010bb2986c84b5ffe1e5949f1 kge_v5
if ($LASTEXITCODE) { throw 'Failed to export the pinned engine' }
Expand-Archive -LiteralPath "$engine/engine.zip" -DestinationPath $engine
$env:PYTHONPATH = $engine
$env:GIT_CONFIG_COUNT = '0'
python $probe $sourceRoot
```

Developer result under Python 3.14 was exit 0. Guided preflight passed the three source checks with separate operator and reviewer identities. The ordinary scope choices and the direct adapter probe showed the following.

- Front-end inventory was 136 files without truncation. The root `call/.js` scope with 24 observed units and the `test` scope with nine both routed to `MODEL_ASSISTED`. The root sample contains the cart module and its endpoint module plus unrelated catalogue and metrics files. No scoped plain-JavaScript call mechanism was offered. The ordinary sample and scope selector therefore offer more than the intended excerpt set.
- Carts inventory was 63 files without truncation. Root `api/.java` routed to `DETERMINISTIC` using Spring mechanism v5 with 34 observed units. The initial sample omitted the controller. Direct inspection of `ItemsController.java` returned `UNSUPPORTED_ROUTE_DECLARATION`, retaining only `DELETE .../items/{itemId:.*}`. The collection GET is absent from the candidates.
- Deployment inventory was 197 files without truncation. Root `delivery/.yml` saw the Compose mechanism and still routed to `DEFER`. The Kubernetes child observed eight `.yml` files and also deferred. Direct catalog lookup offered no mechanism for the selected Kubernetes Service `.yml` or Deployment `.yaml`.
- The registry accepted a legacy `serviceKey → repositoryId` proposal, denied approval by its proposer in this policy, and rejected a typed `http` proposal with `INVALID_SCOPE`. The real source preflight used no provider mapping. Separately, invented graph objects confirmed one legacy exact bind and withheld a bind with absent mapping, wrong owner, method, path or version, and two matching operations. Those were in-memory matcher checks.

## First proof slice proposed for approval

1. Pin the source plan to the exact caller, endpoint-authority and Spring route witnesses. For the ordinary guided path, separate the approved paths and extents from scope discovery and enforce them at packet offering and source reads. Front-end evidence starts at `api/cart/index.js` and `api/endpoints.js`. `server.js` and `package.json` are needed only for claims about the mount or the request-library binding. Spring evidence starts at `src/main/java/works/weave/socks/cart/controllers/ItemsController.java`. Freeze these exact file and excerpt digests from the approved pin before any model-facing run. The probe used source approvals in a disposable preflight. It did not prove the stronger excerpt boundary.
2. In trusted extraction and proof, recognize only the supported CommonJS request call whose imported endpoint resolves to the default symbolic `carts` authority and whose pathname expression constructs the collection route. The public Express entry is `GET /cart`. It is separate evidence from the outbound expression. Show that the call target and endpoint factory are the actual, unshadowed bindings, that the exact supported request overload implies GET under verified package semantics, and how the default empty domain suffix was selected. Preserve the condition on the documented `--domain` override. Withhold the binding if the package behavior or conditional authority cannot be proved offline. The customer identifier is dynamic and code review did not establish a single-segment sanitizer. Any match is a declaration-level template match under stated conditions, not proof of the concrete URL for arbitrary inputs.
3. Extend the bounded Spring parser/proof just far enough to support an explicit class path combined with the controller's pathless GET `@RequestMapping` and its `getItems` handler. Match method and exact route structure with a documented template rule that preserves the raw `{customerId:.*}` constraint. Keep the item route and collection route distinct. If the same canonical key cannot be justified for this exact caller shape and target declaration, retain the unresolved result. Reuse existing `call.observed` and `api.operation` projection and `INVOKES`/`HANDLED_BY`, with full source-bound evidence for both facts. No ontology extension is needed for this proposed static control.
4. Propose a disposable, independently reviewed legacy mapping for the verified symbolic authority to the pinned Carts repository. The mapping authorizes owner selection. Reconciliation must still match method, canonical path, version and a unique provider operation. Publish through the existing contribution verification, review and revision flow. Require independent forward and reverse graph-only queries with both source readers denied. Include negative controls for a missing/unapproved or wrong-owner mapping, same-name competing routes, changed method or path, altered Spring constraint, alternate or shadowed request bindings, unresolved domain override, and denied or stale evidence. Record exactly which control withholds a fact and which leaves an unresolved reference.

Ordinary adaptive roles can independently investigate these source files as candidates once their paths are available. Native `SourceProof.check` for `invoke` and `reference` currently delegates to gRPC consumer proof and returns `GRPC_CONSUMER_UNPROVED` otherwise. Agreement between generation and verification cannot create HTTP proof. Ollama is adaptive-only, so the older combined-role `call.observed` check does not bypass that boundary. The proposed first slice qualifies a **static/scripted** control. A claim that Qwen contributed the critical HTTP invocation requires separately reviewed native HTTP semantic transport and proof integration, or an approved narrow way for adaptive proposals to reach the existing verified HTTP projection. The offline control and later run must report each fact's origin.

## Separate declared-deployment follow-up

The pinned `deploy/kubernetes/manifests` tree contains `01-carts-dep.yaml`, `02-carts-svc.yml`, `09-front-end-dep.yaml` and `10-front-end-svc.yaml`. The Carts Service and pod template declare namespace `sock-shop`, a `name: carts` selector match and port 80 through the Service and target container. The Front-end pod declares port 8079. These are candidate declarations for a later reviewed evidence join. Compose, Helm and other manifest variants cannot supply missing facts in this selection. Freeze one complete manifest set and prove scope eligibility, namespace, Service identity, selector, unique workload and actual port/protocol before teaching the deployment path to use it.

The existing deployment proof is scoped to verified gRPC consumer/handler facts and local module/build evidence in one contribution. It cannot join those three repositories for HTTP. Preserve deployment-owned evidence and require an approved cross-repository linkage rule before associating the source operation with this declared workload. A shared name, an image tag or a Service selector cannot bind an image to a source commit. Runtime DNS, actual endpoint delivery, deployment state and source-to-image provenance are presently unsupported. Hand off for review after proving application-only traversal, with explicit declarations about which deployment facts can qualify.

## Wider Ollama profile follow-up

The current opt-in `adaptiveRoleCalls` accepts exactly two. An omitted setting permits four calls per investigation under the role's overall job allowance. That behavior is insufficient for the proposed four per role per repository, 24 total. The next profile should bind those ceilings to the exact three repository routes and effective tool/excerpt allowlist, carry original role allowances and consumed reservations across restart, and count every started attempt. Existing host, job and scope ceilings still apply. Keep the two-call first-read behavior scoped to that existing profile. Review a separate profile implementation before enabling a four-call setting.

- Allocate one shared lane across repositories and both independent roles. Use the original monotonic stop, the earlier job bound and a limit of 180 seconds per call through the existing adapter and socket deadline checks. Persist the original run expiry and budget across restart or fail closed if expiry cannot be established. Apply no automatic retry or attempt reset. The existing guided 600-second repository limit can terminate either role with unused calls. Expose the effective allowance and record every stop reason.
- Enforce digests and extents in the offered files and all reads, and bound the actual serialized request and reply under the verified 8,192 context. The byte ceiling alone does not establish the token budget. Verify the full templated input and reserved output against the model's tokenizer or an independently justified conservative bound before dispatch. Record provider-observed usage when available, and measure latency and memory at the established boundaries.
- Independently qualify the disposable daemon and the exact runner process boundary using source-free KGE loopback success and non-loopback denial. Disabling cloud features is insufficient evidence for process egress. Start any real-source qualification only after source bounds, exact deadline and call counters, synthetic acceptance, isolation and the approved proof path have all cleared.

This review dispatched zero model calls, ran no target code, and published no graph. It establishes preflight readiness, the partial parser result and legacy matcher mechanics. The proposed source proofs, deployment join and real-run budget are implementation and acceptance gates.
