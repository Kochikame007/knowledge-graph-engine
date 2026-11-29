# KGE-INT-01 · Governed model provider integration

INT-01 adds a native, opt-in Ollama transport for adaptive acquisition and independent verification. The existing HTTPS gateway remains the path for an approved frontier model. Model quality is an outstanding benchmark question. The deterministic Online Boutique baseline remains 60 canonical entities, 83 relationships, 44 evidence records, 79 of 376 reference facts and an unsuccessful impact gate. [Baseline and impact gate](../reports/adaptive-onboarding/bench-02/gate-01/REPORT.md)

## Integration boundary

- The host owns role and destination configuration. The existing adapter factory creates each `RoleAdapter`, controls the invocation slot and enforces the call count and deadline. The adaptive executor continues to send the same declarative investigation plan and witness contracts. The earlier HTTPS profile shape works without changes, including its optional `X-KGE-Total-Tokens` header. Native Ollama is scoped to adaptive mode. Combined mode continues to use the existing gateway contract. [Host adapter](../../../kge_v5/cli_host.py) · [Factory](../../../kge_v5/execution.py)
- The guided preflight authorizes generation and verification for the exact repository and commit. Each role needs its own destination grant. The source reader checks scope and destination again before providing model input. Acquisition and verification must use different identities, destinations and callbacks. The deployment may use the same approved local daemon for both logical roles. The verifier still performs its own investigation, and deterministic evidence checks and publication approval remain mandatory. [Lifecycle admission](../../../kge_v5/lifecycle.py) · [Snapshot reader](../../../kge_v5/evidence.py) · [Adaptive verification](../../../kge_v5/adaptive_verification.py) · [Runtime](../../../kge_v5/runtime.py)
- The Ollama adapter reads the trusted daemon’s model listing and requires the configured tag and digest before sending content. It uses only a host-configured literal loopback address and port, with neither redirects nor environment proxies. Chat requests are non-streaming, schema-constrained and carry no provider tools. Plans pass the ordinary engine validation before any follow-up action. The destination, configured local model and transport settings are bound to the reviewed role provenance. [Ollama adapter](../../../kge_v5/model_ollama.py) · [Ollama Chat API](https://docs.ollama.com/api/chat)
- Complete prompt and completion counts from the provider become a measured total and split in adaptive metrics. The HTTPS gateway can continue to report the total alone. Missing usage remains unmeasured. Timeouts, reported context limits, output limits and invalid responses surface as distinct dispositions. Neither provider path was given a larger engine budget for INT-01. [Investigation accounting](../../../kge_v5/adaptive.py) · [Repository budgets](../../../kge_v5/adaptive_execution.py)

## Configure an approved frontier model

Use an HTTPS gateway that implements KGE’s adaptive request and response contract. The gateway must return the plan object directly and may send trusted usage in `X-KGE-Total-Tokens`. A raw provider chat endpoint has its own message envelope and is not a KGE-compatible gateway. Record the provider and pinned model in each role’s deployed configuration. Coordinate the role identity and version with the gateway operator so a reviewed plan does not silently change providers or models. The endpoint and egress approval must specify where source will be processed. No direct provider credentials are required in the project or in chat.

```json
{
  "models": {
    "frontier": {
      "generation": {
        "identity": "approved-frontier-planner",
        "version": "deployment-1",
        "destination": "frontier:planner",
        "model": "approved-provider-model-version",
        "url": "https://models.example.invalid/kge/plan",
        "tokenEnv": "KGE_FRONTIER_PLANNER_TOKEN"
      },
      "verification": {
        "identity": "approved-frontier-verifier",
        "version": "deployment-1",
        "destination": "frontier:verifier",
        "model": "approved-verification-model-version",
        "url": "https://models.example.invalid/kge/verify",
        "tokenEnv": "KGE_FRONTIER_VERIFIER_TOKEN"
      }
    }
  }
}
```

The values are configuration examples. A deployment owner must replace them explicitly. This task does not ship a cloud gateway.

## Configure the optional local profile

Run the approved daemon with cloud functionality disabled and outbound access controlled by the deployment. Set Ollama’s `OLLAMA_NO_CLOUD=1`, restart it through the normal deployment procedure, and verify the local-only setting in the daemon logs. KGE’s `localOnly` setting is a deployment attestation. It does not change the daemon’s configuration. Use an already installed, explicitly approved model and obtain its tagged digest from `GET /api/tags`. KGE neither pulls a model nor selects another one. [Ollama local-only settings](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features) · [Model listing API](https://docs.ollama.com/api/tags)

Example generation role inside the host’s `models.<profile>` configuration. Add the verification role with its own identity, destination and approved model settings. Either role may address the same daemon. `contextTokens` is an optional requested allocation and timeout is configurable within the existing engine deadline. A host must explicitly opt in to loopback HTTP for each local role.

```json
{
  "type": "ollama",
  "url": "http://127.0.0.1:11434",
  "allowLoopbackHttp": true,
  "localOnly": true,
  "identity": "approved-local-planner",
  "version": "deployment-1",
  "destination": "ollama:planner",
  "model": "approved-local-model:pinned-tag",
  "modelDigest": "REPLACE_WITH_THE_64_HEX_CHARACTERS_FROM_API_TAGS",
  "contextTokens": 8192,
  "timeoutSeconds": 30
}
```

## Source-free diagnostics and qualification

Grant the diagnostic principal the profile-specific `diagnose_model` operation, for example `[["frontier"]]` for the frontier profile. This grant allows a fixed, synthetic request and confers no source access or egress. The command exercises the actual role admission and one structured call per role.

```text
python -B -m kge_v5 --workspace <workspace> --host-config <host-config.json> --json model diagnose <profile>
```

A successful result reports role identity and version, provider type, configured model where provided, requested context, validated plan shape, elapsed time and available token usage. Check the actual effective local context with `ollama ps` while the model is loaded and record the backend version. Check a frontier role’s effective context in its gateway configuration or telemetry. If the provider omits tokens or effective context evidence, leave them unmeasured. Errors distinguish admission configuration and authorization, model availability or pin mismatches, transport and timeout, reported context exhaustion, malformed output and provider errors. No error body or source text is returned. A source-free smoke confirms adapter behavior only. [Ollama context and allocated context diagnostics](https://docs.ollama.com/context-length)

After role smoke succeeds, run the existing unfamiliar Protobuf and Forge fixtures through the ordinary guided lifecycle and evaluate the published graph against the archived independent expectations. The expected answers stay outside both role inputs. Preserve the model and tool transcripts, verification outcomes, source reads, token usage, timings and approvals. Qualify the pinned Online Boutique checkout only after this fixture run, and perform GATE-01 against its authorized publication. The deterministic graph-only trace remains the control. [Fixture expectations](../fixtures/adaptive-v1r/README.md) · [Historical scripted evidence](../reports/adaptive-onboarding/ar04-v1r/qualification.json) · [GATE-01 control](../reports/adaptive-onboarding/bench-02/gate-01/query-trace.json)

## Qualification status

- **Stage A, controlled adapter tests.** Seven provider tests and six adaptive planning tests passed. The suite covers JSON translation, verified pin and loopback handling, structured response rejection, measured usage, timeout and provider error mapping, diagnostic grants, and source-pin and destination authorization. The existing HTTPS transport and usage-header test also passed. A source-free CLI probe against a controlled HTTP fixture completed both roles over actual loopback transport. Its durations were 20 ms for acquisition and 16 ms for verification. The fixture supplied 9 prompt and 5 completion tokens per response. These counts are synthetic test inputs.
- **Stage B, live smoke.** Blocked. Ollama is installed, but the source-free `/api/version` probe on loopback returned `WebException ConnectFailure` with no listener observed. No approved local model or frontier gateway/profile was supplied. No live prompts were sent, no calls or tokens were consumed, and no model response, token measurements or live latency were available.
- **Stages C, D and E.** Waiting on live provider qualification. No unfamiliar-source live run, adaptive publication, new adaptive scores or adaptive GATE-01 result exists.

All 198 V5 regression tests passed on Windows x64 with Python 3.14.3 in 540.221 seconds. The affected provider, planning and HTTPS compatibility tests also passed after the final refinements. The production changes are limited to model integration, diagnostics and provider usage accounting. The GitHub smoke workflow remains disabled. [Reproducible checkpoint and production digest](../reports/adaptive-onboarding/int-01/checkpoint.json)

Qualify the chosen frontier deployment first for the main benchmark. Then test its ability to generate plans and witnesses in an unfamiliar source setting. If it produces valid candidates that fail source proof or correlation, isolate the first failing stage before revising the semantic design. Keep AR05-V2-CDE and provider quality comparisons outside INT-01 implementation.

## Active handoff · local Ollama evaluation

The Owner authorized a small local test followed by an end-to-end engine test if the small test passes. Use the approved installed `qwen3.5-9b-8k:latest` first on the frozen engine underlying `36cc513`, with a recorded model digest and 8,192 requested context. The current default daemon reports cloud enabled. Start a disposable loopback-only daemon on an unused port with cloud functionality disabled for that process, reuse the installed models, and verify the effective local-only setting. Keep the existing daemon and persistent configuration intact. No pulls, separate paid API, external source relay or workflow dispatch.

1. Run the source-free `model diagnose` entry point with separate acquisition and verification roles. Record structured response validity, cold and warm latency where observable, model-reported token usage, effective context, processor placement and RAM/VRAM. Independently check whether the recorded late-dispatch defect still exists on this pin using controlled local timing evidence. A valid smoke result alone does not clear that defect.
2. If the small test passes and source-bearing admission and deadline behavior are qualified, run the smallest approved synthetic source fixture through real acquisition, independent verification, governed publication and graph-only scoring. Use the existing fixture reference outside both role inputs, explicit finite budgets and zero retries. Report exactly which facts and citations KGE verified, both query source-read counts, timings, usage and the first failing stage. If admission or the deadline remains blocked, stop before sending source and report the smallest correction. Do not change production code under this evaluation.
3. Record whether this host and model are practical for a broader public benchmark. Preserve the Codex integration pending Owner review of both results. GitHub smoke stays disabled and AR05-V2-CDE stays held.

### Architect disposition · local smoke timed out

**Hold source-bearing Ollama.** The pinned local 8K model loaded and placed 32 of 33 layers on the RTX 4060 Laptop GPU. The real acquisition diagnostic timed out at 30.781 seconds before a valid response or measured usage. Verification and the end-to-end fixture did not run. QE also reproduced late local dispatch for both roles using a controlled HTTP double. [Independent QE](../reports/adaptive-onboarding/int-01/LOCAL-OLLAMA-EVALUATION-QE.md) · [Structured evidence](../reports/adaptive-onboarding/int-01/local-ollama-evaluation-qe-results.json)

Recommend a bounded Developer change, pending Owner approval, to carry the applicable engine deadline into Ollama admission and check it immediately before dispatch. QE should prove zero late sends after delayed admission or worker start for both roles and repeat one source-free diagnostic per role on the same pinned model and context, with a profile-local ceiling of 120 seconds and no retries. Record cold and warm latency, usage and memory before deciding whether to use the synthetic source fixture. Preserve production defaults, Codex support, the unrelated benchmark edit and workflow status.

## Active handoff · Ollama deadline fix and bounded retest

Owner approved the deadline fix and retest on 29 November 2026. Developer owns the scoped implementation. Carry the applicable absolute engine deadline to the existing Ollama role callback, use the earlier of the engine deadline and adapter cap across model admission and chat, and check before dispatch. Preserve existing defaults and ordinary callers. Include focused controls for both roles covering delayed admission, late worker entry and ordinary successful dispatch. Distinguish an in-flight request from a request that has never dispatched.

QE independently verifies the frozen candidate. If the timing controls pass, run one 120-second source-free diagnostic per role on the same pinned Qwen 9B 8K model and disposable local-only daemon, with zero retries. If both roles return valid structured replies and source-bearing admission qualifies, run the approved bounded synthetic fixture end to end. Record first failure or scoped pass, elapsed time and usage, resource telemetry, and graph-only results. Close all test-owned shells and daemon processes when finished. Codex remains installed pending separate review. Keep smoke disabled and AR05-V2-CDE held.

### Architect disposition · socket send boundary

Hold source-bearing Ollama at `2e1347b`. QE verified delayed-admission and late-worker protections at HTTP request entry. An offline check still showed delayed connection setup can cross the absolute deadline before the first request bytes are written. Developer may complete the already-authorized deadline correction at that boundary. Establish the socket under the remaining budget and recheck after connect and immediately before request write. QE independently checks both roles, positive dispatch and in-flight timeout with no retry. [QE report](../reports/adaptive-onboarding/int-01/OLLAMA-ABSOLUTE-DEADLINE-QE.md) · [Structured evidence](../reports/adaptive-onboarding/int-01/ollama-absolute-deadline-qe-results.json)

The source-free acquisition POST returned HTTP 200 at about 110 seconds, but the QE scratch parser failed before persisting the result. Verification made no call. Prepare and validate a capture-first harness against retained synthetic log fixtures. A fresh live smoke request must identify this prior dispatch and retain the 120-second profile and once-per-role limits. Keep source-bearing work held until independently qualified.

### Architect acceptance · offline socket deadline

**Accepted offline at `a2a9b9a7fb181208921b8ec874836762ce5b8d6f`.** Independent QE verified the socket deadline for both roles and the distinction between a withheld write and an on-time request with a late response. All 46 focused tests passed. The corrected capture path saved the KGE verdict and telemetry before interpreting the daemon log in synthetic checks. [Independent QE](../reports/adaptive-onboarding/int-01/OLLAMA-SOCKET-SEND-DEADLINE-QE.md) · [Structured evidence](../reports/adaptive-onboarding/int-01/ollama-socket-send-deadline-qe-results.json)

The next decision is one fresh source-free 120-second call per role, with zero retries, on the same pinned Ollama and Qwen 9B 8K model. The prior acquisition HTTP 200 did not preserve a KGE verdict, and verification made no request. Source-bearing use remains held until the source-free results and admission checks qualify. Codex integration and workflows remain unchanged.

## Active handoff · approved Ollama smoke and conditional fixture

The Owner approved one fresh source-free call per role, each with a 120-second limit and zero retries. Use engine `a2a9b9a7fb181208921b8ec874836762ce5b8d6f`, the independently checked Ollama 0.40.16 executable and `qwen3.5-9b-8k:latest` at 8,192 context with the model and binary digests recorded in the QE report. The earlier acquisition returned HTTP 200 at about 110 seconds, with its role verdict and usage lost to the prior runner. No verification call occurred in that attempt.

QE runs the normal diagnostic roles on a disposable loopback-only, cloud-disabled daemon. Save each structured verdict and telemetry before log parsing. If both roles pass and QE independently clears source-bearing admission, execute the bounded synthetic fixture through the normal guided acquisition, independent verification, governed publication and graph-only scoring. Preserve the benchmark reference outside role inputs. Report any blocker before source dispatch and the exact reason for stopping. Record timings, reported usage, evidence and the graph result. Close test-owned processes and verify cleanup. Keep Codex in place and GitHub smoke disabled. No separate paid API, external source relay, global configuration change or production edit is authorized under this evaluation.

### Architect disposition · source-free pass and fixture hold

**Both genuine source-free roles passed at `a2a9b9a`.** Acquisition took 117.641 seconds with 3,899 reported tokens. Warm verification took 62.750 seconds with 2,288 reported tokens. Each made one call, with zero retries. QE confirmed effective 8,192 context and capture-first recording. Sampled peak GPU use was 7,354 MiB, leaving 603 MiB free. The cold run had 2.359 seconds of headroom. [Independent QE](../reports/adaptive-onboarding/int-01/OLLAMA-CAPTURE-FIRST-SMOKE-QE.md) · [Structured results](../reports/adaptive-onboarding/int-01/ollama-capture-first-smoke-qe-results.json)

**Hold the synthetic fixture at deployment egress.** KGE's provider admission controls passed. The tested daemon was cloud-disabled and listened only on loopback. The daemon and model runner had no independently verified outbound restriction. Qualify a disposable exact boundary with a source-free loopback positive and non-loopback egress negative before any fixture source. QE cleaned the test-owned processes and verified the listener closed. Keep Codex and GitHub workflow status unchanged.

## Active handoff · Owner-directed synthetic Ollama run

After receiving the egress finding, the Owner directed QE to run the end-to-end test. Treat this as authorization for one previously used, deliberately fabricated two-file Protobuf fixture only, using the already verified cloud-disabled disposable loopback Ollama setup. Record process-level outbound enforcement as unverified unless independently established. This run does not qualify the deployment for real repositories or other data. Supply only the approved `catalog.proto` and `types.proto` from synthetic pin `87de748bcc1ed1e2183c6f31fa783c85ffd4c38b`. Keep all KGE source, model, role and destination admission checks.

Use frozen engine `a2a9b9a7fb181208921b8ec874836762ce5b8d6f` and the same Ollama binary and Qwen 9B 8K digests and context documented in the successful source-free smoke. Use at most two sequential 120-second calls per role, with no retries. Exercise ordinary guided adaptive acquisition, independent verification, separate review and publication, and score the published graph with source readers blocked. Keep the ten-fact fixture reference outside both roles. Persist exact role outcomes, provider usage, memory and first failing stage or verified graph outcome. Close test-owned processes and confirm cleanup. Keep Codex in place and GitHub smoke disabled. No production changes, downloads, separate paid API, outbound relay, global settings change or AR05-V2-CDE work.

### Architect disposition · fixture stopped at acquisition

**The Owner-directed run was incomplete.** Two valid model plans requested listing and then reading. KGE read 575 bytes locally after the second response. The approved two-dispatch cap blocked the next provider call, so Ollama saw inventory metadata only. The model received an advertised allowance of four then three calls, while the host permitted two then one. KGE staged a partial proposal with no candidates or independent witnesses. It stayed unapproved and unpublished, with no graph score. [Independent QE](../reports/adaptive-onboarding/int-01/OLLAMA-FABRICATED-FIXTURE-QE.md) · [Structured results](../reports/adaptive-onboarding/int-01/ollama-fabricated-fixture-qe-results.json)

The smallest next implementation proposal is to expose the effective scoped call allowance in each model request, including the need to reserve a submission turn, and make the already approved initial sample paths actionable for a direct read. Preserve role independence and source scope. Prove the packet contract offline before requesting another live run. Do not raise the global budget or infer model accuracy from this result. Codex stays in place and the real-repository deployment egress gate remains open.

## Active handoff · effective role budget and first read

The Owner approved the scoped correction and an independent rerun. Developer owns implementation. Make the model-visible remaining calls agree with the allowance actually enforced by the engine and the approved host profile across both roles, including on resume. Under this two-call Ollama profile, when approved relevant sample paths are already supplied, instruct the model to request those reads in the first response and reserve the final call for tool-free submission. Apply the same rule to independent verification without exposing acquisition output or reference answers. Scope tooling and evidence as before. Preserve other profiles and global budget defaults.

Exercise both roles offline and check the advertised counts, actual dispatch counts, first read and final submission, exact scope, adverse and restart behavior. Developer hands the frozen candidate, evidence and commands to QE. After independently verifying the correction offline, QE runs one fresh end-to-end test with the unchanged fabricated fixture, model and daemon pins, 8,192 context, two sequential calls per role at most, 120 seconds per call and zero retries. Preserve the prior synthetic-only outbound limitation and all KGE admissions. Score the exact ten facts after separate review and publication with both graph source readers blocked, or report the first failure. Record usage and cleanup. Keep Codex, host defaults and workflows in place. No broader source, paid API or AR05-V2-CDE work.

### Next milestone · real multi-repository Qwen qualification

The Owner directed the team to continue through a real multi-repository end-to-end run with local Qwen once qualification is ready, with more room in a bounded local profile. Keep the synthetic rerun in flight and prepare the real benchmark in parallel. Use the archived public Sock Shop application, independently pinning its [Node front-end](https://github.com/microservices-demo/front-end) at `52dee656f4423be041619bbb090205f912e00113`, [Java Spring carts service](https://github.com/microservices-demo/carts) at `f4e80051668c6a83359c41b03a27baefa590adc8`, and [deployment repository](https://github.com/microservices-demo/microservices-demo) at `9dff06fae4981921caec6a62393a6ebfce4b3e3f`. Clean shallow source checkouts are available under `demo-output/sock-shop-pinned`. Never build or execute the applications or their workflows.

- QE freezes a reference independently for one cart-item HTTP change-impact scenario across the three repositories, including caller and handler identities, method and route normalization, approved provider mapping, relevant declared deployment facts and citation anchors. Confirm exact source evidence and unsupported cases before acquisition. Keep the reference outside role inputs. Include absent or incorrect mapping and same-name controls, source denials and forward and reverse graph-only checks with both snapshot readers blocked.
- First establish the deterministic or scripted control and the smallest adaptive scope through the ordinary guided path. Identify specific proof or cross-repository resolution gaps. Distinguish existing extraction from local model contributions, scope coverage from whole-repository coverage, and declared deployment from observed runtime. Fix only evidence-backed prerequisites through a reviewed Developer handoff. A pass requires the predeclared critical cross-repository path, proof and normal separate review and publication. Report partial results without claiming the benchmark passed.
- Use the existing local Ollama path and already installed Qwen 9B 8K model. Use one role call at a time. Start the real benchmark profile with up to four calls per role per active repository, up to 24 calls total, up to 180 seconds per call, an overall 45-minute stop and zero automatic retries. Expose the effective allowance to the model. Use bounded scope and compact approved excerpts within the verified 8,192 context. Measure actual usage, latency and memory. Adjust only the benchmark profile when evidence justifies it. Preserve shared defaults.
- Before real source is passed to either model role, independently verify the exact disposable daemon and model-runner boundary with a source-free positive for KGE loopback and negative for non-loopback egress. Reuse host capabilities without new infrastructure or global defaults. Record any blocker requiring Owner action or a separate host permissions decision. When the synthetic proof path and real benchmark prerequisites are ready, QE runs the real benchmark and records the outcome without a second approval for the same bounded scope. Keep Codex installed and GitHub smoke disabled. No paid API or AR05-V2-CDE.

#### Sock Shop readiness findings

QE froze nine source-backed reference rows and published a three-repository baseline through normal review and activation. It found no cross-repository cart binding or applicable typed deployment path. The Node caller and Spring handler need supported static proof, and the intended typed HTTP mapping is outside the current admitted protocol set. The declared Kubernetes Service and workload can be checked in isolation, with cross-repository composition still open. The local model was not called for this baseline. Keep the first proof slice focused on the HTTP caller, handler and approved mapping. [Independent readiness](../reports/adaptive-onboarding/int-01/SOCK-SHOP-CART-ITEM-READINESS-QE.md)

The separate host readiness check identified a potential temporary Windows Filtering Platform boundary. It requires an authorized enforcement principal, and the current shell is not administrative. Verify the exact daemon and every runner image in a source-free test before opening any real benchmark excerpts. Keep the ordinary daemon and global policy outside the proposed scope.

#### Synthetic packet correction accepted offline

Accept `2138baf4665d88b010bb2986c84b5ffe1e5949f1` for the scoped two-call Ollama profile. Independent QE verified the `2 → 1` countdown in both roles across restart, zero additional sends and all ten facts in a governed scripted replay. The genuine rerun followed the direct-read guidance, then timed out at final acquisition after receiving the approved 575 bytes. No claim, verification or published graph resulted. [Independent QE](../reports/adaptive-onboarding/int-01/OLLAMA-ROLE-BUDGET-AND-FIRST-READ-QE.md)

Under the Owner's updated local-budget direction, QE runs one fresh isolated repeat on the exact same engine, model, daemon and fabricated pins. Use up to two calls per role with a local 240-second per-call ceiling, the existing supported 600-second guided job cap and zero retries. Retain all grants, capture-first and synthetic-only outbound limits. Record source proof, publication and blind ten-fact scoring if reached. On a new blocker, report its exact stage before another change.

#### Developer slice · HTTP caller and handler proof

Use the three pinned Sock Shop checkouts and the [engineering preflight](../reports/adaptive-onboarding/int-01/SOCK-SHOP-ENGINEERING-PREFLIGHT.md). The critical acceptance scenario is the explicitly declared cart-item POST. The neighboring GET is a control. Derive source witnesses from the public pins. Keep QE's frozen oracle out of implementation inputs. Deliver a bounded static proof and governed graph control first, using existing HTTP identities and reviewed mapping where they express the claim accurately.

Prove the CommonJS mount and exact HTTP call site's method, required path shape and conditional target authority. Prove the Spring handler, class constraint and pathless method annotation with exact evidence. Preserve the raw route constraint and its meaning. Authorized owner mapping must still require exact method, compatible route and unique provider. Preserve independent citation and denial controls for wrong method, path, provider, altered bindings, uncertain authority and denied or stale evidence. Require graph-only forward and reverse traversal with both readers blocked. Treat any unsupported compatibility as unresolved. Keep legacy callers readable. Return the separate adaptive HTTP proof design if existing candidate admission cannot reach the verified projection. Do not add a new ontology or broaden mapping authority without Architect review. No deployment edge, live dispatch or real source to a model in this slice.

**Provider proof held at `d189e7c`.** QE reproduced the real reviewed POST and handler path, then verified that a competing Java static import can supply a non-Spring annotation the new extractor attributes to Spring. Correct protected annotation and related imported symbol authority in this narrow matcher, withholding a route on unsupported or ambiguous bindings. Preserve the pinned logger import and exact positive publication, with an independent governed negative. The conditional caller relation remains a separate design review. [Independent QE](../reports/adaptive-onboarding/int-01/SOCK-SHOP-POST-HTTP-PROOF-QE.md)

**Spring authority retest held at `fc53163`.** The exact pinned positive and the prior annotation denial reproduced. An incremental refresh correctly removed the claim after adding a same-package competing declaration, but incorrectly failed to restore it after removing that declaration. A fresh ingest of the identical source pin and approval restored the handler. Require bounded re-evaluation of affected Java routes on relevant authority changes even if no accepted route survives in the prior revision. QE should prove refresh and clean ingest converge on supported facts and graph-only traversal across add, remove and rename, with an unrelated-package control. Preserve pinned historical graphs. [Independent QE](../reports/adaptive-onboarding/int-01/SOCK-SHOP-SPRING-AUTHORITY-QE.md)

**Scoped refresh correction accepted at `fe900a7`.** QE independently closed restore for an already recognized provider and matched six clean/refresh controls. The exact Sock Shop provider revision remained byte-identical. Incremental discovery of the first eligible controller in a previously unrecognized package still differs from clean ingestion on both the parent and candidate. Track that as a separate refresh gap. The Sock Shop benchmark uses fresh governed ingestion and must not claim general incremental parity. [Independent QE](../reports/adaptive-onboarding/int-01/SOCK-SHOP-SPRING-REFRESH-QE.md)

#### Local Qwen response capacity · explicit thinking control

The 240-second synthetic replay completed transport but ended at `MODEL_OUTPUT_LIMIT`. The final acquisition response used 2,552 input and 5,640 completion tokens at the exact 8,192-token context limit. Its structured plan was incomplete. Verification and publication did not run. QE recorded 12,757 provider-reported tokens across the two calls, of which KGE attributed 4,565 to the admitted first plan. [Independent evidence](../reports/adaptive-onboarding/int-01/OLLAMA-SYNTHETIC-240S-QE.md)

The exact installed model's read-only Ollama metadata lists a boolean thinking option with default true. Implement a narrow host-profile option for explicit thinking control through the existing local Ollama adapter. Validate the configured value, fingerprint it for plan and checkpoint compatibility, and send the supported top-level `think` field only for opted-in profiles. Preserve wire shape and identity for existing unset profiles. Keep token/context, source, plan verification and no-retry controls. Test wire payload, invalid config, changed-profile resume, and legacy behavior offline. [Ollama thinking contract](https://docs.ollama.com/capabilities/thinking)

After independent offline QE, repeat the same fabricated two-file run once with explicit `think: false`, the same two-call maximum per role, context and pin, 240-second call cap, 600-second guided job cap and zero retries. Check supported mode and returned signal, report exact usage including any rejected calls separately, keep witnesses independent, and score the full published graph before accepting. No real-repository source under this synthetic exception. Do not widen context by default or treat removing thinking output as a safety or proof control.

#### Real-source host enforcement decision

QE confirmed the active host token has no verified Windows Filtering Platform mutation authority. The reviewed no-network sandbox also blocks the required KGE loopback connection. The smallest remaining host option is one source-free trial and restart under an authorized Windows filtering operator, limited to the exact disposable daemon and runner identities. Require a reviewed helper and policy manifest, exact loopback positives and scoped IPv4 and IPv6 negatives, policy lifetime outlasting the workload, and verified cleanup. Do not change global firewall settings. A passing proof slice alone does not clear this deployment gate. [Independent host readiness](../reports/adaptive-onboarding/int-01/OLLAMA-REAL-SOURCE-BOUNDARY-QE.md)

The Architect checked an alternative on the pre-existing Ubuntu 24.04 WSL2 environment. An ordinary user created a disposable user/network namespace with only loopback, empty IPv4 and IPv6 main route tables and successful private loopback. WSL reported the RTX 4060 Laptop GPU. No Ollama executable was installed in WSL, and the distro stopped again after inspection. The official matching Linux release asset is 1.44 GB. No download was made. A separate decision would be needed to stage that binary outside the repository and qualify the exact daemon, GPU runner, model digest, shared loopback, inherited isolation and WSL interop before real source. [Official Ollama release assets](https://github.com/ollama/ollama/releases/expanded_assets/v0.40.16)

#### Thinking control accepted · operation claims next

Accept the opt-in provider setting at `d66337f`. Qwen completed all four live calls with `think: false` and 10,548 fully measured tokens. Separate review and publication produced four correct facts with zero query-time source reads. Both operations and four schema links remained missing. The acquisition plan put method and interface names in each other's fields, omitted schema references and received no operation witnesses from verification. This is a partial 4/10 result. [Independent QE](../reports/adaptive-onboarding/int-01/OLLAMA-THINKING-CONTROL-QE.md)

Developer may improve the shared RPC operation contract exposed to separate acquisition and verification roles. Specify which field holds the enclosing interface and which holds the method, and show a neutral valid operation with local schema reference objects. Independently direct verification to inspect the supported operation declarations in its own feedback. Use existing versioned semantic rules as the source of truth and bind changed role guidance to the reviewed profile or checkpoint. Do not change identity, relax proof, supply fixture names, share generation output or require schema slots where source proof legitimately leaves a gap. Replay the captured malformed claims unchanged and verify they remain withheld. Add an independently scripted complete control. If QE accepts the frozen correction, run one fresh synthetic repeat under the same think:false limited envelope, with exact graph-only scoring. Preserve the unrelated provider profiles.

**RPC guidance accepted offline at `a6ebc93`.** The corrected live roles finished all four calls and independent native proof validated two operations. The negative operation failed proof. Projection withheld the two supported operations for missing verified interfaces, and there were no independent schema declarations. The resulting authorized revision scored 0/10 with zero query source reads. [Independent QE](../reports/adaptive-onboarding/int-01/OLLAMA-RPC-OPERATION-GUIDANCE-QE.md)

#### Developer slice · RPC dependencies from native proof

Review and implement a narrow native proof output for the dependencies that the independently matched operation already entails on the approved pinned snapshot. The verifier checks the unique owning interface and both cited local schema bodies before supporting the operation. Return exact interface and schema declaration proof with scoped owner and distinct source citation for each. Project those proof-backed dependencies and typed links through the existing verification ledger and governed publication, with explicit provenance for facts derived by native proof. A model assertion, a nested name alone or mere presence of a candidate never supplies authority.

Limit this to native, unversioned same-owner contracts whose operation and both schema declarations passed the exact existing signature, import, identity and evidence checks. Preserve qualified-reference, cross-owner, missing, ambiguous and unsupported cases as appropriate gaps. No weakening of independent operation matching or caller proof. Test exact historical capture replay, a missing type, ambiguous or mismatched evidence, wrong owner/import and citation denial. Confirm authorized graph-only queries rehash evidence outside query and use zero source readers during query. Preserve stored revisions, representation and checkpoint compatibility. Independently establish offline replay before any fresh inference, and record remaining requirements separately from the real Sock Shop HTTP work.

**Offline dependency replay held at `31ddb30`.** QE replayed the exact previously captured Qwen replies and matched all ten facts with zero query reads. A separate two-operation fixture exposed order-dependent disclosure at a shared derived interface. The interface inherited unrelated sibling schema citations, making an allowed operation disappear when a denied sibling projected first. Attach decisive interface declaration evidence to the shared owner and keep each operation and association bound to its own full proof. Require order-independent, citation-filtered views and unchanged withheld outcomes for malformed and missing-type claims. Keep new inference held until requalified. [Independent QE](../reports/adaptive-onboarding/int-01/OLLAMA-NATIVE-RPC-DEPENDENCIES-QE.md)

**Scoped correction accepted at `d87a2e5`.** QE closed sibling citation order, preserved old sealed reviews, reproduced the exact captured Qwen replay at 10/10 with four independently rehashed citations and zero graph source reads, and preserved missing-type denial. Authorize one fresh fabricated-fixture run on this exact pin under the existing no-thinking, two calls per role, 240-second per-call, 600-second job and no-retry envelope. Keep the temporary deployment and source approvals within the previously accepted synthetic exception. Score new replies independently; the 10/10 capture replay is offline evidence. [Independent QE](../reports/adaptive-onboarding/int-01/OLLAMA-NATIVE-RPC-CITATION-ORDER-QE.md)

#### Conditional HTTP binding · Architect approval

Approve the opt-in ontology 1.4 approach in the [conditional HTTP design](../reports/adaptive-onboarding/int-01/SOCK-SHOP-CONDITIONAL-HTTP-DESIGN.md) for the bounded Sock Shop proof. Preserve both raw path keys and represent a potential declared relationship on the exact call assertion. Restrict it to the proved default authority and explicit single-segment value domain. Keep binding selection unique across eligible declarations and require an independently approved owner, exact method and version and decisive citations from both pins. Omit inferred runtime or deployment language. Carry inherited 1.2 and 1.3 authority and evidence behavior forward. An explicitly requested graph query may traverse it both ways, preserving the ordinary unresolved and exact binding behavior by default. Cover missing evidence or mapping, replacement, rollback and unchanged historical bytes before qualifying the adaptive candidate path. Activation and source permissions remain governed. No live Sock Shop run is authorized until the source boundary and the ordinary adaptive workflow are independently qualified.

**Static conditional control held at `30600e4`.** The governed positive reproduced both directions with eight rehashed citations and zero query source reads. QE verified denied citations withheld the composed path. An opt-in caller query still displayed the original raw invocation after a decisive caller citation was denied. Suppress the affected conditional-call view, including raw invocation and reference reached only through that call, when a decisive caller citation is denied. Preserve separately authorized claims and ordinary default callers. Verify each caller-side denial, both directions and pagination. Keep native guided proof preparation independent and retain the prior Spring refresh hold. [Independent QE](../reports/adaptive-onboarding/int-01/SOCK-SHOP-CONDITIONAL-HTTP-CONTROL-QE.md)

**Scoped static conditional disclosure accepted at `24d969f`.** QE reproduced the exact pinned graph and both directions, all eight source digests, caller evidence denials and the authorized unresolved fallback under provider-only denials. Both readers recorded zero calls. This closes the opt-in view defect for the static control. The normal guided HTTP proof and host boundary remain independent work. [Independent QE](../reports/adaptive-onboarding/int-01/SOCK-SHOP-CONDITIONAL-HTTP-DISCLOSURE-QE.md)

#### Developer slice · guided HTTP proof admission

While QE verifies the conditional-query correction, implement the next bounded offline path through the existing guided lifecycle. Accept a scoped, structured HTTP caller proposal and independently supplied witness locators. Keep proof conditions, provider mapping and publication authority in KGE. Use trusted pinned-source re-reading to establish the CommonJS client, module resolution, mount, POST call site, conditional authority and route shape. Combine it through the already approved 1.4 contract with the independently verified Spring provider. The regular guided path must produce the same attested HTTP proof inputs as the static qualification without replay code injecting proof. Use scope-aware source evidence and keep role-visible paths and excerpts limited to an exact profile-approved path, range and digest manifest.

Validate with the pinned Sock Shop static scope and a differently named fixture. Script both independent roles through normal admission, review and publication. Deny malformed or stale locators, outside reads, mismatched roles, unsupported authority, mapping or route ambiguity, and missing evidence. Both query readers must stay blocked with zero calls. Report the provider and consumer fact provenance separately. Keep deployment composition and the wider profile accounting as follow-on requirements. No real source to a model or host configuration change at this stage.

**Guided HTTP held at `c0858e9` on provider inventory.** QE reproduced the exact guided graph and scope, citation and publication controls. A token-equivalent Java annotation spelling concealed a competing provider route from the inventory and incorrectly left the graph path eligible. Correct the provider uniqueness check to consider the supported Java token grammar, including legal spacing and comments. Reuse the bounded source parsing rules and withhold uniqueness on unsupported forms that may compete. QE independently checks the pinned positive and both equivalent competing declarations, alongside inert comment or literal and noncompeting controls. Preserve the separate real-source host hold. [Independent QE](../reports/adaptive-onboarding/int-01/GUIDED-HTTP-PROOF-ADMISSION-QE.md)
