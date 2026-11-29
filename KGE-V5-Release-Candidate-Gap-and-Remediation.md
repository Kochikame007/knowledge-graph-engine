# Knowledge Graph Engine V5 — Release Candidate Gap & Remediation Specification

> **Superseded planning · 28 November 2026.** Historical reference only. Use the [active roadmap and current task](KGE-ARCHITECTURE-AND-ROADMAP.md#current-task) for work sequencing.


**Baseline:** `knowledge-graph-engine.zip`, Git HEAD `984f5f1`  
**Decision:** Remain on V5; remediation required before release acceptance.  
**Audience:** Product owner, implementing agent, developer, independent reviewer.  
**Precedence:** Frozen V5 implementation pack is authoritative. This document translates its unmet acceptance criteria into work on the new implementation; it supersedes the earlier prototype gap analysis for this checkout. No V6 scope is introduced.

## 1. Review evidence and boundaries

Reopened the actual implementation archive and V5 requirements/acceptance matrix. Fresh extraction in Linux; `python -m unittest discover -s tests/v5 -q` ran **90 tests, all passed**, in 1.976 seconds. Source inspection confirmed the relevant interfaces below. Prior acceptance review reported additional negative tests and native Linux graph evidence; these are prior review findings, not new executions in this pass. No live model, enterprise GitHub, Helios, browser or native Windows/macOS execution was performed in this pass. Existing passing unit tests are regression evidence, not proof of full acceptance. No source code has been changed.

The engine has substantial usable foundations: registry/onboarding, approved snapshot reader, extractor registry, role adapters, canonical reconciliation, deterministic compiler, versioned publication, queue, freshness, bounded query/context and offline explorer. Retain them. Do not restart the engine, introduce SQLite/vector/graph databases, embeddings, mandatory hosted infrastructure, or change the authoritative knowledge folder layout. Keep the production engine business-domain neutral. Mutual Fund/Switch/RBIS and any other named business examples are fixtures only, never production assumptions. Support multiple journeys and Discoveries sharing canonical app codes; journey participation does not imply ownership or application relevance. Windows x64, Linux x64, macOS Intel and Apple Silicon are initial native release targets; other CPU/OS combinations remain unverified. Language-agnostic means a neutral core plus extensible, tested adapters, not universal extraction claims.

## 2. Work sequence and release ownership

| ID | Deliverable | Priority | Dependency | V5 requirements |
|---|---|---|---|---|
| F02 | Verification integrity | P0 | Existing baseline | R03,R06,R09 |
| F03 | Honest extraction coverage | P0 | Existing baseline | R04,R06,R18–20 |
| F04 | Integrated semantic agent execution | P0 | F02,F03 | R05,R06,R23 |
| F01 | Usable host/CLI workflow | P0 | F04 for combined mode; scaffold earlier | R01,R09,R12,R17,R21–24 |
| F05 | Engineering knowledge extraction and links | P0 | F02–04 | R04,R05,R08 |
| F06 | Nested controller/router exploration | P0 for basic R15 acceptance | F03,F05 | R08,R10,R15,R19 |
| F07 | Independent accuracy and domain benchmarks | P0 | F01–06 | R14,R18–20,R25 |
| F08 | Final native release matrix | P0 | F07 | R13,R20,R25 |
| F09 | Authorized GitHub/enterprise smoke | Enterprise gate | F01–06 | R22–25 |
| F10 | Acceptance and release evidence | P0 | F07–09 | R01–25 |

IDs preserve prior review numbering; sequence is risk-first. Basic explorer is a V5 release requirement despite its earlier gap priority being P1. F09 requires authorized access; if unavailable, record an explicit blocker rather than claiming an enterprise-ready release. Finish each task with tests and owner review. Tasks may share implementation but must not duplicate authorities or code.

## 3. F02 — Bind verification to evidence and trusted execution

**Story:** As the harness, I need published assertions whose verification cannot be forged merely by supplying an outcome field.

**Current code:** `kge_v5/agents.py::run_roles` checks distinct role identities and returns candidate IDs plus verdicts; verifier receives candidate and cited source, returns only outcome. `kge_v5/reconcile.py::prepare_contribution` trusts supported candidate IDs in a supplied reviewed dictionary after repository/snapshot checks. It validates evidence membership and snapshot association, not that the verdict came from the trusted verification execution. Prior review demonstrated an invented `GET /invented` accepted at this boundary; this is not evidence of unauthorized publication. Inspect `evidence.py`, `publication.py`, `ontology.py` and `tests/v5/test_agents.py`, `test_reconcile.py`, `test_evidence.py`, `test_publication.py` before modifying.

**Implement:**
- Define versioned canonical candidate payload/digest, evidence-set digest (sorted exact evidence records, pinned snapshot and locator/content digests), verification execution ID, generator/verifier identities, adapter versions, policy/scope, verdict and reason. Bind record to repository, snapshot and candidate digest. Use existing canonical serialization; do not include machine paths in semantic identities.
- Trusted host or engine records completed verification in a protected execution ledger. Validate receipt against that ledger at contribution preparation and again before publishing/reconciling persisted candidates. A digest alone is not authentication: untrusted caller must not be able to mint accepted receipts. Document trust boundary; local filesystem administrator isolation is not claimed. Use trusted host storage/permissions or authenticated receipts if crossing process boundary; do not invent a secret management platform.
- Independently inspect authorized source first, derive observations, then compare candidate against them. Require precise locator and explanatory support for semantic claims; do not accept existence of a file as proof of behavior. Use deterministic checks where possible. Record disputed/insufficient outcomes without promotion. Do not treat model agreement as proof. A test declaration is not test execution; separate source-derived observed code behavior from approved business intent and runtime observation.
- Preserve evidence and verification audit through reconciliation, refresh, approval and rollback. If source or candidate changes, invalidate prior verdict or revalidate. Human approval remains separate and digest-bound. Approval cannot override malformed or fabricated verification data. Existing deterministic extractor assertions require their own trusted provenance path; do not force an LLM on deterministic operations.

**Suggested receipt contract (adapt existing fields, not a second competing schema):**
```json
{"schemaVersion":1,"executionId":"verification-run-id","candidateDigest":"sha256:...","evidenceSetDigest":"sha256:...","repositoryId":"repo:example","snapshotId":"snapshot:example","verifierIdentity":"trusted-verifier","verifierVersion":"1","outcome":"supported","reason":"source observation supports declared route"}
```
Trusted receipt creation must not be exposed as a generic caller-supplied JSON import. A verifier reason should be bounded and secret-filtered.

**Acceptance tests:** forged reviewed dictionary; altered candidate with same ID; swapped evidence; different snapshot/repository; repeated/self-verifier; unsupported route with unrelated file; valid receipt replay against changed payload; unsupported test execution; valid independent verification; valid deterministic-only contribution; rejected proposal leaves active revision unchanged. Use an actual negative test on the contribution boundary, not only publication. Tests must demonstrate rejection or explicit non-authoritative quarantine; no invented node enters published graph. Record actual results for AT15–17 and regression AT12–13.

## 4. F03 — Report extraction coverage honestly

**Story:** As an agent, I must distinguish no findings from no capability or incomplete inspection.

**Current code:** `extraction.py::_typescript` recognizes literal paths on a narrow `express.Router()` declaration; `_python_source` recognizes FastAPI instances with literal route decorators, not APIRouter; `_maven` collects parent/properties/dependencies/plugins but not basic project identity/packaging. `extract_snapshot` sets `INSPECTED` on successful adapter return including empty facts; `prepare_contribution` sets `complete` based on file coverage and diagnostics, which cannot establish semantic completeness. `PartialInspection` already exists; reuse it. Prior review observed missing route facts for Express constants and FastAPI routers, and empty facts for minimal POM.

**Implement:** Separate inventory status, parser inspection status, capability coverage, and assertion verification. For each repository/module/category report known eligible units, inspected units, recognized constructs, unresolved constructs, omitted units and reason. Only supply a denominator when independently established. `INSPECTED` is not `COMPLETE`; unknown construct or dynamic expression cannot be silently represented as absent. Preserve partial facts and diagnostic reasons. Explicitly report max-file budget and omissions; distinguish selective refresh from complete inventory. Expose diagnostics and coverage in projections/context/explorer and propagate to sufficiency decisions. Keep coverage independent of approved/fresh state. Define a finite supported subset for each extractor, version it and document unsupported variations.

**Minimum ordinary constructs:** support statically resolvable local route constants in Express or mark them partial with clear reason; support FastAPI APIRouter and statically established prefixes/includes or mark unresolved mounting; preserve distinct routers/controllers and avoid guessing runtime paths. Support basic Maven coordinates, packaging and modules even if there are no dependencies. A file with no relevant constructs may be inspected with zero findings but does not prove repository-wide absence. Unsupported language can still have supported build/CI records.

**Tests:** literal vs constant vs dynamic Express route; FastAPI direct vs APIRouter plus include prefix; malformed/unsupported decorators; minimal POM; mixed modules; empty file; unsupported language; truncation; selective paths; multiple adapters disagree; unsupported file with no adapter. Assert coverage values and context warnings as well as extracted facts. False claims of completeness must fail. AT05–11,15,23,25.

## 5. F04 — Integrate agent generation and verification into ingestion

**Current code:** `runtime.py::IngestionRuntime.run_next(..., review_source=None)` extracts deterministic facts and optionally calls a host-supplied review callback. `agents.py::RoleAdapter`, `RoleBudget`, `run_roles` supply existing building blocks. User should not write callbacks for every run.

**Implement:** Add a trusted, configured provider-neutral runtime adapter factory and orchestration service. Support explicit `deterministic` and `combined` modes; optional semantic-focused mode may still use inventory and safety checks. Refresh is an operation using the same modes, not a conflicting authority. Default interactive choice should explain capabilities, data egress and cost; never silently downgrade a requested combined run to deterministic. Missing adapter or egress approval returns typed blocker. Persist mode, source snapshot, adapter versions, limits, coverage, execution IDs and failure reason in job/checkpoint. Plan source locators from discovery/gaps, enforce document/byte/time/work budgets, verify candidates independently via F02, then stage through existing reconciliation and proposal APIs. Treat repository text as untrusted data; it cannot authorize tools, network, publication or policy changes. No secret values in prompts/logs. Provider credentials from approved host facilities, never graph files. Do not require network/model calls for compile, query, validation, or deterministic-only ingestion.

**Tests:** deterministic run with no model; combined run using two distinct fake adapters through real runtime; missing verifier; denied model egress; adapter failure and resume; malformed/oversized outputs; planted source instructions; unsupported candidate quarantined; persisted checkpoint across restart; exact proposal approval required. Add authorized live-model smoke using unfamiliar fixture if available, retain redacted evidence and distinguish mock success from live semantic performance. AT05,12,15–17,23.

## 6. F01 — Consolidated user-facing product interface

**Current code:** README exposes library entry points and fixture scripts; `registry.py`, `onboarding.py`, `inventory.py`, `runtime.py`, `queue.py`, `publication.py`, `query.py`, `context.py`, `explorer.py`, `freshness.py`, `knowledge_layout.py`, `git_audit.py` already contain core operations. Do not duplicate these in command handlers.

**Story:** A new developer on Windows can onboard, ingest, review, publish, explore and refresh without custom Python scripts or integration callbacks. Same interface works on Linux/macOS and headless CI.

**Implement:** Provide a single installable `kge` entry point or `python -m kge_v5` equivalent, with help and documented installation, explicit workspace, host identity and permissions, human-readable output and machine-readable JSON, stable typed errors/exit codes. Resolve Python minimum consistently: README currently says 3.10+ but TOML adapter needs 3.11+; recommend declaring 3.11+ for supported MVP unless a tested fallback is provided. Document Git prerequisite and optional model configuration. No implicit source scanning or approval on behalf of user. Trusted identity cannot be established by an arbitrary `--actor` string alone. For local POC document who controls host and workspace; use configured role/actor binding and preserve self-approval restrictions.

**Proposed commands (names negotiable, behavior mandatory):**
```text
kge setup [--manifest PATH] [--non-interactive]
kge registry review / approve
kge discover repositories --app-code CODE
kge scope propose / review / approve
kge ingest plan / next / status / resume
kge knowledge review / approve / reject / publish
kge search / expand / traverse / impact / context
kge refresh plan / run
kge history / rollback propose
kge explore --output PATH
```
- Setup asks for missing journey, Discovery, participating app codes, GitHub host/org/prefix and bindings only when needed. Allow headless input; missing fields return typed requirements and no partial authoritative writes. Scope approval binds exact repository/revision, separate from registry and publication approval.
- Enumerate only authorized GitHub metadata, show candidate classifications/exclusions and incomplete inventory. No source read until approval; acquire via explicitly authorized local checkout or approved remote acquisition workflow. Never guess repo location or silently fall back. Reuse already indexed canonical app codes and matching contributions when onboarding another journey.
- Sequential queue reports state, current job, pending proposals and reasons. Resume after restart; do not skip approval. Review displays additions/removals/changed assertions, evidence, uncertainty and affected scopes, base and digest. Reject leaves active revision untouched. Stale base requires revalidation and fresh approval.
- Query and explorer consume published revision using trusted authorization. CLI must not export hidden graph data; user-facing errors should not expose restricted names/counts. Steward/refresh routes through proposals, no direct edit of authoritative data.

**Acceptance:** From a clean workspace using only documented commands, onboard two journeys sharing an app code, discover mock GitHub inventory, approve exact consumer source, ingest in combined or declared deterministic mode, review and publish, add provider, reconcile, inspect graph, request update, modify source, refresh and approve, rollback. Restart midway. Test noninteractive missing input, denied scope, invalid paths, canceled approval, rejected proposal, stale approval and headless JSON. Repeat with unrelated domain fixture; no hardcoded application names. AT01–04,12–14,16–20,23.

## 7. F05 — Engineering knowledge and semantic connections

**Current code:** `extraction.py` has eight built-in adapters (Maven, Node metadata, Spring properties, GitHub Actions, Java Spring, TypeScript Express, Python source and Python project). `reconcile.py::prepare_contribution` promotes a subset of API, call, behavior and test facts and returns all facts as `engineeringCandidates`. Configuration and build facts alone do not guarantee useful graph traversal. Review `ontology.py`, `compiler.py`, `query.py`, `context.py` and existing contracts before extending the normalized model.

**Required work:**

| Source | Minimum expected output | Important limits |
|---|---|---|
| `pom.xml` | Project coordinates, modules, parent, packaging, Java/compiler properties, plugins, direct dependencies and management/profile declarations | Do not claim effective version or inherited result without evidence; no automatic Maven execution |
| `package.json` | Package identity, scripts, engines, direct dependency scopes/ranges | Range is not resolved version; scripts are data, not executable instructions |
| `project.json` | Project targets, executors, declared dependencies and applicable configurations | Do not invent resolved target behavior |
| `application.properties`, `.yml`, `.yaml` | Keys, profiles, non-sensitive safe values/references, overrides, source and known bindings | Do not infer effective production config or record secret values |
| `.github/workflows/*.yml` | Workflow identity, triggers, jobs, `needs`, declared runner, reusable workflow refs, relevant build/test commands and artifact declarations | No observed execution or successful gate inferred from declaration; unsupported YAML constructs explicit |
| Helios | Capability detection, unsupported diagnostic; adapter contract for authorized sample | Do not invent provider format or require enterprise access for offline POC |
| Other build/deploy formats | Inventory and capability status; supported facts only | Gradle, lockfiles, Docker, Kubernetes etc. may be adapter extensions; do not widen R04 minimum merely to claim comprehensive extraction |

- Establish canonical package/build/config/pipeline records and meaningful links using the existing ontology wherever possible. Define precise ownership; a dependency can have many consumers, each with its own declared scope and version. A config key is scoped by owning application/config source and profile semantics. Preserve different environment values without duplication or flattening overrides. Add versioned relation definitions only where existing semantics are insufficient.
- Build definition should be navigable from application; declared library dependencies should be retrievable by scope; configuration consumers should link to actual code symbols where supported by evidence; pipeline job relationships should reflect actual declared dependencies; artifact/deployment links only where established. Keep ordinary scalar fields and inventories as compact records, not gratuitous nodes. Provide virtual group views and query access for compact engineering records.
- Distinguish declared, resolved, source-observed, runtime-observed, and approved normative claims. Do not execute build files, CI scripts, repository code, installers or external network resolution by default. Any optional effective dependency observation must be separately authorized, pinned and recorded. Unknown versions stay unknown. Filter secrets and sensitive material before facts are persisted or sent to models; secret reference existence may be recorded safely if authorized.
- Expose `engineering` retrieval by application/module, category and budget; include evidence and coverage. The same data must be available to the harness and explorer, not a separate graph constructed by UI.

**Acceptance examples:** minimal Maven POM yields packaging and project identity; parent-managed missing version remains unknown; profile overrides remain distinct; package scripts and Nx targets appear in build view; configuration declaration without a binding is not shown as controlling a handler; actual binding yields a traversable relationship; YAML/profile test preserves override and redacts secret; workflow A needs B is preserved with correct direction; no invented run success; two applications referencing a library share identity with distinct usage metadata. Tests include malformed structured input, unsupported expressions, malicious script content and secret canaries. AT09–11,15,23 and relevant AT05–08.

## 8. F06 — Meaningful hierarchical navigation and basic explorer

**Current code:** `prepare_contribution` creates API operation owned by application, EXPOSES relationship and optional handler symbol; it does not consistently emit controller/router groups. `extraction.py` detects certain controller/router declarations but emitted API facts lack a canonical group. `explorer.py::explorer_payload`, `export_explorer` and `explorer.html` are existing generic projection facilities. Reuse; do not replace with a hardcoded visualization.

**Implement:**
- Preserve logical navigation: Enterprise → Journey → Discovery → App Code → Repository/Application → optional EntryPointGroup → API/EntryPoint → semantic connections. A Discovery references participating app codes, not owns them. Repository and application grouping may differ from physical source ownership; avoid fictional intermediate nodes. Spring controller, Express router, FastAPI router and other entry groups only when source establishes them. Group identity scoped by repository/module and stable qualified symbol, not display name or line number. API remains one provider-scoped canonical operation. Consumer references are cross-links, never duplicate owned APIs.
- Separate ownership expansion, participation expansion, dependency traversal, implementation and evidence retrieval. Retain ability to start from any known concept, not force journey-first. Collapsed summary links derived from precise underlying edges, carry proof IDs and are not separately maintained authoritative assertions. Expanding a group replaces applicable summary with underlying edge, without hiding independent facts. UI shows explicit direction, unresolved/partial/stale/denied states as authorized; no hidden counts or inferred restricted relationships. Distinct call sites retain distinct context even when target same.
- Use engine projections and bounded query APIs. Offline export must contain only explicitly authorized scope and bounded payload; no entire hidden graph embedded in HTML. Provide breadcrumbs, expand/collapse, select/search, evidence and coverage inspector, forward/reverse crosslinks and recorded traversal inspection where available. Display simulated replay as simulated; live animation deferred. No requirement for React, external CDN, or graph database. Keep existing folder layout.

**Tests:** controller with two operations; two controllers same display name in different modules; router mounted with known/unknown prefix; group-less shared library; two journeys share app code; consumer-first unresolved reference then provider added; canonical target appears once in current projection; summary proof correct and replaced on expansion; cycle-safe bounded traversal; restricted branch not leaked in HTML/JSON/counts. Run actual browser smoke (`tests/v5/explorer_browser_smoke.cjs`) and inspect interactions. AT02–03,13–14,21–23,25.

## 9. F07 — Independent quality, domain and codebase benchmarks

**Current assets:** `benchmark.py::score_cases`, `tests/v5/public_benchmark.py`, `model_smoke.py`, `test_end_to_end.py`, existing V5 fixture pack and portability fixtures. Existing 90 unit tests remain required. Do not use generation output as ground truth or score an agent against its own assertions.

**Implement benchmark protocol:**
1. Pin repository revision, approved source scope, engine version, extractor/model configuration, mode and budget. Store ground truth separately from generator input. Reviewer authors expected positive facts and negative assertions from direct source inspection before seeing extracted output.
2. Use at least one unfamiliar non-banking consumer/provider scenario (e.g. inventory and fulfillment), Java/TypeScript/Python fixtures, mixed-language repo, library, infra-only and unsupported technology. Include same endpoint path on different providers, ambiguity, conditional invocations, fallback, config, build and test assertions, and multiple journeys sharing an app code. No fixture-specific production logic. Add a trusted test adapter without modifying compiler, reconciliation, governance, traversal or context algorithms.
3. Run consumer-first then provider-later and reverse order; verify canonical equivalence of authoritative semantic content, evidence preserved, no invented internals. Do not demand audit timestamp equality. Add source edits/rename/delete and conflict fixtures, verify freshness and unrelated contribution preservation.
4. Run public repository benchmark using approved pinned public sources. Choose a manageable codebase independently of fixture design; record repository URL/revision and sampled scope. Report unsupported constructs and unknown denominators. Live-model runs require authorized provider and actual evidence; mock execution is not equivalent.
5. Run matched harness experiment: source-only versus KGE-assisted agent with same task, source access, model, tool permissions and budget; independently grade implementation/tests, missed constraints, false dependencies, source reads, context bytes/tokens (if available), elapsed time and cost where measured. Do not promise KGE improvement; report observed outcome. Repeat if resources permit, report sample size and variability.

**Metrics:** precision = supported correct predictions / evaluated predictions; recall = found expected positives / independently enumerated expected positives. Report counts and class-specific values for identity, API, invocation, behavior, configuration, build and delivery. Unknown denominator means recall unknown. Count unsupported assertions, duplicate canonical entities, incorrect ownership, evidence relevance errors, unresolved references and missed critical facts separately. Initial V5 gate: all hand-authored critical fixture facts and negative assertions pass; do not invent a production accuracy threshold. Provide raw case results, failures, reproducible commands, commit, environment, duration and output size. No release if critical negative assertions fail. AT05–15,18–23,25; R14/R25.

## 10. F08 — Final native portability gate

Use existing `.github/workflows/kge-v5-smoke.yml` and `tests/v5/native_gate.py`; inspect their inputs and artifact comparison before modifying. Earlier reports of native runs are not acceptance evidence for a changed commit. Run the final candidate commit on Windows x64, Ubuntu/Linux x64, macOS ARM64 and macOS Intel. Verify actual architecture reported by runner. Same pinned fixtures, extractor versions, Python version and deterministic inputs; do not require nondeterministic live-model outputs to match byte-for-byte. Compare canonical graph and context digests under equivalent authorized requests, excluding only documented nonsemantic execution metadata. Preserve source locator safety and stable IDs across path separators, line endings, Unicode, spaces, case collisions, symlinks/junctions, locking and atomic publication. Tests should check supported behaviors rather than merely importing Python modules. Archive workflow run ID, commit, job logs and digest artifacts for each runner; compare in a separate verification job. Any code change affecting acceptance requires rerun against new final commit. Do not claim Windows/Linux ARM or other Unix support unless tested. AT24; R13/R20/R25.

## 11. F09 — Authorized enterprise smoke

`inventory.py::GitHubInventory`, `discover_registered_repositories`, `discover_repositories`, `onboarding.py::SourceOnboarding` and `runtime.py` already support important pieces. Validate through the completed host, not custom one-off graph writes. Obtain authorized host/org, auth method and approved repo list; confirm delimiter/prefix rule and actual Journey/Discovery associations with user or approved catalog. Use read-only, least-privilege access. Do not upload proprietary code or knowledge to personal CI/model providers without explicit organizational approval. Keep auth credentials out of graph, fixtures, logs and CLI history. Metadata enumeration may be incomplete; report pagination/rate/auth limitations. No auto-delete on missing inventory, no automatic clone or scan beyond scope. Test leading-zero and overlapping prefixes, renamed/archived/fork repositories, denied repositories, one consumer and later provider, shared app-code reuse, new source revision and approval. Confirm actual pipeline samples before Helios adapter work; unsupported is acceptable absent sample per R04 but must be visible. Document results or access blockers; do not fabricate successful enterprise integration. AT04/12–14/19 and R22–25.

## 12. F10 — Product acceptance and release package

Update the existing V5 `ACCEPTANCE-MATRIX.md`, `TRACEABILITY.md`, `PROGRESS.md` and `RELEASE-CHECKLIST.md`, not a parallel truth. Each of 25 AT rows requires executable test or documented manual scenario, actual output, exact commit, evidence path/run ID, reviewer and status (`PASS`, `FAIL`, `BLOCKED`, `NOT RUN`). Passing unit tests do not automatically pass acceptance scenarios. Preserve all prior regression tests and newly added gap tests. Review CLI onboarding guide, supported technology table, capability limitations, data egress/trust boundary, recovery and rollback instructions. Publish release candidate only after acceptance gates; explicitly separate offline MVP readiness from enterprise operational readiness. No new version architecture until actual product evaluation.

### Acceptance traceability (work assignment; not claimed passes)

| Acceptance | Scenario | Remediation owner |
|---|---|---|
| AT01 | Empty onboarding interactive/headless | F01 |
| AT02–03 | Shared journeys / Discoveries | F01,F06 |
| AT04 | Prefix discovery and authorized smoke | F01,F09 |
| AT05–08 | Java, TS, Python, polyglot | F03,F04,F07 |
| AT09–11 | Build, config, CI | F05 |
| AT12–14 | Consumer/provider, reuse | F02,F04,F01,F07 |
| AT15 | Invalid candidates and adversarial source | F02,F03,F04,F07 |
| AT16–17 | Proposals, rejection, resume | F01,F02,F04 |
| AT18–20 | Freshness, refresh, rollback | F01,F07 |
| AT21–22 | Nested expansion and typed traversal | F06 |
| AT23 | Bounded authorized context | F03,F04,F05,F06 |
| AT24 | Four native targets | F08 |
| AT25 | Unsupported technology, extensibility | F03,F07 |

## 13. Review checkpoints and definition of done

- Gate A: F02–04. Reject fabricated verification, expose incomplete coverage, run actual integrated agent modes in test harness. Do not proceed with semantic publication if trust tests fail.
- Gate B: F01,F05,F06. Demonstrate complete user workflow through CLI, useful engineering links and nested explorer; no manual graph creation.
- Gate C: F07–08. Independently benchmark unfamiliar domains and run native matrix on final candidate.
- Gate D: F09–10. Authorized enterprise smoke or recorded blocker; owner signs release evidence. No claims beyond verified scope.

For every task handoff record: task ID; baseline/final commit; requirement and acceptance IDs; files modified; implementation decisions; actual commands and test outputs; negative tests; security and compatibility impact; evidence locations; unresolved limitations; reviewer decision. A task is not complete because code exists. Acceptance evidence and review are mandatory.

## 14. Development agent kickoff

Read this remediation specification together with the frozen V5 implementation pack. Inspect the current checkout and confirm baseline; if it differs, reconcile each reported gap against actual code before changing it. Preserve working functionality and regression tests. Start F02 only, because unsupported semantic knowledge is a trust risk. First reproduce the contribution-boundary issue, then implement trusted verification binding and regression tests. Report actual results and request product-owner review before proceeding. Use F03 next, then F04, F01, F05, F06, F07, F08, F09 and F10. You may scaffold the CLI early but do not bypass unfinished verification. Do not treat sample business domains as product requirements. Keep OS, language, framework, codebase and domain independence; retain file-based storage and existing layout. Do not expand scope or claim unsupported extraction. All publication remains human-approved under existing V5 policy. Record new improvement ideas separately for future review.

## 15. Open dependencies and decisions

- Actual enterprise hierarchy semantics, approved host/org, prefix delimiter and authentication: owner confirmation, not guessed by engine.
- Live model provider and data-egress approval: owner/host configuration; no provider mandated.
- Helios sample/specification: unavailable; report unsupported until authorized evidence is supplied.
- Runtime minimum Python: proposed 3.11+ to align TOML support, subject to owner approval or tested 3.10 fallback.
- CLI command names and verification receipt schema: proposed implementation choices, not changes to V5 business requirements.
- Local trust boundary: trusted host and filesystem permissions for MVP; do not imply adversarial multi-tenant isolation.
- Review scope: this document is an actionable remediation plan, not an implemented fix or final acceptance certificate.
