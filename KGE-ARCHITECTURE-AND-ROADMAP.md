# Knowledge Graph Engine (KGE)
## Architecture, decisions and development roadmap

**Active project direction · 28 November 2026 · Architect-owned**

This document owns architectural direction, sequencing and the [current task](#current-task). The [decision register](KGE-ARCHITECTURE-DECISIONS.md) owns decision rationale. The [documentation handoff](KGE-DOCUMENTATION-HANDOFF.md) defines precedence, ownership and migration. Implemented contracts, approved security policies and historical evidence retain their respective authority.

## 1. Product vision

KGE is a standalone, local-first, enterprise knowledge acquisition and graph engine. It should enable a developer or AI software-engineering agent to understand an application, its technical and eventually business behavior, its dependencies and the potential impact of a change, with traceable evidence. It is not the AI-DLC harness itself, a repository chatbot, a code search index, or a graph visualization product alone. The harness can consume KGE through a separate context interface.

The key ambition is **adaptive acquisition**: unfamiliar technology should primarily be an investigation problem rather than a requirement to change KGE production code. The engine should choose existing deterministic mechanisms, approved reusable rules, or bounded model-assisted investigation as appropriate. It should learn proposed reusable acquisition methods, validate them independently and reuse approved versions on unrelated repositories. No promise of universal language comprehension or perfect static analysis is made.

### A concrete example

Given an app code with a UI, account service, shared contract repository and downstream services, KGE should answer which interface is invoked, which implementation handles it, what request and response schemas apply, which consumers depend on them, and what potential impact follows from a change. A source-declared call is not proof that the call occurred in production. Missing evidence means unknown, not no dependency.

For Online Boutique, our concrete release gate asks what would be affected if `PaymentService.Charge` or `ChargeRequest` changes. The current deterministic graph can locate the payment application and its npm packages but cannot identify the operation, schema, implementation or checkout consumer. That is the gap we are trying to close.

## 2. Scope and boundaries

| Dimension | Intended scope |
|---|---|
| Intake | One repository, multiple repositories under an app code, or multiple app codes participating in a Journey or Discovery. |
| Enterprise model | Optional organization/department/app-code levels; identity and membership supplied by approved registry, not guessed from source. Journeys are participation, not ownership. |
| Knowledge | Structure, symbols, interface and data contracts, implementations, calls, messaging, dependencies, build/configuration/delivery, deployment declarations and eventually business/compliance knowledge. |
| Initial environment | File-based local workspace, cross-platform Python implementation, Git-pinned sources, no graph/vector database requirement. |
| Enterprise integration | Approved GitHub host and metadata discovery, scopes, read-only source authorization, enterprise mappings; Helios, auditing and compliance integrations later, when access and contracts are available. |
| Not in current POC | Distributed execution, arbitrary executable AI-generated parsers, autonomous publication approval, unrestricted model egress, model fine-tuning, comprehensive runtime tracing. |

## 3. Target architecture

```mermaid
flowchart TD
  U[User objective and approved scope] --> P[Acquisition planner and gap assessment]
  P --> X[Unified adaptive executor]
  X --> D[Trusted deterministic mechanisms]
  X --> R[Approved declarative capabilities]
  X --> I[Bounded model-assisted investigation]
  L[Versioned acquisition library] --> R
  I --> Q[Proposed capability and independent validation]
  Q --> A[Independent capability approval]
  A --> L
  D --> O[Source observations and evidence]
  R --> O
  I --> O
  O --> S[Semantic interpretation and correlation]
  S --> V[Independent verification authority]
  V --> C[Verified repository contributions]
  C --> G[Global reconciliation and canonical identities]
  G --> H[Independent publication review]
  H --> K[Immutable published knowledge]
  K --> E[Authorized query, explorer and context]
  G --> P
```

This is the **target**, not a claim that every arrow is implemented. Today explicit deterministic, combined, adaptive and declarative modes exist; unified automatic selection, fallback and learned-method generation remain pending. The runtime owns durable jobs and lifecycle; no competing queue or graph store should be introduced.

| Layer | Responsibility | Existing implementation landmarks (verify against local HEAD) |
|---|---|---|
| Source and registry | Approved scope, source pins, repository and technical identity | `source.py`, `inventory.py`, `registry.py`, `structure.py` |
| Acquisition lifecycle | Requirements, readiness, checkpointed batches, jobs | `ingestion_plan.py`, `lifecycle.py`, `queue.py`, `runtime.py`, `execution.py` |
| Acquisition mechanisms | Recognition, extraction, correlation, capabilities | `mechanisms.py`, `mechanism_catalog.py`, `extraction.py`, `correlation.py` |
| Adaptive reasoning | Trusted source tools, planning, role execution | `investigation.py`, `adaptive.py`, `adaptive_execution.py`, `agents.py`, `cli_host.py` |
| Reusable acquisition | Persistent approved rules and interpreter | `acquisition_library.py`, `declarative.py` |
| Semantic and evidence | Observations, typed interpretation, independent proof | `observations.py`, `semantic.py`, `source_witness.py`, `adaptive_verification.py`, `evidence.py`, `verification.py`, `ontology.py` |
| Canonical knowledge | Contribution composition, immutable publication, freshness | `reconcile.py`, `compiler.py`, `publication.py`, `freshness.py`, `knowledge_layout.py` |
| Consumption | Authorized graph query, context and explorer | `query.py`, `context.py`, `explorer.py` |

## 4. How acquisition works, in plain language

1. The user supplies the scope and goal. KGE proposes requirements, reports ambiguity and obtains required review. It does not guess corporate identity or authorize newly discovered repositories.
2. The engine inventories authorized pinned sources and identifies likely components and available capabilities.
3. The planner assesses knowledge requirements and selects an acquisition approach. The target strategy uses already-current knowledge first, deterministic or approved declarative mechanisms where applicable, and investigation for remaining gaps.
4. Producers emit source observations with current evidence. A source occurrence and its interpretation are separate: finding `rpc Charge(...)` establishes a declaration, not a deployed endpoint.
5. Correlators compose bounded dependent observations. Cross-repository resolution later combines eligible contributions, using approved provider mappings and evidence rather than names alone.
6. The independent verifier derives supporting witnesses from authorized sources. Matching text, confidence, or two models agreeing is insufficient on its own.
7. Verified contributions enter the existing canonical reconciliation pipeline. Unresolved items stay visible as gaps. Independent approval governs publication.
8. Published graph queries answer consumer questions without secretly falling back to source inspection. Freshness checks determine when source, policy, mapping or mechanism changes invalidate reuse.

### Five distinct records

| Record | Meaning |
|---|---|
| Source observation | What was observed at a particular source occurrence and snapshot. |
| Semantic candidate | Proposed interpretation, still untrusted. |
| Verification result | Independently supported or insufficient assertion, with evidence. |
| Canonical knowledge | Accepted graph entity or relationship, governed by identity and publication. |
| Acquisition capability | Reusable method for obtaining and checking similar knowledge in other sources; separately approved. |

Observation identity is snapshot/occurrence-specific; canonical identity is semantic and ownership-based; acquisition capability identity is versioned and independent of any one application's facts. Different producers must not create duplicate canonical assets simply because their names differ.

## 5. How learning and reuse should work

Imagine the first Protobuf repository contains an unfamiliar declaration. The engine investigates it through trusted tools, proposes observations, independently verifies semantic candidates, and identifies a potentially reusable rule for service and operation declarations. A separate validation process checks the proposed extraction and proof rules against independent positive, negative and held-out examples. An authorized reviewer approves an immutable version.

On a later repository, after a restart, KGE recognizes compatible source characteristics and automatically loads the approved rule. It extracts **new** facts with **new** evidence, verifies them, and publishes through the normal pipeline. If the later repository includes streaming operations or unfamiliar syntax, KGE reuses the supported subset, reports the gap, investigates it and proposes a versioned extension. The previous approved version remains valid only within its stated compatibility and authorization.

The library stores recognition, applicability, extraction, separately governed proof rules, interpreter compatibility, provenance, limitations, validation and approval. It must not copy application-specific facts or restricted business details across applications. Rule approval is not proof of a new assertion. Arbitrary executable generated code is prohibited in the current architecture; trusted parser additions may be justified by measured gaps. A small declarative interpreter is not a universal parser.

**Current state:** manually authored approved capabilities have been persisted and reused on synthetic unrelated repositories with zero model calls (developer-reported restart qualification). Autonomous proposal generation, independent learned-rule validation, automatic selection/fallback and improvement are not yet established. Current interpreter handles a limited interface/schema/unary operation subset; broader formats and semantics need qualification.

## 6. Enterprise batching and knowledge composition

For a 50-repository app code, assess in bounded units (default 16: 16+16+16+2), use the existing durable repository queue, preserve eligible completed contributions and resolve across the entire approved scope. Batch membership must never become part of canonical identity. Sequential execution is adequate initially; eventual parallelism must preserve semantic equivalence and authorization.

AR03-S demonstrated a 50-repository synthetic scenario and cross-batch resolution with different batch sizes/order. The fixture uses three physical checkouts, so it is not a realistic 50-large-repository performance benchmark. Current guided intake limit is 100 repositories; preflight advances one assessment partition per call. Do not claim unlimited ingestion. The target is bounded work units, checkpoint/restart, revalidation on policy/source changes, global reconciliation and explicit incomplete status. Internal checkpoints are not publications.

Observation audit retention (256) is separate from processing capacity after C2-0. Typed review can still require exact authorized replay of non-retained anchors; V1 introduced replay support within tested scope. Declarative work currently has small per-run limits (32 files, 32 KiB, 24 candidates, as reviewed at V2-AB); continuation must preserve accounting and cross-unit dependencies, not just raise constants.

## 7. Security, trust and model integration

Registry approval, pinned source-scope approval and digest-bound graph publication approval are distinct governance gates. Independent semantic verification is a separate proof boundary. Reusable capability approval follows its own lifecycle. A model cannot expand scope, register itself as trusted verifier, manufacture receipts or publish canonical knowledge. Treat source text as untrusted data, including prompt injection. Restrict every source read and model transfer to the approved role and destination. Maintain source pins, evidence locators and digests, and applicable authorization on reuse and recovery.

### Model integration and source authority

INT-01 merged at `bca393e`. It retained the HTTPS gateway contract and added optional native loopback Ollama. The Ollama version endpoint refused a source-free connection. A controlled HTTP fixture received chat after KGE reported `MODEL_TIMEOUT` while waiting for model admission. The local adapter requires an effective end-to-end deadline before source-bearing use. [Architect review](KGE-implementation-pack-v5/KGE-implementation-pack-v5/ARCHITECT-REVIEW.md)

The owner selected subscription-authenticated Codex CLI for INT-02 through the existing KGE role boundary. Separately billed API calls, additional paid subscriptions and automatic credit purchases are outside scope. Ollama is deferred for hardware reasons. Any additional gateway requires a demonstrated need and separate approval. Use the existing KGE executor and participant handoffs. Historical source-free generation and verification turns reported 13,735/32 and 13,736/33 input/output tokens respectively. Billing, internal backend requests and source-bearing capability remain unqualified. [INT-02 requirements and gates](KGE-implementation-pack-v5/KGE-implementation-pack-v5/tasks/INT-02-codex-cli-provider.md#requirement-status-and-qualification-gates) · [Qualification record](KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-02/qualification.json)

The Windows spot check denied access to a sibling canary. The legacy sandbox rejected strict root deny. Experimental MXC settings passed a native canary spot check, but the reported Python and actual exec probes did not establish an operational source boundary. The strict adapter rejects the experimental warning event. Separate scratch directories and an empty tool-event stream remain supporting evidence. Keep preflight and the transport fail-closed with `MODEL_SOURCE_ISOLATION_UNVERIFIED` until the exact deployment and command independently demonstrate filesystem, shell/tool, network and cross-role isolation.

The default 16,000-token scope cap cannot support two ordinary measured Codex turns. Preserve the global defaults and use one versioned, approved fixture profile with bounds on launches, duration, payload, source bytes and role and session totals. Reserve measured-usage capacity before dispatch and retain actual reported usage by attempt. Exact isolation, source and destination grants and separately approved run limits are required. If the CLI cannot be qualified, evaluate a supervised exchange under the same KGE authorization, evidence, reconciliation and publication controls. [Bounded profile proposal](KGE-implementation-pack-v5/KGE-implementation-pack-v5/tasks/INT-02-codex-cli-provider.md#bounded-fixture-qualification-profile--proposed-for-approval)

## 8. Historical implementation milestones

Status here is consolidated from the conversation and the archived implementation evidence; the local Architect must reconcile commit and test counts against current HEAD. “Provisionally accepted” means foundation retained within tested scope, not a production release or broad language qualification.

| Task | Why it exists | Result / limitation |
|---|---|---|
| T/F/G series, V5 base | Governed ingestion, source authority, graph, query, explorer and durable lifecycle | Existing baseline retained; enterprise integration and final release not approved. |
| AR01 | Discover technical structure | Approved candidates and hierarchy; initial Online Boutique discovery improved. |
| AR02-R | Objective-driven acquisition | Reviewed requirements and readiness/post-publication assessment; broad natural-language decomposition limited. |
| AR03-B | Modular mechanisms | Trusted catalog, extracted technology code, registered correlators. |
| AR03-BR | Composable lifecycle | Explicit prerequisites/outcomes, bounded correlation; unresolved/coverage limitations tracked. |
| AR03-S | Enterprise batching | 50-repository fixture, restart and cross-batch resolution; 100-repository intake cap. |
| AR03-C1 | Language-neutral observations | Common envelope, producer provenance, actionable gaps; initial audit/processing coupling fixed next. |
| AR03-C2-0 (`479bbb0`) | Correct observation budget | 260/1,000 observation scenarios, deferred budget accounting. |
| AR03-C2-1 (`e90a777`) | Protocol-neutral semantic foundation | Ontology 1.1, named interfaces, schemas, RPC and messaging; limited semantic types. |
| AR03-C3 (`4e4963c`) | Independent and shared ownership | Ontology 1.2, shared contracts and modules, supported identity equivalence. |
| AR04-V1 (`bb70bca`) | Adaptive vertical slice | Trusted tools, plans, verifier and lifecycle; scripted qualification only, original verifier registration format restricted. |
| AR04-V1R (`3b4e15b`) | Native-source verification | Source witness checks for limited token grammar; scripted Protobuf/DSL tests, not arbitrary languages. |
| AR05-V2-A (`7104782`) | Persistent acquisition library | Versioning, approval, compatibility, scope and revocation. |
| AR05-V2-B (`4e73d88`) | Declarative extraction and proof | Approved manually authored rules execute/reuse; modes separate, limited primitives. |
| BENCH-02 / GATE-01 | Real application baseline | Deterministic structural pass; semantic gate fail; adaptive provider blocked. |
| INT-01 (`91c8063`, merged at `bca393e`) | Governed provider integration | Optional Ollama and retained HTTPS. Local deadline defect reproduced. |
| INT-02 candidate | Subscription-authenticated CLI | Live source-free diagnostics recorded. Source-bearing isolation and budget qualification remain open. |

Historical full suite counts reported after C1/C2/C3/V1/V1R/V2-AB: 148/153/154/170/180/191. These counts belong to historical revisions. The INT-01 checkpoint records 198 tests. See the [independent regression review](KGE-implementation-pack-v5/KGE-implementation-pack-v5/ARCHITECT-REVIEW.md#regression-evidence). Older roadmap proposals for dedicated Protobuf, Kafka and XML implementation are superseded by capability-driven qualification; those technologies remain mandatory qualification targets, not optional scope.

## 9. Current real-world benchmark — the reality check

Repository: `GoogleCloudPlatform/microservices-demo`, source pin `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`. BENCH-02 deterministic and declarative graphs are byte-identical by archived graph hash. Declarative selected no approved capability and used extraction fallback. Combined/adaptive were blocked before model calls. Published ontology is 1.0, despite newer supported engine versions.

| Metric | Original | AR01 | BENCH-02 |
|---|---:|---:|---:|
| Eligible source files | 362 | same pin | 362 |
| Canonical entities | 36 | 38 | 60 |
| Relationships | 36 | 39 | 83 |
| Evidence records | 9 | 13 | 44 |
| Applications / modules | 0 / 0 | 1 / 1 | 12 / 12 |
| RPC operations / service invocations | 0 / 0 | 0 / 0 | 0 / 0 |

| Reference layer | Acquired / expected |
|---|---:|
| Repository/technology | 8/29 |
| Application structure | 36/36 |
| Interfaces/operations | 0/39 |
| Data contracts/schemas | 0/62 |
| Implementation bindings | 0/9 |
| Dependencies/calls | 28/65 |
| Infrastructure/delivery | 7/131 |
| Behavior | 0/5 |
| Total | 79/376 (21.0% reference recall) |

Reference facts are not all possible facts. Reported comparable precision is not universal graph accuracy. Deterministic graph contains 36 containment, 28 library dependency, 15 delivery, 2 build-definition, 1 produces and 1 pipeline prerequisite relationship. No semantic service call graph exists. Graph-only payment traversal finds 13 npm dependencies and structural citations but no operation/schema/binding/consumer/deployment impact. Typed calls returned zero paths without truncation. Natural-language retrieval also returned ambiguity/unsupported responses, but direct searches confirm missing knowledge is the primary demonstrated gate failure. Adaptive verification and correlation cannot be blamed or accepted yet: no model ran. Historical graph revision `rev:18c747306a7b628c511a7fc1db8c48253f5073be0dd42761f1bc688ab7732fbc`.

## 10. Active roadmap

On approved public source, QE reran deterministic KGE at `44c844b` and reproduced the archived Online Boutique graph and all 20 GATE-01 query outcomes. In a separate supervised pass, signed-in Codex established the contract and schema, payment handler, checkout call and declared deployment path from pinned source. The Architect verified the publication, trace and source citations. This is a supervised static comparison. Automated adaptive qualification remains open. [Comparison](KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/online-boutique/SUPERVISED-COMPARISON.md)

### Current task

**INT-01 Owner-directed Sock Shop end-to-end run.** QE completed the one authorized public run on `3197668`. The local Ollama workflow passed transport and usage checks and completed governed publication. The conditional HTTP trace scored 0/1 after disagreement and incomplete evidence. The independently proved deployment selection scored 1/1. Application-to-deployment and image provenance remain open, and Codex remains in place. [Active task specification](KGE-implementation-pack-v5/KGE-implementation-pack-v5/tasks/INT-01-governed-model-provider-integration.md#owner-directed-public-sock-shop-run)

**BENCH-02R Codex live setup remains held.** QE confirmed prompt-free destinations and synthetic reply matching. Real role capability restrictions, workspace identity and trusted turn observation remain open. [Codex setup disposition](KGE-implementation-pack-v5/KGE-implementation-pack-v5/tasks/BENCH-02R-semantic-comparator.md#architect-disposition--prompt-free-setup-verified)

#### Prerequisites and prior dispositions

**GATE-01 declared deployment impact accepted offline at `8a55af9`.** The namespace correction preserved the exact pinned graph and the independently verified Charge and ChargeRequest paths with zero source reads. The scoped static payment-impact path is complete. Broader live qualification remains open. [Architect disposition](KGE-implementation-pack-v5/KGE-implementation-pack-v5/tasks/GATE-01-deployment-impact.md#architect-acceptance--declared-deployment)

**BENCH-02R semantic comparator · ACCEPTED offline at `0ff08bc`.** QE passed 14 tests, independently excluded invalid reference proof from recall and reproduced the historical 79/376 for both archived modes. Only the documented semantic families enter the new comparable scope. [Architect disposition](KGE-implementation-pack-v5/KGE-implementation-pack-v5/tasks/BENCH-02R-semantic-comparator.md#architect-disposition--denominator-correction) · [Independent QE](KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/bench-02r/QE.md)

**INT-02 · Codex CLI selected, source-bearing qualification held.** Verify the exact launch and negative controls first. Require independent acquisition and verification contexts, a reviewed fixture profile and explicit owner grants for each approved pin, role and destination. The approved sequence is source-free diagnostics, one small live unfamiliar synthetic fixture, blind Online Boutique BENCH-02R, then graph-only GATE-01. Live runs wait for the applicable approved deployment, source scope and budget. [INT-02 requirement review](KGE-implementation-pack-v5/KGE-implementation-pack-v5/tasks/INT-02-codex-cli-provider.md#requirement-status-and-qualification-gates) · [Qualification record](KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-02/qualification.json)

**Package reorganization accepted at `7836d9d`.** Independent QE confirmed 49 old and new module pairs, prior persisted state compatibility, and byte-identical governed Online Boutique graphs and query results. The scoped Windows qualification passed, including the unchanged junction fixture verified separately. [Architect disposition](KGE-implementation-pack-v5/KGE-implementation-pack-v5/tasks/KGE-package-boundaries.md#architect-acceptance--graph-and-sources)

The Developer completed the approved duplicate-export cleanup. The [Developer cleanup checklist and outcome](KGE-DOCUMENTATION-HANDOFF.md#developer-cleanup-checklist) record the verification.

The Architect accepted diagnostics-only code at `44c844b5eccf74289cd2f4e2e95ee0684da199af`. QE independently passed 21 focused tests, 17 transcript outcomes and six host controls after the strict JSON fix. The 205-test full regression applies to its parent `ec614ac`. The next qualification gate is proof of isolation for the exact source-bearing invocation plus owner approval of egress and resource limits. [Developer handoff](KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-02/DEVELOPER.md) · [QE evidence](KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-02/QE.md)

| Priority / milestone | Work and acceptance gate | Status |
|---|---|---|
| P0 INT-02 | Select an owner-approved execution boundary and launcher. QE verifies exact invocation isolation, filesystem, tool, cross-role and network negatives, and fail-closed admission. Then separately approve a bounded source-free diagnostic. | Diagnostics-only transport accepted. Exact invocation and deployment open. |
| P0 fixture qualification | Qualify live acquisition and independent verification through normal publication using a bounded profile and separate role grants. | Scoped supervised semantic gate accepted at `9219daf`. Automated isolation and provider usage qualification remain held. |
| BENCH-02R scoring prerequisite | Validate the versioned comparator and prove reference eligibility independently of graph predictions. Preserve archived scores and report unsupported semantic classes explicitly. | Comparator v2 accepted offline at `65d6f4c`. |
| P0 BENCH-02R | Run blind adaptive acquisition on approved Online Boutique scope, publish through normal gates, and score with the independently accepted comparator. | Supervised one-file pilot accepted at 6/6. Three-route scripted profile accepted offline at `d40de4c`. Broader live benchmark open. |
| P0 adaptive GATE-01 | Published-knowledge-only payment contract impact across operation, schema, implementation, consumers and deployment. | Live one-file pilot accepted for contract and schemas. The complete scoped payment path passed offline with scripted roles. Broader live qualification remains open. |
| P0 roadmap review | Attribute missing facts to recognition, tools, budgets, candidate semantics, proof, identity, correlation, publication or query. Revise next task using evidence, not speculative features. | After benchmark |
| AR05-V2-CDE | Proposed method discovery, independent rule validation and governed strategy selection and continuation. Use live evidence to decide scope. | Held. Do not start without separate owner authorization. |
| P0 V2 improvement / reuse qualification | First encounter without installed rules → proposal → independent approval → restart → unrelated repository automatic reuse → new construct gap and versioned improvement → revoked/incompatible rejection. Real-model and held-out tests. | Pending |
| P0 AR06 capability qualification | Protobuf/gRPC, Kafka, XML/WSDL/XSD/SOAP, unfamiliar language/framework and mixed-language/multi-repo benchmark. Add generic primitives or specialized accelerators only when evidence justifies them. | Pending |
| P0/P1 objective and context usability | Reviewed natural-language acquisition decomposition; separate graph retrieval intent resolution and evidence-backed context/impact. Prioritize blockers exposed by live benchmark. | Open |
| P1 AR07 enterprise qualification | Approved app-code discovery, actual provider mappings and Helios/contracts, resource scale, repository diversity, cross-platform/native CI, downstream AI-DLC context. | Pending permissions and evidence |
| Release AR08 | Full security, governance, reproducibility, historical compatibility, benchmark and practical query acceptance. | Not approved |

Do not interpret milestone identifiers as rigid module boundaries. Consolidate implementation slices where useful and checkpoint separate risk changes. Preserve old task IDs in historical reports. The project owner must approve major direction changes and release.

## 11. Acceptance strategy

Every change requires relevant regression and negative tests; major semantic/adaptive changes require actual public-source qualification. Use exact engine commit and source pin, isolated workspaces, actual commands, platform, counts, failures and skips. QA fixes the scoring scope and establishes facts independently before examining run results. BENCH-02 built its reference from pinned source after acquisition. Keep the reference and payment question outside acquisition and verification. The consumer uses only published authorized knowledge. Scripted model fixtures prove orchestration, not live intelligence. Never add benchmark-specific production logic or fabricate results.

**GATE-01 question:** If `PaymentService.Charge` or `ChargeRequest` changes, which implementations, consumers, application modules and deployment components could be affected, and what source evidence supports each conclusion?

A pass requires correct evidence-backed operation/schema links, implementation/consumer dependencies, relevant ownership and supported deployment relationships; distinguish direct and potential transitive impact, static and runtime knowledge. If a category remains unknown, report it explicitly and retain a partial/failed gate rather than claim success. Independently verify expected relationships and absence of false positives. A larger graph is not sufficient.

Track precision/recall against independent reference facts, evidence correctness, unknowns, semantic graph types, cross-repo resolution, order/batch-size equivalence, token and source-read cost, and graph-only answer quality. Preserve historic graph readability and legacy HTTP identities. Target native Windows x64, Linux x64, macOS ARM64 and macOS Intel; prior successful platform runs do not establish latest commit compatibility. Keep GitHub smoke disabled until explicitly authorized.

For AR06 and AR07, build a benchmark progression from a single repository with an unfamiliar language or framework, through a mixed-language monorepo, to independently versioned repositories with provider and consumer ownership split across them. Pin every repository and freeze expected facts and unresolved cases independently before each run. Use held-out scenarios to distinguish adaptation and reuse from success on previously supported constructs.

## 12. Open architectural debt and risks

| Debt / risk | Disposition |
|---|---|
| 100-repository total guided intake, manual preflight steps | Later bounded scale and adaptive orchestration; no silent truncation. |
| Audit anchors, conflicting alternatives and source replay | V1 replay exists within scope; qualify actionable recovery and cross-snapshot continuity. |
| Callback CPU/memory/time isolation | Trusted mechanisms today; independently qualify resource bounds. |
| Fixed native proof grammar and limited declarative primitives | Keep baseline; use governed declarative capability extensions; add generic structured readers only with evidence. |
| Limited streaming, messaging and data schema detail | Extend governed ontology as real scenarios require; never fabricate HTTP paths or infer deployed gRPC from proto alone. |
| Source/role isolation and provider usage | INT-02 requires exact invocation isolation and budget qualification. Optional INT-01 Ollama requires deadline remediation. |
| Live adaptive publication coverage | Supervised proof covers the two-file INT-02 fixture and the one-file Online Boutique Protobuf pilot. Full BENCH-02R, broader language and framework coverage, and unattended integration remain open. |
| Separate explicit acquisition modes / no automatic learned reuse | AR05-V2-CDE held pending benchmark. |
| Small declarative work units | Continuation and global accounting in CDE or evidence-driven predecessor. |
| Acquisition objective and retrieval ambiguity | Separate responsibilities; both need practical qualification. |
| No deployment impact or application behavior graph in benchmark | Qualification and evidence-driven semantics. |
| Enterprise identity, permissions, actual Helios and OKF compatibility | Open; do not assume corporate authorization or integration. |

## 13. Evidence and document authority

The supplied archive preserves the earlier planning snapshot. This reconciliation distinguishes merged INT-01 from the subsequent INT-02 candidate. The Architect rebuilt all 376 reference assertions, reproduced BENCH-02 scores from archived mode outputs and replayed all 20 authorized GATE-01 outcomes. Independent QA also reran the deterministic acquisition on merged INT-01 and reproduced the graph and gate results. [Architect review](KGE-implementation-pack-v5/KGE-implementation-pack-v5/ARCHITECT-REVIEW.md) · [Independent QA](KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/qa-baseline/REPORT.md) · [Document inventory](KGE-DOCUMENTATION-HANDOFF.md) · [Historical progress](KGE-implementation-pack-v5/KGE-implementation-pack-v5/PROGRESS.md)

Final native portability, enterprise authorization and release acceptance remain open. GitHub reports the smoke workflow as `disabled_manually`. Keep it disabled until explicit owner authorization.
