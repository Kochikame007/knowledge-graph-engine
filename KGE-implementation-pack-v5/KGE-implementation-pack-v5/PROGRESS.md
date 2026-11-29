# Progress tracker

Use this file for historical implementation and acceptance evidence. The [active roadmap](../../KGE-ARCHITECTURE-AND-ROADMAP.md#current-task) owns the current task and sequencing.

Status values: NOT STARTED / IN PROGRESS / PARTIAL / BLOCKED / READY FOR REVIEW / ACCEPTED. Only reviewer marks ACCEPTED.

| Task | Status | Review / commit |
|---|---|---|
| T01 Baseline and registry | READY FOR REVIEW | [Registry and onboarding checkpoint](#t01-registry-and-onboarding-checkpoint) |
| T02 Canonical identities and ontology | READY FOR REVIEW | [Canonical model checkpoint](#t02-canonical-model-checkpoint) |
| T03 Evidence, trust and source safety | READY FOR REVIEW | [Evidence checkpoint](#t03-evidence-checkpoint) |
| T04 Engineering extractors | READY FOR REVIEW | [Engineering extraction checkpoint](#t04-engineering-extraction-checkpoint) |
| T05 Generation and independent verification agents | READY FOR REVIEW | [Agent roles checkpoint](#t05-agent-roles-checkpoint) |
| T06 Reconciliation and semantic validation | READY FOR REVIEW | [Reconciliation checkpoint](#t06-reconciliation-checkpoint) |
| T07 Compiler and hierarchical projections | READY FOR REVIEW | [Compiler checkpoint](#t07-compiler-checkpoint) |
| T08 Change proposals, approval and publication | READY FOR REVIEW | [Publication checkpoint](#t08-publication-checkpoint) |
| T09 Progressive traversal and discovery | READY FOR REVIEW | [Traversal checkpoint](#t09-traversal-checkpoint) |
| T10 Freshness, incremental maintenance and rollback | READY FOR REVIEW | [Freshness checkpoint](#t10-freshness-checkpoint) |
| T11 Harness context and authorization | READY FOR REVIEW | [Harness context checkpoint](#t11-harness-context-checkpoint) |
| T12 End-to-end fixture and adversarial benchmark | READY FOR REVIEW | [Fixture benchmark checkpoint](#t12-fixture-benchmark-checkpoint) |
| T13 Native portability and public-repo release gate | READY FOR REVIEW | [Native release gate](#t13-native-release-gate) |
| T14 Required basic hierarchical explorer | READY FOR REVIEW | [Explorer and release handoff](#t14-explorer-and-release-handoff) |


Reviewer alone marks ACCEPTED. Each task handoff must record commit, requirement/test IDs, actual commands and results, source/adapter coverage, blockers, migration/rollback notes and next dependency. See IMPLEMENTATION-GUIDE.md.

## T01 enterprise prototype reference and component migration matrix

The separate enterprise prototype is archived at `C:/AI/knowledge-graph/enterprise-knowledge-graph-demo.zip`. Its SHA-256 is `89ddc54c4435df822d6f242f9a5e34a8b705f609abb1131bea5b23fa71a1f622`. The archive was unpacked into temporary storage for `python -B -m unittest discover -s tests -v`. All 19 existing tests passed under Windows Python 3.14.3. The archive hash matched before and after the run.

- **Graph and traversal · reuse the concepts and regression cases.** Prototype `src/database.py` and `src/graph_queries.py` illustrate forward and reverse adjacency, callers, and transitive impact. V5 uses canonical IDs, bounded traversal and authorization-filtered projections in `kge_v5/ontology.py`, `compiler.py` and `query.py`. The prototype's storage adapters and hardcoded business identifiers stay in the reference archive.
- **Relationships and ontology · reuse the vocabulary as a mapping reference.** The prototype relationship registry, invocation fixtures, and source/target validation are useful test inputs. Map each adopted relationship to a V5 type and preserve endpoint semantics. V5 onboarding and canonical identity contracts determine ownership and participation.
- **Evidence and trust · replace the acceptance checks.** The prototype validator checks evidence references and source metadata. V5 must establish that the citation supports the specific assertion and distinguish synthetic, source-verified and reviewed facts. Carry the unrelated-evidence and synthetic-as-source-verified cases into T03 and T06 review.
- **Storage, branches and publication · isolate the SQLite implementation.** Keep the DDL, database, seeding and branch overlay code in the archived prototype. Branch and delta examples can inform V5 tests. V5 stores immutable graph revisions and audit records using the reviewed publication workflow. T08 and T10 own approval, crash recovery and rollback.
- **Context and business queries · replace the entry points.** Keep persona and business cases as synthetic expected results. V5 uses authenticated scope and explicit traversal and response budgets. T09 and T11 own the generic query and harness checks.
- **Fixtures, ingestion and visualization · isolate synthetic data and reuse expectations.** The curated fixtures and offline viewer are examples of graph shape and presentation. V5 extracts from approved pinned repositories, independently verifies candidates and exports authorized engine projections. T04–T06 and T14 own these checks.

**Authority map.** `config/scope.json` owns approved registry data. Authored Markdown remains in the existing category folders. The accepted revision store owns published assertions and evidence. Its generated views belong under `knowledge/graph` and `knowledge/sources`. Source checkouts are read-only. Machine bindings and operational state remain separate from the knowledge workspace. The available synthetic knowledge archive has the top-level and nested knowledge folders described by the V5 architecture. Production workspace identity and OKF compatibility remain unverified.

**Layout baseline.** The synthetic knowledge ZIP at `C:/AI/demo-graph/piggymetrics/app-knowledge-graph-poc-synthetic-1795735569352.zip` has SHA-256 `52b26a5c08e7f59e629589d776aa524041a2a466294f541ccd577aabcdaa6d39`. In a temporary extraction, all 19 expected paths existed. The V5 graph and evidence export round-tripped, and all 22 original files retained their hashes. This verifies preservation in the supplied synthetic layout. A production migration would need a confirmed authoritative workspace and a reviewed ID and file authority map.

**T01 acceptance evidence.** `test_onboarding.py` exercises shared app codes across two Journeys and Discoveries, distinct IDs for two repositories with the same name, missing-input previews, reviewed prefix rules, repeat onboarding, scope denial and containment checks. Its new unknown-provider case verifies that rejection occurs before inventory authorization and before writes. `test_source.py` covers persistent approvals and relocated checkouts, wrong origins, dirty and missing checkouts, denied siblings, directory redirection, bounded polyglot discovery and secret exclusions. The full V5 suite passed 90 tests under Windows Python 3.14.3 with `python -B -m unittest discover -s tests/v5 -q`. These fixtures establish the T01 review boundary. The prototype weaknesses assigned to later tasks remain separate acceptance checks.

## Conformance gaps

This list tracks the audit of `2bf8d29`. Passing fixture tests do not close a gap unless they exercise the relevant contract.

- T01. Fixed and tested discovery settings in the approval delta, nested missing-field prompts, and durable source approvals and machine-local bindings. The generated graph and evidence round-trip through the V5 knowledge paths while preserving the authored workspace. OKF compatibility and migration of an existing production knowledge workspace remain unverified.
- T02. Fixed and tested alias propagation through reconciliation and compilation, and retention of retired canonical and alias IDs in staged contributions. Publication carries the retired-ID records with the reviewed graph.
- T03. Fixed and tested revalidation of serialized evidence with a fresh registry and pinned reader. The check derives the expected record from the authorized snapshot and requires an exact match.
- T04. Fixed and tested partial coverage for unsupported Spring mappings. Supported declarations in the same file remain available.
- T05. Fixed and tested materialization of independently supported test declarations and configuration bindings. Declaration evidence does not establish execution or coverage.
- T06. Fixed and tested provider bindings against the approved registry delta. The end-to-end fixture now obtains its mapping through registry approval.
- T07 and T09. Compiler and traversal regression tests passed with the repaired onboarding, reconciliation, publication and freshness contracts.
- T08. Integrated persisted source onboarding, the ingestion queue and proposal staging through a runtime entry point. Accepted contribution state resumes through the stored proposal. Git audit can replay accepted file records onto a dedicated ref without touching the checkout or switching the active graph.
- T10. Build-impact reports now select related source paths for re-extraction. Query details expose host-supplied freshness through a separate repository permission.
- T11. Fixed and tested context sufficiency. Visible evidence must support the required link in the selected path, including after byte-budget trimming.
- T12. Fixed and tested scoring of unexpected routes, duplicate invocations and unsupported test execution results alongside expected fixture predicates. Formal scenario acceptance remains a separate review.
- T13. Both pinned public samples were rerun against the repaired code. PiggyMetrics matched 3 of 3 selected facts and PetClinic matched 4 of 4. All four sampled evidence digests matched. The native release gate is configured to rerun on the updated feature branch.
- T14. Fixed and tested recording and export of assertion IDs from actual scoped traversals. The explorer rechecks trace, assertion and item visibility and pins export to the trace revision.

The repaired suite passed 89 tests on Windows x64 under Python 3.12.12 and 3.14.3. The Windows native gate on the repaired workflow recorded graph revision `rev:7104514e3d29b35c9afaf6a7ea9f7814c48594a89abc83fd14824e0551f6fe5b`. The local headless explorer smoke reran successfully after switching the benchmark to the runtime ingestion entry point. These checks use V5 sources and fixtures. Reviewer sign-off, enterprise integration and OKF compatibility are tracked as separate release evidence.

## T01 registry and onboarding checkpoint

Branch `feature/kge-v5-t01`. The registry has one authority at `config/scope.json` in the selected knowledge workspace. It stores stable IDs, explicit relationships and approved change history. The registry accepts journey and Discovery participation and preserves explicitly supplied legacy direct links. The V5 format is a clean start without an import from the previous engine. Rollback of this development checkpoint is by Git revert. The OKF profile remains unverified.

In the repaired runtime, the accepted revision store owns published technical facts and evidence. The V5 knowledge layout exposes their generated, revision-tagged views under `knowledge/graph` and `knowledge/sources`. The generated pointer advances after both views are complete. Authored category Markdown and existing workspace metadata stay under their existing ownership. `test_knowledge_layout.py` round-trips published data in a V5-layout fixture and checks that those files retain their original bytes. Machine bindings and source approvals live in a separate host-local directory.

The host supplies the trusted actor and policy callback. A deterministic manifest or host prompt can preview a delta without writing. Approval is bound to the reviewed digest and base revision, and a writer lock and atomic replacement protect the transaction. The host retains source approval records and machine-local bindings and is responsible for authentication and filesystem isolation. Repository registration supplies a canonical ID. The metadata mock serves the approved host and organization. A separate approval and runtime permission authorize inventory of an exact Git repository and commit. Inventory returns bounded metadata and manifest-based module candidates. Source paths remain outside the canonical registry. Source discovery currently supports standalone local Git checkouts. Remote acquisition and real provider inventory are outside this checkpoint.

On November 26, 2026, `python -B -m unittest discover -s tests/v5 -v` passed 16 tests with zero skips on Windows x64 under Python 3.12.12 and 3.14.3. `test_onboarding.py` covers AT-01, the registry portions of AT-02 and AT-03, denied and stale approvals, and scoped mock metadata pages. `test_source.py` verifies repo-only onboarding, relocation, pinned revisions, dirty-checkout rejection, wrong origin, missing roots, denied siblings, tracked links, secret exclusions and bounded polyglot inventory using temporary Git checkouts from V5 fixtures. The manual four-runner smoke workflow awaits CI execution. No live provider or real source was accessed.

T02 extends canonical registry identities into graph concepts, typed relations and reference bindings. Review remains pending.

## T02 canonical model checkpoint

Branch `feature/kge-v5-t02`, based on T01 commit `e891a6f`. The versioned model in `kge_v5/ontology.py` validates canonical identities, scope, relationship endpoints, explicit participation, separate repository contributions, and reviewed bindings and aliases. The T01 registry ID becomes the canonical concept ID. An explicitly supplied legacy journey link maps to `USES` with its legacy flag and original evidence. Rename aliases point to that same approved identity. A resolved external reference retains its original assertion and evidence alongside the reviewed binding. There is no V2 data importer.

The V5 suite passed 24 tests with zero skips on Windows x64 with Python 3.12.12 and 3.14.3. `test_ontology.py` covers same-route APIs across providers, shared app-code participation, source-scoped call sites, alias continuity, inverse relationships, legacy links, optional entry-point groups, host-scoped repository identities and combined ownership cycles. This contributes to AT-02 and AT-03. Evidence verification, review-record authentication and published projections are later tasks. Rollback of the development checkpoint is by Git revert. T03 adds evidence and safe source reads.

## T03 evidence checkpoint

Branch `feature/kge-v5-t03`, based on `7bcba71`. The pinned snapshot reader enforces reviewed repository and commit, runtime checkout and model-egress permission, safe relative locators, bounded inventory, UTF-8 decoding and redaction. The evidence registry records a SHA-256 digest of the redacted text, snapshot ID, path and optional range/symbol. `EVIDENCE_CHECKED` means locator and digest checked. It does not imply semantic review or approval. Registry approval history records context authorship and review separately.

The V5 suite passed 29 tests with zero skips on Windows x64 with Python 3.12.12 and 3.14.3. `test_evidence.py` covers denied and revoked access, missing or changed locators and digests, hostile fixture text labelled as untrusted source, and credential sentinels absent from the model block and evidence record. T01 Git fixtures additionally cover denied siblings and tracked links. Tests use synthetic local Git checkouts and an in-process host policy. Native junction handling, production authentication and a live provider remain unverified. The host controls process/filesystem isolation and supplies additional sensitive literals for redaction. Rollback is by Git revert. T04 adds provider inventory and engineering adapters.

## T04 engineering extraction checkpoint

Branch `feature/kge-v5-t04`, based on `8fe018e`. Explicitly registered adapters produce evidence-linked candidates for Maven declarations, npm and project JSON, Spring properties and binding references, statically declared Spring, Express and FastAPI routes, Python project dependencies and a subset of GitHub Actions job syntax. The extractor records coverage and budget truncation. Equivalent observations from overlapping adapters in the same file share a candidate and record their contributors. Helios is unsupported, and the built-in TOML adapter requires Python 3.11 or newer. Dynamic routes, arbitrary YAML, effective dependency versions and runtime execution are outside these adapters.

The host-authorized inventory adapter translates paginated GitHub repository metadata and applies reviewed prefix rules to deduplicated host-scoped IDs. Completeness is explicit. Host controls credentials and HTTP transport, including redirects and response limits. The queue plan previews one job per approved repository and commit. T08 provides the durable coordinator. Tests use the V5 fixture pages and local synthetic Git checkouts. The live GitHub smoke, native platforms and full acceptance scenarios remain pending. T05 adds candidate-only generation and independent verification.

`python -B -m unittest discover -s tests/v5 -q` passed 36 tests with zero skips on Windows x64 with Python 3.12.12 and 3.14.3. `test_extraction.py` covers F01, F03 and F07–F10 in the supported engineering fixtures, a polyglot snapshot, budget truncation, a separately registered fake adapter and duplicate queue inputs. `test_onboarding.py` checks fixture ground truth and incomplete pagination for AT-04. Rollback is by Git revert.

## T05 agent roles checkpoint

Branch `feature/kge-v5-t05`, based on `c3f17c5`. The provider-neutral generation and verification roles receive bounded, redacted data after separate role and destination authorization. Each candidate is bound to the repository, cited locators and snapshot. Independent verification receives the original cited data alongside the assertion, with no generator rationale. Source-only test-pass claims cannot pass. A context role may preview a registry change, and deterministic onboarding remains available. Role responses do not grant registry, source or publication approval. Host-controlled adapter isolation and authenticated roles remain integration responsibilities.

`python -B -m unittest discover -s tests/v5 -q` passed 39 tests with zero skips on Windows x64 with Python 3.12.12 and 3.14.3. `test_agents.py` exercises an invented handler, an incorrect fallback, a test result without execution evidence, independent supported verification, denied approval output, context reuse and the request budget. The tests use fake adapters and pinned synthetic local source. Real model quality and production host isolation remain unverified. Rollback is by Git revert. T06 reconciles accepted candidate contributions and reference bindings.

## T06 reconciliation checkpoint

Branch `feature/kge-v5-t06`, based on `def3f99`. A repository contribution stages evidenced API definitions, call sites and external references alongside engineering candidates. Reconciliation validates contribution and registry scope, preserves original consumer assertions, and creates separate bindings through approved provider mappings and route identity. Ambiguity remains explicit. Partial source coverage preserves prior graph facts, and staging emits a per-record diff. Shared enterprise IDs appear once. Review records and protected publication are later tasks. Rollback is by Git revert.

`python -B -m unittest discover -s tests/v5 -q` passed 43 tests with zero skips on Windows x64 with Python 3.12.12 and 3.14.3. `test_reconcile.py` covers consumer-first and provider-first equivalence (AT-12 and AT-13), same-route distinct providers, ambiguous mappings, foreign contribution rejection and unrelated repository preservation. Model-assisted semantic accuracy across real repositories remains unverified. T07 compiles and projects the staged model.

## T07 compiler checkpoint

Branch `feature/kge-v5-t07`, based on `c6bfa47`. The compiler validates candidate records and emits canonical JSON, a content-derived revision, forward and reverse assertion indexes, and an evidence index. Hierarchical views operate on approved IDs, suppress redundant legacy membership in a visible Discovery path, distinguish explicit relevance from app-code participation, and expose repository engineering candidates when permitted. Dependency summaries retain assertion proof and yield to exact edges as the hierarchy expands. Filtering happens before projection counts. The API is a Python library. T08 adds protected publication, and T09 adds traversal and pagination.

`python -B -m unittest discover -s tests/v5 -q` passed 48 tests with zero skips on Windows x64 with Python 3.12.12 and 3.14.3. `test_compiler.py` covers stable serialization and indexes, AT-21 exact-link expansion, evidence filtering, shared Discoveries and invalid evidence. Native cross-platform digest comparison remains a T13 gate. Rollback is by Git revert.

## T08 publication checkpoint

Branch `feature/kge-v5-t08`, based on `810bec6`. The runtime stages exact digest-bound changes under approved source scope. A distinct reviewer approves the staged diff and a trusted publisher rechecks source policy and the active base. Immutable graph and audit files precede the atomic active pointer switch. Active-history traversal excludes records orphaned before the switch. The OS releases the writer lock if a process exits. The durable queue supports checkpoints, retry, defer, cancellation, rejection, exact source reuse and recovery after publishing but before recording queue status.

Runtime storage belongs to the trusted host and must be separate from application source. File audit and Git are separate transactions. The host can export the active history for Git audit after a successful pointer switch. If Git recording fails, retry the audit export from active history without switching or republishing. The library does not perform a Git commit itself. Development rollback remains Git revert. T10 adds runtime rollback via an auditable publication.

`python -B -m unittest discover -s tests/v5 -q` passed 54 tests with zero skips on Windows x64 under Python 3.12.12 and 3.14.3. `test_publication.py` covers AT-16 and AT-17 proposal permission, tampering, stale base and queue recovery behavior, plus the crash-before-switch portion of AT-20. The consumer and provider publish in sequence and the original reader retains its pinned view. Production policy integration and native OS CI remain unverified. T09 reads the published graph through bounded discovery and traversal.

## T09 traversal checkpoint

Branch `feature/kge-v5-t09`, based on `6371aad`. The read-only query API supports direct canonical lookup, filtered search, expansion, paginated connections, paths and reverse impact. Signed cursors bind revision, query and visible result. Traversal budgets bound depth, unique nodes, edges and examined links. Resolved dependency paths preserve the underlying assertion and original direction. Concept details show visible source evidence and known repository coverage. Published graph queries do not access source directories or start ingestion. T11 adds authenticated harness integration and a context byte budget.

`python -B -m unittest discover -s tests/v5 -q` passed 58 tests with zero skips on Windows x64 on Python 3.12.12 and 3.14.3. `test_query.py` checks shared canonical identity through two journeys, direct API entry, AT-22 typed forward and reverse traversal, cursor visibility, dependency cycles and truncation. Rollback is by Git revert. T10 records source freshness and auditable runtime rollback.

## T10 freshness checkpoint

Branch `feature/kge-v5-t10`, based on `a463c2a`. Refresh compares approved Git commits and maps changes, renames and deletions through evidence to the affected records. Build manifest changes conservatively mark the repository's evidence for review. Changed supported files can be re-extracted independently, and reviewed deletions affect only the owning contribution. Normative conflicts remain visible for approval. Freshness metadata is separate from the graph. Missing inventory entries create availability diagnostics and do not remove registered repositories.

Runtime rollback stages a previously reachable revision for separate approval and appends a new audit publication. The restored graph retains its original revision and freshness becomes unknown. Queue reuse does not rely on publications before the rollback. Development rollback remains Git revert. T11 will expose a scoped harness context and a request-only update interface.

`python -B -m unittest discover -s tests/v5 -q` passed 62 tests with zero skips on Windows x64 under Python 3.12.12 and 3.14.3. `test_freshness.py` covers Git rename/change mapping and normative impact (AT-18), contribution preservation and absent inventory (AT-19), and the rollback audit and unknown freshness outcome (AT-20). It uses local synthetic Git revisions. Repository hosting and enterprise stewardship policies remain host integrations.

## T11 harness context checkpoint

Branch `feature/kge-v5-t11`, based on `49f9d13`. The harness service pins one accepted revision through an internal reader role. The authorized Discovery scope controls concept, assertion, binding, alias and evidence visibility. Traversal works on this visible topology under work, depth, node and edge limits. The response also has a serialized byte cap and a data trust label. Requests block when critical knowledge or its evidence is missing. Onboarding, refresh and coverage requests stay in a separate intake directory and do not grant membership, checkout access, publication or deployment.

`python -B -m unittest discover -s tests/v5 -q` passed 66 tests with zero skips on Windows x64 under Python 3.12.12 and 3.14.3. `test_context.py` covers AT-23 scoped context, missing or restricted endpoints, raw-export denial, request intake and budget enforcement. Service authentication and process isolation remain host integrations. Development rollback is by Git revert. T12 exercises the workflow against end-to-end fixtures and scores the results.

## T12 fixture benchmark checkpoint

Branch `feature/kge-v5-t12`, based on `c344620`. `test_end_to_end.py` initializes two local Git fixture repositories and drives registry approval, exact source approval, extraction, fake generation and source verification, queue processing, independent publication approval and scoped harness context. Consumer-first remains unresolved until the provider publishes. Both ingestion orders produce equal canonical graphs.

On November 26, 2026, the targeted fixture matched 11 of 11 scored facts, with full precision and recall within the interface, behavior, engineering and enterprise predicates. All 9 sampled evidence digests matched. The context returned `proceed`, the expected link path and 6,549 serialized bytes. The full fixture run took about 4.60 seconds on Windows with Python 3.14.3. The independent source-only predicate check matched 10 of 11 in about 0.86 seconds. Its gap was F06, which checks the engine's binding rather than a source declaration. This is an offline deterministic fixture measurement with fake roles and targeted predicates. Real model accuracy and the full release acceptance matrix remain unverified.

Fixture commits were `652673e82e4957b376c07f33a54dc3945154c928` and `c0bb782d8b075e07cd624063bbf63a06c8cfb419`. Graph revision was `rev:6e28359a2fa99a37dd4428e5ac4b8c3608c81a3cd7922d8039fa8d0616ab8007`. `python -B -m unittest discover -s tests/v5 -q` passed 67 tests with zero skips on Windows x64 under Python 3.12.12 and 3.14.3. Focused suite cases also cover unsupported adapters, adverse source data, authorization, pagination, proposal rejection and queue recovery. Rollback is by Git revert. T13 executes the native matrix and samples the public repositories.

## T13 native release gate

Branch `feature/kge-v5-t13`, based on `e2dc429`. [Native run 45932576868](https://github.com/Kochikame007/knowledge-graph-engine/actions/runs/45932576868) completed all four jobs and the comparison. It exercised Windows x64 (Python 3.12.10, Git 2.56.1.windows.1), Linux x64 (Python 3.12.16, Git 2.56.1), macOS ARM64 (Python 3.12.10, Git 2.56.1), and macOS Intel (Python 3.12.10, Git 2.55.0). All emitted `rev:6e28359a2fa99a37dd4428e5ac4b8c3608c81a3cd7922d8039fa8d0616ab8007`, equal normalized context output, and equal polyglot, library, infrastructure and unsupported-format fixture digests.

The pinned public sample initially missed all four selected Spring routes. The adapter now handles static MVC controllers and the sampled legacy `@RequestMapping` form. The rerun matched all 3 targeted PiggyMetrics facts at `6bb2cf9ddbca980b664d3edbb6ff775d75369278` and all 4 PetClinic facts at `3aae6ccdd35535054dc972439a461243d41655e2`. All 4 returned file evidence digests matched. The one-page public GitHub metadata smoke returned one visible repository and a continuation without implying complete visibility. The live response exercised canonical organization-ID pagination. These samples cover route declarations and selected direct dependencies. Runtime behavior, build execution, enterprise GitHub, Helios and real model quality remain unverified. `tests/v5/public_benchmark.py` records exact commands through its checkout and metadata modes.

After the public regression fixes, the V5 suite passed 69 tests with zero skips on Windows x64 on Python 3.12.12 and 3.14.3. [Native run 45932977642](https://github.com/Kochikame007/knowledge-graph-engine/actions/runs/45932977642) completed all four jobs and the comparison on final T13 commit `11ab61a`. T14 adds the read-only explorer and final review handoff.

## T14 explorer and release handoff

Branch `feature/kge-v5-t14`, based on `11ab61a`. The self-contained HTML explorer uses only authorized engine query views. It navigates Journeys, Discoveries, app codes, repositories, applications and entry points, shows engineering records, reveals exact dependency links and source evidence, and labels synthetic and recorded traces. The payload deduplicates canonical concepts and excludes restricted topology, evidence and traces before export. Shared-source ingestion reuses the same pinned snapshot across membership-only registry changes. Polyglot module ownership can assign two explicitly registered applications to one repository without merging their same-path APIs.

`test_explorer.py` verifies AT-21 to AT-23 explorer projections and export behavior. The headless Chrome smoke (`tests/v5/explorer_browser_smoke.cjs`, Chrome 158.0.8127.38, Node 24.15.0, Windows x64) opened the local demo, followed Journey and Discovery navigation, replaced a dependency summary with an exact link, retained focus, opened the provider endpoint, and displayed source evidence and the synthetic trace label. Production host authentication, broad assistive-technology testing and enterprise configuration remain review topics.

The release model smoke (`tests/v5/model_smoke.py`) ran Ollama 0.40.16 with locally installed `qwen3.5:9b`, digest `56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90`, on the pinned synthetic consumer commit `652673e82e4957b376c07f33a54dc3945154c928`. The policy allowed only that snapshot and a temporary loopback endpoint. A direct candidate-verdict prompt incorrectly supported the planted route. The final source-first verifier independently extracted a witness before deterministic comparison. It supported `GET /accounts`, marked the planted route insufficient, and reproduced the evidence digest. Generation used 295 input and 28 output tokens. Each of the two verifier calls used 322 input and 28 output tokens. This verifies one bounded fixture, with separate model invocations and no live enterprise source. False positives under candidate-conditioned prompts remain a known failure mode.

See the [release checklist](RELEASE-CHECKLIST.md) and [acceptance evidence](ACCEPTANCE-MATRIX.md#execution-evidence). Reviewer acceptance and enterprise integration remain pending. Development rollback is by Git revert.

`python -B -m unittest discover -s tests/v5 -q` passed 76 tests with zero skips on Windows x64 on Python 3.12.12 and 3.14.3. The final suite included an actual Windows junction escape check, two explicitly assigned polyglot providers, and snapshot reuse after a registry membership change.

## V5-F02 verification integrity and evidence binding

Status is ready for product-owner review. The pre-change reproduction supplied a synthetic reviewed dictionary that asserted `GET /invented` and cited an unrelated file. The old contribution preparation promoted the candidate without a verification execution. The reproduction stopped at contribution preparation.

The implementation reuses the approved snapshot reader, canonical hashing, deterministic extractors, reconciliation and immutable publication store. The verifier now receives authorized source before any comparison with candidates. The engine checks exact source spans and records ledger-backed receipts for independent reviews and deterministic extraction. Contribution preparation, reconciliation, approval, publication and rollback validate these receipts. Partial refresh preserves the earlier audit and invalidates evidence from changed paths. The authoritative repository layout is unchanged.

On November 26, 2026, `python -B -m unittest discover -s tests/v5 -q` passed 93 tests with no skips on Windows x64 with Python 3.12.12 and 3.14.3. The focused reconciliation suite passed all six tests with the original forged route included. AT-15 coverage includes a forged review, same-ID candidate changes, altered evidence, foreign scope, replay against a changed snapshot, repeated verifier identity, an unsupported route with an unrelated witness, and an unsupported claim of test execution. The valid cases exercised a ledger-backed independent witness, a declared test and a deterministic-only refresh. The refresh used a new Git commit, retired the changed route, preserved its audit and extracted the replacement route.

AT-16 and AT-17 coverage includes digest-bound independent approval, a tampered contribution rejected at staging and a receipt removed from the fixture store after approval. The publish attempt failed and the active graph stayed at the previous revision. A valid rollback restored both the graph and its associated audit. The Consumer/Provider fixture also passed the AT-12 and AT-13 regression checks for consumer-first unresolved references, canonical provider binding, equal graphs in both ingestion orders and matching sampled source digests.

The Windows x64 native fixture command `python -B tests/v5/native_gate.py record <artifact-path>` produced graph revision `rev:49adb75a88f5710af051fbdc4c89c3b91d388556e1b5e7d5aa80c87c7dd4a3ed`. The fixture ID changed because the invocation now cites its source call and corroborating reference declaration. No new Linux or macOS runs or live-model evaluation were performed. Source observations describe static code in the supported adapter subset. Runtime execution, dynamic target resolution and business intent require separate evidence. The host must control write access to the ledger and execution adapters. Unsealed ingestion state must be restaged from approved pinned source for the receipt-backed workflow. Formal scenario acceptance is pending reviewer sign-off.

## V5-F03 honest extraction coverage

Status is ready for product-owner review. The pre-change reproduction returned empty fact lists without diagnostics for an Express router using a local literal path constant, a FastAPI router mounted with a static prefix and a minimal Maven POM with project coordinates.

The remediation reused the pinned snapshot reader, adapter interface, partial-inspection exception, F02 receipt path and authorized graph projections. The updated adapters retain static routes alongside partial results, combine provable FastAPI prefixes and extract Maven project identity, packaging and module declarations. Reports distinguish inventory scope, adapter inspection, recognized facts and known gaps. They include file-budget and selective omissions, unsupported input and adapter disagreement. The compiler rejects a semantic completeness claim on a report. Graph queries and the explorer show scoped reports. Context asks for expansion on open-ended requests and requires the requested evidence for specific claims.

On November 27, 2026, all 99 V5 tests passed on Windows x64 with Python 3.12.12 and 3.14.3. The 13 extraction tests exercised static and dynamic routes, unknown mounts, minimal POMs, malformed and empty input, mixed modules, bounded and selective inventories, unsupported language and conflicting adapter facts. Harness and explorer tests verified authorization filtering, coverage warnings, continued use of sufficient positive evidence and blocking when required evidence is missing. The headless Chrome smoke passed navigation, evidence, trace and coverage rendering.

The Windows native fixture command produced `rev:3a7ad99b8080d41b0e04fec17e342242d8ed99c0006aac6f3f98ef5f7acb1481`. Linux and macOS were outside this run. The [coverage contract](CONTRACTS.md#extraction-coverage) records the finite adapter subsets. Runtime-generated routes, cross-file FastAPI mounting and effective Maven models remain outside the static extractor. Previously published graphs without coverage reports still support the legacy read path. Scenario acceptance remains pending product-owner review.

## V5-F04 integrated execution

The previous ingestion signature accepted only a per-run review callback and the queue plan had no model execution mode. The runtime now supports explicit deterministic and combined modes. A trusted host configures provider-neutral adapter constructors once. Combined mode preflights both egress permissions, selects bounded source documents, invokes independent F02 roles and records the verification receipt. Refresh uses the same execution path and can include corroborating evidence for changed assertions. Queue checkpoints record the selected mode, limits, snapshot, coverage, adapter versions, role attempts and verification ID. A failed combined run remains failed until retried.

On Windows x64, the full V5 suite passed 101 tests on Python 3.12.12 and 3.14.3. The subsequent six-test end-to-end run passed with the timeout and invented-route cases included. Tests exercised deterministic execution without model access, independent fixture adapters, missing verifier, egress denial before generation, malformed and oversized output, sanitized provider failure, retry after restart, selective refresh and separate approval. An invented route was withheld from the published fixture. A timed-out adapter blocks further invocations on that factory until its in-flight work returns. The core does not forcibly cancel host adapter code.

On candidate `97e7962`, the existing live smoke ran independent role calls via Ollama 0.40.16 with local `qwen3.5:9b`, cloud disabled, and only the approved synthetic consumer snapshot. It supported `GET /accounts`, withheld `GET /invented` and matched the evidence digest. [Redacted smoke result](fixtures/remediation/model-smoke-windows.json)

## V5-F01 command-line workflow

The baseline exposed the individual libraries and fixture scripts. `python -m kge_v5` now connects authorized registry setup, metadata discovery, exact source approval, resumable ingestion, publication, read-only discovery and explorer, incremental refresh and reviewed rollback. The host configuration binds workspace, deployment state and token-authenticated principals to scoped grants. CLI roles use the existing approval controls. Deterministic ingestion reuses matching attested contributions on a membership-only registry update.

Both CLI system tests passed on Windows x64 with Python 3.12.12 and 3.14.3. They used separate authenticated processes and clean workspaces, verified mocked metadata, consumer-first/provider-later knowledge, reviewed refresh and rollback, and a second unrelated FastAPI repository. Negative cases covered missing input, denied operations, canceled and rejected jobs, stale approvals, a missing source checkout and successful retry after binding the approved checkout. The earlier full suite exercised all other cases but the second CLI fixture had a Windows line-ending mismatch. The focused reruns passed after configuring that fixture's Git line endings explicitly. [CLI usage and host configuration](../../README.md#run-the-cli)

## V5-F05 engineering knowledge and connections

Before the change, package metadata with scripts and engines produced no facts, a workflow emitted only its job header, and Spring YAML matched no adapter. Engineering extraction now includes package and Nx declarations, static Spring YAML documents and profiles, workflow triggers, jobs, runners, declared commands and supported artifact declarations. The existing ontology links scoped build definitions, actual configuration consumers, prerequisite jobs, declared artifacts and shared package identities. Per-consumer dependency usage retains the declared range and scope. Engineering queries page authorized records by repository, application or module. Harness context and the explorer use that same view.

The full V5 suite passed 106 tests on Windows x64 with Python 3.12.12 and 3.14.3. The 15 extraction tests included secret canaries, unsupported YAML and workflow expressions, distinct profile values, one dependency identity with two declared ranges, correct prerequisite direction, and graph evidence filtering. CLI tests exercised evidence-backed engineering retrieval and harness context. Supported YAML is a bounded static subset. Effective package resolution, workflow execution, deployment state and Helios remain outside the demonstrated subset. The task uses only local source inspection and does not execute declared commands.

## V5-F06 hierarchical navigation and explorer

Previously, application views exposed API operations directly even where a controller or router was known. Pinned static source now supports scoped controller and router groups. API canonical identity remains provider-scoped. Ownership, participation and implementation can be expanded separately. The explorer searches exported views, shows authorized incoming and outgoing links, surfaces reference state when permitted and caps both view count and serialized size. Group expansion reveals original assertions and evidence.

The V5 suite passed 107 tests on Windows x64 on Python 3.12.12 and 3.14.3. Tests covered two same-named controllers in separate modules, several operations per controller, stable provider-scoped identities, reverse links, source proof, budget limits and restricted exports. Headless Chrome passed dependency expansion, focus retention, controller search, the incoming-link inspector, coverage, evidence and trace rendering. Unknown mounts retain their parser diagnostics. Unsupported dynamic resolution and live trace playback remain outside the implemented static subset.

## V5-F07 independent benchmarks

The warehouse fixture keeps its expected facts separate from source input. Java, Python and TypeScript declarations exercise a shared route path on independent providers, a repository-scoped provider mapping, configuration, build identity and workflow prerequisites. Both actual approval and publication orders produced the same graph. All 10 scored facts, all four negative checks and all seven evidence digest checks passed. Repository-wide source completeness remains unknown. Reproduce with `python -B tests/v5/test_unfamiliar_benchmark.py` and see the [raw Windows results](fixtures/remediation/warehouse-windows.json).

One scripted retrieval trial per mode used the same two-read budget and independently checked the returned path and symbol. Both returned the correct result. The source-only trial read two files and 186 bytes. The graph-aided trial read one file and 102 bytes and used a 22-byte locator hint. In that run, elapsed times were 182.69 and 125.88 milliseconds.

A separate live editing trial on candidate `97e7962` used the same pinned synthetic warehouse source and local model settings in both modes. Independent syntax-tree checks confirmed both structured edit proposals targeted the primary route with the correct value, preserved the route and left the backup outside the change. Source-only used two reads and 205 input tokens. Graph-assisted used one read and 147 input tokens with a 33-byte hint. The source-only run included a 7.33-second cold model load, so the two elapsed values do not establish a latency improvement. The trial involved one request per mode and measured neither cost nor production accuracy. [Opt-in benchmark command](fixtures/remediation/live_warehouse_benchmark.py) · [Raw live measurements](fixtures/remediation/warehouse-live-windows.json)

The targeted public rerun matched 3 of 3 PiggyMetrics facts and 4 of 4 PetClinic facts, with four matching evidence digests across both samples. The scope was one controller and one POM per repository. Live public metadata returned one visible repository with a next page and unknown completeness. The exact commits, selected coverage, counts and measurements are in the [PiggyMetrics](fixtures/remediation/piggymetrics-windows.json) and [PetClinic](fixtures/remediation/petclinic-windows.json) reports.

## V5-F08 native portability gate

Candidate `97e79628dd0e92a0debdf0def45cc297271dbc45` uses one Python patch version and records the engine SHA, runtime architecture, graph, traversal and portable fixture digests. Run 45948893100 on the preceding candidate failed during setup because Ubuntu 26.04 lacked the selected Python build. The replacement pins Ubuntu 24.04. On November 27, 2026, Windows x64, Linux x64, macOS ARM64 and macOS Intel each passed all 108 V5 tests using Python 3.12.10. The compare job and a separate local comparison of the downloaded artifacts both verified equal graph, context, warehouse and portability digests. The graph revision was `rev:69d4b183e6fd9f37849de4b67286503c08274562775d7f9a6a8cc67968ba5924`. [Native run and job logs](https://github.com/Kochikame007/knowledge-graph-engine/actions/runs/45949038942) · [Archived digest records](fixtures/remediation/native-45949038942.json)

## V5-F09 authorized enterprise smoke

Status is **BLOCKED**. The approved enterprise GitHub host and organization, authorized repository list, authentication or host credential profile, prefix rule and actual Journey and Discovery mappings were unavailable. No enterprise metadata or repository source was accessed. Fixture metadata and the approved public one-page smoke cover the separate offline and public checks. Helios remains unsupported without an authorized sample. An approved read-only host configuration and exact consumer and provider source scopes are needed to run the enterprise scenario.

## V5-F10 release evidence

The acceptance matrix, traceability map and release checklist identify the exact candidate and distinguish executable evidence from product-owner sign-off. The enterprise gate remains blocked. The feature branch is available for review. No release was tagged or published.

## Adaptive onboarding architecture investigation

Phase 1 inspected `2b8ee3adc250e9196bd4d9b857e901e4139f2a60` and reran 108 V5 tests on Windows x64 with Python 3.14.3. Targeted probes confirmed that standalone registration requires an app code, the context adapter accepts structured forms, organizational participation removal is unavailable, and the resolver requires Discovery and seed IDs. Both repository publication orders matched in the warehouse fixture. The synthetic validation workspace round-tripped through the existing knowledge layout. Public repository metadata was checked. Complete public ingestion and production contract changes await the product-owner gate. [Compliance report](reports/adaptive-onboarding/ARCHITECTURE-COMPLIANCE.md) · [Remediation and decisions](reports/adaptive-onboarding/REMEDIATION.md)

## G00 guided lifecycle checkpoint

**Ready for product-owner review.** G00 (F10/T01, G-R01–18) reconciled the supplied Guided Lifecycle Pack with the original V5 contracts and F01–F10, retaining the Phase 1 findings and evidence. Branch `feature/kge-v5-t14` remains at `2b8ee3adc250e9196bd4d9b857e901e4139f2a60`. There was no in-progress production change or staged work. Existing uncommitted Phase 1 reports, the prior progress entry, the supplied pack and the original remediation specification remain in place. G00 added a consolidated report, a synthetic probe and its result, and this checkpoint. No production code, acceptance status or Git history changed.

On Windows AMD64 with Python 3.14.3, `python -B -m unittest discover -s tests/v5 -q` passed **108 tests in 98.521 seconds**. The fresh synthetic batch probe recorded two first-repository role calls before a later repository failed its verifier egress check. The denied job made zero model calls and left the previously approved revision unchanged. The existing controls therefore protect each job, while the proposed whole-batch readiness gate remains missing. The report maps all G requirements and scenarios, preserves completed controls and gives one prioritized backlog. F09 workplace access remains blocked, and full public validation is a separate later gate.

G01–G08 have not started. The owner must review the consolidated findings, identity migration and association rules, guided approval sequence, intake/redaction boundaries and validation scope before the next implementation gate. [G00 consolidated report](reports/adaptive-onboarding/G00-CONSOLIDATED.md) · [Batch probe result](reports/adaptive-onboarding/g00-batch-results.json)

## G01 optional organizational scope

The owner authorized continuing the Guided Lifecycle tasks in sequence. Registry writes involving optional scope use schema 1.1, with schema 1.0 still readable. Repository-only extraction scopes technical facts to their registered repository ID and does not create a business hierarchy. Explicit module mappings and registered applications still determine technical ownership where supplied. Reviewed association operations support replacement and removal without changing technical IDs. An unambiguous legacy mapping can be retained explicitly during reassignment. Ambiguous legacy ownership requires clarification.

On Windows x64 with Python 3.14.3, the initial G01 regression run passed all 108 tests. A separate CLI test published two unrelated repositories with the same API path, then attached and detached an approved app code. The API IDs stayed distinct and stable, no Enterprise node was fabricated, and both membership changes reused the contribution. The progress evidence is local and formal acceptance is pending. The Phase 1 probes reproduce the previous behavior on the pinned investigation commit `2b8ee3a`.

## G02 guided intake and G03 preflight

Guided intake now persists a caller-owned session outside the authoritative repository, supports a structured manifest and labeled Markdown or plain text, records field-level document provenance, and returns targeted missing fields in headless mode. Recognized secrets and exact configured protected values are rejected before storage or model egress. The existing context proposal API now applies the same checks on ingress and output. Free-form document interpretation and guided prefix selection still require validation.

The readiness report covers all selected repositories and pins the approved commit, registry, published base, adapter versions, technical ownership, host policy and ingestion mode. Combined mode requires eligible generation and independent verification roles and authorized destinations for every repository. The plan needs explicit digest confirmation. Contribution reuse requires a matching sealed fingerprint. A Windows CLI test passed in 10.253 seconds, covering document provenance, sensitive input rejection, a missing source approval, reuse and authorization changes after readiness.

## G04 durable lifecycle and role integration

Guided execution now uses the existing extraction, coverage, verification and reconciliation pipeline. It stages one repository per command, checkpoints valid work, bounds retries to three attempts per job, and uses a session generation check to reject work that completes after cancellation. The reviewer receives a single digest-bound proposal for the full requested batch. Publication requires every source authorization, an independent approval and the same active base. The existing explicit ingestion commands remain available.

The same Windows CLI test established that the first staged repository remained unpublished, both sources were included in the approved publication, and a stale plan left the active history unchanged. The interrupted ten-repository run, live late-result cancellation and additional adapter failure cases still need dedicated evidence.

## G05 composable contributions and projections

The repository is a technical owner without an app code. Registry-approved provider mappings may target a repository or application. Reconciliation keeps a consumer unresolved until the approved mapping and exact source-derived method/path/version identify one provider. The targeted reconciliation test passed on Windows and demonstrated that reversed contribution order produced the same graph. The CLI fixture covers distinct same-route repository IDs, repository and application-code projections, reuse of the same app code through two Journey/Discovery contexts, and stable technical IDs through attachment and removal. The existing file layout and historical graph reader are reused. A production registry migration and standalone browser smoke remain unverified.

## G06 objective-driven context

The CLI and library accept typed repository, application, module, app-code, Journey and Discovery scopes, keep the existing Discovery interface, and retain separate intake and publication permissions. Objective resolution filters visible graph data before ranking and traversal. An authorized standalone request found its route and evidence without a supplied seed. Unknown candidates, outside-scope seeds and denied callers do not expose graph data. Ambiguity cursors bind ranking to the actor, scope, request and current graph revision. Coverage and freshness limits are available where authorized. Full guided evidence for continuation, authorization changes and freshness is still pending. [Guided commands](reports/adaptive-onboarding/GUIDED-RUNBOOK.md)

## G07 full public repository validation

**Blocked on the first public quality gate.** The full clean Spring PetClinic REST checkout at `3c1dadd3bcc6a1f2280382244d3681e6a23802a1` (Apache-2.0) completed guided preflight, deterministic staging, independent approval and publication in an isolated Windows x64 workspace on Python 3.14.3. Inventory included all 154 tracked files without truncation. Coverage reported 115 inspected units, 43 unresolved units and no omitted units, with eligible units unknown. The graph had 35 assertions and 11 evidence records. A repeat preflight chose reuse. Source builds and models were not invoked.

Two of eight independently derived representative facts matched, with both matching evidence digests. Those matches were the declared Spring Data JPA dependency and declared server-port configuration. Three OpenAPI operations, the controller group, its handler and its test declarations were missing. The Java adapter only emits route relationships from recognized literal annotations, and the extractor has no OpenAPI adapter. The examined controller implements a generated interface. The objective about owner-data changes returned `expand` with incomplete coverage. Publication without approval, an invented objective and the fabricated-route check passed. [Raw Windows results](reports/adaptive-onboarding/g07-petclinic-rest-windows.json) · [Source-level scoring script](reports/adaptive-onboarding/validate_petclinic_rest.py) · [Reproduction runbook](reports/adaptive-onboarding/GUIDED-RUNBOOK.md)

## G08 release checkpoint and remaining sequence

The first critical public failure stops expansion to Angular, the microservices sample and the FastAPI sample under the Guided Lifecycle runbook. The next G07 work is to support evidence-backed OpenAPI operation declarations and the corresponding Java interface, handler and test relationships without inferring runtime behavior from declarations, then rerun the same independent score before expanding the public evaluation. Outstanding G02–G06 evidence and architectural limitations are listed in the acceptance matrix. Specifically, guided checkpoints currently live in the session's operational record, while the explicit workflow retains its queue. The release architecture still needs shared queue-state references, validated combined-mode and prefix-discovery cases, and the remaining migration and context checks.

G08 final native comparison and release remain pending. The existing four-platform evidence applies to the earlier remediation commit only. F09/G-AT24 remains blocked on an approved enterprise host, organization, exact source scopes, credentials and mappings. Branch `feature/kge-v5-t14` remains based at `2b8ee3adc250e9196bd4d9b857e901e4139f2a60`. The guided implementation and evidence are preserved as working-tree changes. [Acceptance matrix](ACCEPTANCE-MATRIX.md) · [Release checklist](RELEASE-CHECKLIST.md)

### Guided working-tree verification

Windows x64, Python 3.14.3. The final `python -B -m unittest discover -s tests/v5 -q` run passed all 112 tests in 174.569 seconds. The guided CLI test passed with a verifier-egress denial on the second requested repository and zero role invocations. The ten-job interruption test verified three valid checkpoints at the fourth-job failure, a retry from a new process and exclusion of a cancelled late result. The existing headless Chrome test passed on a newly generated fixture export for expand, exact links, evidence, coverage, incoming links, controller search and traversal trace. This browser run used the synthetic Journey view. Standalone projections were verified through the CLI.

The PetClinic artifact records the exact published revision and a content digest of the engine Python files alongside the Git base. This is a local working-tree checkpoint.

## G07 PetClinic REST remediation and rerun

The earlier 2-of-8 result remains archived. Added static OpenAPI 3 operation extraction and a narrow generated Spring interface binding. The handler link requires the same approved snapshot to contain the OpenAPI declaration, a compatible Maven generator configuration and one matching Java override. Declared MockMvc coverage requires a matching literal request in a JUnit test method and the controller used by the test setup. The links represent declared source relationships. No service or tests were executed. Unsupported or ambiguous inputs do not gain a handler link. YAML operations cite the path key and method block separately, so unrelated redactions elsewhere in the spec do not affect those witness digests.

The full public REST rerun at `3c1dadd3bcc6a1f2280382244d3681e6a23802a1` matched all eight independent facts and all eight evidence digest checks. Both the handler and test relationships matched their expected source files. The graph contained 90 assertions and 79 evidence records. The objective query about owner changes returned `expand` with 13 evidence records and a declared test relationship. Repository-wide coverage remains partial. The guided regression test also exercises an unsupported external path reference, disabled tag generation, two eligible controllers and a missing matching method. [REST rerun](reports/adaptive-onboarding/g07-petclinic-rest-openapi-windows.json)

The paired sample pins Angular to `9b5c39c0ec4f04b2ceee40611ccf4a39af46e4fe`. Its README names Spring PetClinic REST and its default and production environment files agree on the REST base URL. Five pinned owner-service method and path declarations match the REST specification. The frontend package declares MIT, the sampled owner service carries an Apache-2.0 notice, and GitHub's metadata and pinned file list supplied no repository-wide license. The full checkouts are used locally for read-only validation, with notices retained. No product re-audit against the earlier gap document is recorded while the guided work is incomplete.

## G07 paired and monorepo evidence

- The Angular baseline published both repositories in either order and found zero Angular HTTP references. Bounded static extraction now ties supported calls to the workspace configuration, agreeing literal environment declarations and source call sites. The paired rerun found 13 Angular references and matched all five sampled calls. The independently approved provider mapping produced five sampled bindings. Before approval there were zero bindings. Both publication orders converged on one graph revision after association operations were normalized for review. Attaching the repositories to the sample app code, Discovery and Journey used `RECONCILE_ONLY` for both sources and preserved the complete sampled technical records. [Initial paired run](reports/adaptive-onboarding/g07-petclinic-pair-windows.json) · [Approval-order defect](reports/adaptive-onboarding/g07-petclinic-pair-approval-order-windows.json) · [Paired rerun](reports/adaptive-onboarding/g07-petclinic-pair-angular-http-windows.json)
- Spring PetClinic Microservices at `81152fa10d1c2ba4ec5fdf2ede021a284b200726` published with nine explicitly approved technical modules and a full preflight inventory of 200 eligible files. After supporting the observed static Spring route forms and declarative gateway routes, all four sampled facts matched their source digests. The gateway result describes the declared load-balanced target and predicate. It supplies no resolved runtime topology. [Microservices results](reports/adaptive-onboarding/g07-microservices-windows.json)
- Full Stack FastAPI at `f8c6c147b12bb1c4d3253cc1b06f8b5ef81b10dd` initially failed preflight with `UNSAFE_PATH` on four tracked links into an excluded dependency directory. The reader now checks bounded Git link metadata and omits those links without following them. Escaping paths remain rejected. The first governed publication then matched two of five facts. The rerun matched all five and their evidence digests after adding evidence-bound static router composition, a declared settings default and Compose service declarations. Preflight inventoried 247 eligible files, counted four dependency links and reported no truncation. Conditional mounts and runtime settings overrides remain outside the proven static result. [FastAPI baseline](reports/adaptive-onboarding/g07-fastapi-baseline-windows.json) · [FastAPI rerun](reports/adaptive-onboarding/g07-fastapi-windows.json)

## Closing guided checks

Guided draft intake now links to one durable queue checkpoint once its whole-batch plan is ready. The ten-job failure/restart test verifies that the queue owns the completed checkpoints and that the session record retains only its reference. Prefix onboarding now binds authorized inventory to the approved rule and selected stable provider identity before source generation. In the guided CLI fixture, no queue plan existed before discovery and source approval. Equivalent two-source document and manifest inputs normalized to the same intent. The schema 1.0 migration fixture preserved a backup, evaluated stale source approval, verified technical identities and exercised rollback after a reviewed schema 1.1 change. Scoped objective tests exercised freshness, hidden data and rejection of another actor's or stale revision's cursor.

The required four public samples now have successful scoped evidence. Coverage remains partial, and no source program, deployment, or external model ran during public validation. The optional Online Boutique stress sample remains outside this evaluation. Final exact-candidate native comparison and the authorized enterprise smoke remain release gates.

## G08 local Windows verification

All four public reports were rerun from engine Python source digest `25e91d6a76e53732d7a483911f66cf3710f1e534043bd529f1adb21741b782ee`. The combined independent score was 22 of 22 sampled facts and bindings. The initial Microservices scorer compared the gateway dependency by artifact name alone. The rerun checks the canonical Maven group and artifact together.

On Windows x64, `python -B -m unittest discover -s tests/v5 -q` passed all 120 tests on Python 3.12.10 in 171.666 seconds and all 120 on Python 3.14.3 in 209.482 seconds. Both `native_gate.py record` runs produced identical fixed-input graph, traversal, warehouse and portability outputs. The Chrome explorer regression also passed on a newly generated fixture. The official portable Python 3.12.10 archive matched the release checksum and its executable had a valid Python Software Foundation signature. [Windows evidence](reports/adaptive-onboarding/g08-local-windows-evidence.json) · [Python release](https://www.python.org/downloads/release/python-31210/)

The working tree remains local on `feature/kge-v5-t14` at Git base `2b8ee3adc250e9196bd4d9b857e901e4139f2a60`. Formal G08 acceptance remains pending. Linux x64 and both macOS architectures need the same exact candidate in an authorized native run. F09/G-AT24 still needs approved enterprise access, read-only scopes, credentials, and mappings. The earlier gap-report re-audit follows the guided release gate as requested.

## Online Boutique unfamiliar-repository experiment

An isolated URL-and-objective run on the unchanged engine published the pinned public GoogleCloudPlatform sample after independent approval. KGE detected 7 of 12 source component directories as manifest-based candidates. The published graph had 36 concepts, 36 assertions and 9 evidence records, with no published service hierarchy, RPC operations or Kubernetes workloads. Independent source checks confirmed all seven sampled build, dependency and CI facts. The benchmark also reproduced unsupported checkout traversal and a blocked exact package objective. It used zero model calls and tokens. The report includes the complete CLI record, canonical graph, independent source score, separate remediation recommendations and a proposed Fineract/Mifos follow-up. G08 release disposition is unchanged. [Online Boutique report](reports/adaptive-onboarding/online-boutique/REPORT.md)

## Online Boutique explorer investigation

Recompiled the saved canonical graph and reproduced equivalent JSON and exported proof. The standalone root has zero hierarchy children and 34 direct engineering connections. The offline exporter carries 20 of those connections and loses the cursor, triggering a generic limit warning even though the 22-view export is within its global budget. Chrome reproduced the hash title, empty Contents, missing continuation and absence of a node-link surface. The synthetic browser control and 15 targeted regressions passed. The proposed correction starts with approved source-backed topology, then bounded projections and browser navigation. The actual Online Boutique service journey and full T14/F06/G05 visualization acceptance remain open. [Root-cause report](reports/adaptive-onboarding/online-boutique/EXPLORER-INVESTIGATION.md)

## AR01 evidence-backed technical structure

Guided ingestion can now discover and resolve evidence-backed structural candidates before generation. Registry review binds decisions to the authorized source snapshot. A registry change requires renewed source approval and a regenerated plan. The normal verified contribution and semantic publication workflow exposes approved Application and Module records with source evidence. The structure assessment preserves unsupported cases, incomplete topology and changed or missing proof. [Task specification and traceability](tasks/AR01-technical-structure-discovery.md)

The pinned Online Boutique replay began with a fresh workspace, URL and objective. KGE discovered 12 reviewable candidates and one unsupported candidate, published the approved `adservice` Application and Module, and returned both on authorized repository expansion. Four unique published evidence digests matched pinned Git blobs. The rejected and deferred candidates were excluded. Canonical counts increased from 36 to 38 concepts and from 36 to 39 relationships. Full RPC, inter-service and runtime topology remain unsupported. This finding leaves T14, F06, G05 explorer navigation and G08 release-gate disposition open. The work is local on `feature/kge-v5-t14` at base `2b8ee3adc250e9196bd4d9b857e901e4139f2a60`. [Benchmark report](reports/adaptive-onboarding/ar01/REPORT.md)

The Windows x64 baseline passed 120 tests before implementation. The final run passed all 125 tests with Python 3.14.3, including five new AR01 tests, and the existing synthetic headless Chrome smoke passed. An unchanged-source replay reused the approved contribution and staged the exact same graph revision. AR01 is ready for review. [Regression evidence](tasks/AR01-technical-structure-discovery.md#validation-evidence) · [Repeat evidence](reports/adaptive-onboarding/ar01/online-boutique/repeat-result.json)

## Explorer navigation follow-up

The explorer now displays a directed graph and separate bounded ownership, dependency, evidence and engineering sections from the existing authorized projection. The pinned Online Boutique export passed Chrome checks for repository-to-application-and-module navigation, evidence inspection, expanding and collapsing the application boundary, and local paging with a clearly scoped continuation notice. The CLI paged all 36 outgoing connections in two authorized requests. The synthetic control passed exact dependency, upstream, search, evidence and trace checks. Published Online Boutique interfaces and cross-service calls are still missing, and full T14/F06/G05 acceptance remains open. [Follow-up report](reports/adaptive-onboarding/explorer-followup/REPORT.md) · [Offline export](reports/adaptive-onboarding/explorer-followup/online-boutique.html)

The full Windows x64 suite passed all 128 tests under Python 3.14.3. Browser and CLI evidence is archived with the report. The changes remain local on `feature/kge-v5-t14`.

## AR02 acquisition requirements and resolution planning

Guided preflight now reports capability and structure gaps for explicit acquisition objectives inside the existing authorized plan. It reuses registered adapter metadata, AR01 scope and review state, F03 inspection metrics, and the G06 coverage intake handoff. The pinned Online Boutique replay explained the missing RPC interfaces and service calls using actual Protobuf and Go paths, current mechanism boundaries, and the reviewed component dispositions. The published revision stayed unchanged. Both existing Chrome checks passed on regenerated exports, with a byte-identical public snapshot. The Windows x64 baseline passed 128 tests and the final candidate passed 131. AR02 is ready for independent review. [Task and responsibility matrix](tasks/AR02-acquisition-resolution-planning.md) · [Checkpoint](reports/adaptive-onboarding/ar02/checkpoint.json) · [Public results](reports/adaptive-onboarding/ar02/online-boutique/result.json)

## AR02-R acquisition lifecycle completion

The existing guided lifecycle now proposes a digest-bound architecture objective profile, distinguishes objective readiness from operational readiness, and assesses scoped source evidence from the exact approved publication. The fresh governed fixture demonstrated planning, inspection, and verified positive API knowledge. The required deferred item kept the objective partial. Online Boutique remained partial and its publication was unchanged. Two final preflights each made 166 source reads across 128 paths. AR02-R retains source revalidation without a cache.

The isolated baseline passed all 131 tests and the final Windows x64 suite passed all 134 tests on Python 3.14.3. Both Chrome regression cases passed. AR02-R is ready for independent review. The original numbered R01–R11 text was unavailable, so the gap matrix maps reconstructed concerns pending reconciliation with that source. [Corrective task and traceability](tasks/AR02-R-acquisition-lifecycle-completion.md) · [Implementation checkpoint](reports/adaptive-onboarding/ar02-r/checkpoint.json)

## AR03-B modular knowledge mechanism foundation

B0 verified 60 requirements across ten separately approved repository scopes and made mixed-format gaps visible in objective readiness. B1 registered the existing declaration adapters and ordered repository correlators behind one trusted boundary. The exact before-and-after captures matched across 12 pinned controls, including extraction, evidence, coverage, published graph identity and authorized context. A synthetic extension verified registry integration, proof and coverage, and duplicate rejection.

The isolated Windows x64 baseline passed 134 tests. The final suite passed 138 on Python 3.14.3. The 64 focused tests and both Chrome controls passed. AR03-B is ready for independent review. New protocol semantics and ontology evolution remain separate. [Task, traceability and evidence](tasks/AR03-B-modular-knowledge-mechanisms.md) · [B0 checkpoint](reports/adaptive-onboarding/ar03-b/b0-checkpoint.json) · [Final checkpoint](reports/adaptive-onboarding/ar03-b/checkpoint.json)

## AR03-BR mechanism lifecycle and extensibility hardening

Reproduced a silent drop when a disabled correlator declared an observation kind as consumed. Bounded correlation now records unresolved observations and mechanism outcomes, supports explicitly declared dependencies, and keeps unsupported intermediates out of canonical publication. Guided preflight shows unverified prerequisites. Mechanism fingerprints guard reuse and refresh through the existing approval workflow.

The frozen Windows x64 baseline passed 138 tests. The final suite passed 141 and the focused regression passed five on Python 3.14.3. All 12 regenerated controls matched AR03-B for canonical knowledge, evidence, F03 coverage and graph revisions. Extraction audit metadata and its receipt IDs account for the differences. AR03-BR is ready for independent review. [Task and verification boundaries](tasks/AR03-BR-mechanism-lifecycle-hardening.md) · [Reproducible checkpoint](reports/adaptive-onboarding/ar03-br/checkpoint.json)

## AR03-S bounded acquisition and global contribution reconciliation

Guided preflight now assesses an entire reviewed repository scope through bounded, resumable units. Generation requires a whole-scope plan digest. The existing queue retains sealed repository contributions across restarts and retries. Global reconciliation and independent approval govern the unified publication.

The 50-repository fixture published byte-identical canonical graphs with batch sizes 16 and 9 and opposite job orders. It resolved two approved cross-batch bindings, retained three completed contributions across recovery, blocked stale and unauthorized plans, and kept unsupported knowledge visible after publication. Windows x64 passed the 141-test baseline and all 143 final tests on Python 3.14.3. All 12 regenerated AR03-BR controls were byte-identical. AR03-S is ready for independent review. [Task and traceability](tasks/AR03-S-bounded-acquisition.md) · [Scale fixture measurements](reports/adaptive-onboarding/ar03-s/enterprise-scale.json) · [Reproducible checkpoint](reports/adaptive-onboarding/ar03-s/checkpoint.json)

## AR03-C1 unified language-neutral observations

Extraction and model verification now retain bounded, snapshot-scoped observations under the existing receipts. Trusted source strategies can share occurrence IDs and evidence. Conflicting and unresolved observations remain addressable in the operational record, and semantic candidates still follow the existing verification and publication rules.

The Windows x64 baseline passed 143 tests and the final engine passed 148 on Python 3.14.3. All 12 archived controls preserved canonical results. Both 50-repository runs matched the AR03-S graph revision, approved bindings and recovery results. AR03-C1 is ready for independent review. [Contract and test traceability](tasks/AR03-C1-unified-observations.md) · [Vocabulary inventory](tasks/AR03-C1-observation-inventory.md) · [Reproducible checkpoint](reports/adaptive-onboarding/ar03-c1/checkpoint.json)

## AR03-C2-0 bounded observation processing

The AR03-C1 baseline passed 148 tests. The 260-observation reproduction showed the audit limit withholding four from correlation. C2-0 separates capture and working-set limits. The qualification exercised 127, 256, 260 and 1,000 declarations, over-budget deferral and a dependent callback using evidence from both source files. All 37 focused tests passed on Windows x64 with Python 3.14.3. [Stage contract](tasks/AR03-C2-0-observation-processing.md) · [Stage checkpoint](reports/adaptive-onboarding/ar03-c2/c2-0-checkpoint.json)

## AR03-C2-1 protocol-neutral semantic foundation

Ontology 1.1 adds independently reviewed named operations, schema associations and separate publish and subscribe relationships. Exact protocol and namespace bindings use approved provider mappings and evidence from both repositories. The synthetic publication fixture preserved HTTP identities and historical ontology 1.0 graphs, rejected ambiguous and unauthorized bindings, and invalidated a binding after its provider changed.

Windows x64 passed all 153 final tests on Python 3.14.3. All 12 compatibility controls and the two 50-repository qualification runs preserved the prior canonical results. C2 is ready for independent review. [Semantic contract and requirements](tasks/AR03-C2-1-semantic-foundation.md) · [Compatibility results](reports/adaptive-onboarding/ar03-c2/compatibility.json) · [Reproducible checkpoint](reports/adaptive-onboarding/ar03-c2/checkpoint.json)

## AR03-C3 independent technical and shared contract ownership

The registry and structural review can approve repository-owned modules without an application. Ontology 1.2 supports approved shared interface, schema and channel bindings. Each participating repository retains its own source evidence, and a verified symbol equivalence can reuse an existing legacy identifier.

All 154 final Windows x64 tests passed on Python 3.14.3. The shared-ownership fixture passed with different guided assessment batch sizes and opposite staging orders. All 12 archived controls were byte-identical to C2, the 50-repository runs preserved canonical results, and archived 1.0 and 1.1 fixture graphs recompiled identically. C3 is ready for independent review. [Ownership contract and traceability](tasks/AR03-C3-shared-ownership.md) · [Historical checks](reports/adaptive-onboarding/ar03-c3/historical-revisions.json) · [Reproducible checkpoint](reports/adaptive-onboarding/ar03-c3/checkpoint.json)

## AR04-V1-A trusted investigation

All 154 tests passed on the merged C3 baseline. V1-A adds bounded investigation through the authorized snapshot reader and exact replay beyond audit retention. The focused Windows suite passed 22 tests. Tests confirmed recovery of observation 260 and rejection of incompatible pins, changed observations, invalid arguments and revoked access. [Architecture extension points, tool contracts and test evidence](tasks/AR04-V1-adaptive-acquisition.md)

## AR04-V1-B bounded dynamic planning

The executor now resolves requirement-scoped strategies, validates full declarative plans before dispatch and checkpoints bounded investigation feedback. A scripted planner discovered an unfamiliar declaration and located its registration on a subsequent round. Sixteen focused Windows tests passed. [Strategy, limits and restart evidence](tasks/AR04-V1-adaptive-acquisition.md#v1-b-declarative-planning)

## AR04-V1-C independent semantic verification

Tool observations now feed the typed semantic review. The registered verifier reads pinned declarations and registration evidence independently and checks exact implementation locations. A lookalike with identical text at a different line remains insufficient. Twenty-one focused Windows tests passed. [Verification contract and evidence](tasks/AR04-V1-adaptive-acquisition.md#v1-c-independent-semantic-verification)

## AR04-V1-D guided adaptive acquisition

The adaptive mode uses reviewed intent, whole-batch preflight, the existing durable queue and separate publication approval. A two-repository scripted fixture completed recovery and publication, preserving both sides of its resolved binding. The ambiguous reference remained unresolved and the false implementation match stayed out of the graph. Sixteen focused Windows tests passed. Real-model qualification is open because no approved live provider was available. [Lifecycle and limitations](tasks/AR04-V1-adaptive-acquisition.md#v1-d-guided-execution-and-qualification) · [Measured fixture results](reports/adaptive-onboarding/ar04-v1/aster-benchmark.json)

All 170 final V5 tests passed on Windows x64. The 12 control captures and both 50-repository runs matched the C3 baseline. Both archived ontology revisions loaded and recompiled identically. [Final checkpoint](reports/adaptive-onboarding/ar04-v1/checkpoint.json) · [Compatibility results](reports/adaptive-onboarding/ar04-v1/compatibility.json)

## AR04-V1R independent source verification

Adaptive acquisition can use a separately authorized verification role to investigate ordinary pinned source without access to the acquisition model's candidates. The host employs deterministic declaration, scope, signature and binding checks before issuing semantic receipts. Scripted Protobuf and Forge runs each published ten independently specified static items through normal approval, with zero false positives or misses in the scored scope. Dynamic registration and runtime behavior remain unresolved. [Implementation, limits and traceability](tasks/AR04-V1R-adaptive-semantic-verification.md) · [Qualification measurements](reports/adaptive-onboarding/ar04-v1r/qualification.json)

All 170 baseline and 180 final tests passed on Windows x64. The 12 historical controls, both 50-repository runs and both archived ontology revision checks preserved prior results. Live-model qualification remains open pending an approved profile with source egress. [Reproducible checkpoint](reports/adaptive-onboarding/ar04-v1r/checkpoint.json)

## AR05-V2-A governed acquisition library

The V1R baseline passed all 180 tests. Capability and rule manifests now have immutable versions, scoped visibility and independent lifecycle decisions in host state. Approval and rule digests bind selection, and an inactive rule makes its capability ineligible to execute. Fifteen focused tests passed, including authority, tamper and compatibility checks. [Library contracts and checkpoint](tasks/AR05-V2-AB-acquisition-library.md#v2-a-library-contract)

## AR05-V2-B trusted declarative execution

Guided declarative acquisition selects approved capabilities against actual pinned source. Extraction and independently approved proof run through bounded source forms and the existing semantic ledger. The Protobuf unary and Anvil fixtures each published their independently specified static items through ordinary approval. A separate-process restart reused the same Anvil capability to publish an unrelated repository with isolated source evidence. The fixtures used zero model calls. [Interpreter, limitations and traceability](tasks/AR05-V2-AB-acquisition-library.md#v2-b-trusted-declarative-execution) · [Separate-process qualification](reports/adaptive-onboarding/ar05-v2-ab/process-restart.json)

The 46-test focused suite passed. The 12 historical captures, both 50-repository runs, the Aster V1 and V1R benchmark revisions and the archived ontology checks matched earlier results. Live-model qualification remains open. [Compatibility evidence](reports/adaptive-onboarding/ar05-v2-ab/compatibility.json)

All 191 final V5 tests passed on Windows x64 with Python 3.14.3. [Final checkpoint and reproduction commands](reports/adaptive-onboarding/ar05-v2-ab/checkpoint.json)

## BENCH-02 · Online Boutique blind acquisition

Deterministic and declarative mode published the same canonical graph from the pinned public checkout after normal registry, source and publication approvals. Both established 79 of 376 source-reference facts, including all 12 component hierarchies. Canonical interfaces, schemas, implementation bindings, service calls and flows remain absent. Declarative mode reported no approved capability. Combined and adaptive stopped at the missing live model adapter. The exact onboarding objective required reviewed administrative normalization for downstream qualification.

All 191 V5 regression tests passed on Windows x64. Both offline Chrome checks and both authorized pagination controls passed. The benchmark preserved the production source and disabled GitHub smoke workflow. [Benchmark report](reports/adaptive-onboarding/bench-02/REPORT.md) · [Evidence checkpoint](reports/adaptive-onboarding/bench-02/checkpoint.json)

## BENCH-02R and GATE-01 · Payment contract impact

Real-model adaptive acquisition remains blocked before investigation. The installed Ollama service was unreachable from the benchmark environment, and the production HTTPS adapter does not accept Ollama’s native HTTP transport and chat payload. The deterministic graph-only control retrieved payment structure and citations but returned no operation, schema, binding or semantic impact path. No source was read by the consuming agent. [Gate and integration report](reports/adaptive-onboarding/bench-02/gate-01/REPORT.md) · [Authorized query trace](reports/adaptive-onboarding/bench-02/gate-01/query-trace.json)

## INT-01 · Governed model provider integration

The existing HTTPS gateway remains the path for frontier-model qualification. The optional native Ollama adapter uses explicitly approved loopback transport, digest-pinned local models and the existing separate role and egress controls. Source-free role diagnostics passed against a controlled loopback fixture, and all 198 V5 regression tests passed on Windows. Real-model qualification remains blocked by the absence of an approved live profile. BENCH-02R and adaptive GATE-01 remain open. [Implementation and configuration](tasks/INT-01-governed-model-provider-integration.md) · [Checkpoint](reports/adaptive-onboarding/int-01/checkpoint.json)

## Architect review

BENCH-02 is accepted as the measured structural baseline. GATE-01 is accepted as a reproduced failing deterministic control. INT-01 is merged and remains blocked for source-bearing local qualification because a delayed model-listing check can allow chat dispatch after the engine deadline. The architecture review records the Developer acceptance criteria, live profile qualification sequence and remaining release evidence. [Architecture review and roadmap](ARCHITECT-REVIEW.md)

## Subsystem packages · first Developer checkpoint

The benchmark, orchestration and acquisition implementations were grouped at `f36d46c8378f37b7481bab8ed6c65cd7ef63ff2c`. Both import orders, existing CLI output, cross-version checkpoint recovery and byte-for-byte governed publication passed. On Windows, 266 of 267 V5 tests passed in the full invocation. The junction setup case passed separately on the candidate and baseline with temporary junction permission. All 20 comparator tests passed. Independent QE is pending. [Developer reproduction and evidence](reports/adaptive-onboarding/PACKAGE-BOUNDARIES.md)

## Subsystem packages · proof and providers

Nine proof and provider implementations were grouped at `a7403696cc23f9f90566d48e95e732e5e980902c`. Both legacy import orders, pending generation and verification exchanges, and governed graph byte parity passed. Across frozen Windows discovery selections, 268 of 269 V5 tests passed in the managed sandbox. The temporary junction case passed separately with fixture permission on both pins. The 88 targeted proof and provider tests and 20 comparator tests passed on both pins. Independent QE is pending. [Developer reproduction and evidence](reports/adaptive-onboarding/PACKAGE-BOUNDARIES-PROOF-PROVIDERS.md)

## Subsystem packages · graph and sources

Seventeen graph and source modules were grouped at `7836d9d21754038ba68b4ad357d431f1e0013fd7`. Both import orders, baseline registry, source approvals, guided checkpoints and pending exchange recovery passed. Both governed Online Boutique revisions, the graph-only result and generated explorer HTML matched byte for byte. Windows frozen discovery passed 271 of 272 tests in the sandbox, and the junction case passed separately with fixture permission on both pins. All 59 focused tests and 20 comparator tests passed on both pins. Independent QE is pending. [Developer reproduction and evidence](reports/adaptive-onboarding/PACKAGE-BOUNDARIES-GRAPH-SOURCES.md)

## GATE-01 · declared deployment impact

Frozen Developer candidate `3abc3d7e7c2c91df3b490e71fb0ca6f366375dc7` published the two declared Online Boutique build and image paths and the checkout-to-payment Kubernetes Service path through ordinary approval. The graph-only Charge and ChargeRequest traces used zero source reads. All 20 new-path citations rehashed and all six existing comparator facts matched. The exact candidate passed 62 focused engine and 20 comparator tests. Independent QE is pending. [Developer reproduction and results](reports/adaptive-onboarding/online-boutique/DEPLOYMENT-IMPACT.md)

### GATE-01 namespace correction

Developer pin `8a55af9bfea84254762d557edbc63c9bdad4a3f3` accounts for potential overlap between omitted and explicit namespaces. Both directions of the competing Service and pod cases passed, including preservation of valid partial facts. The frozen run passed 64 focused engine tests and 20 comparator tests. The governed deployment graph, graph-only result and rollback bytes reproduced the prior pin. Independent retest is pending. [Namespace correction evidence](reports/adaptive-onboarding/online-boutique/DEPLOYMENT-IMPACT-NAMESPACE.md)

## BENCH-02R · guided multi-scope readiness

On frozen engine `8a55af9bfea84254762d557edbc63c9bdad4a3f3`, the combined guided rehearsal consumed the two exchanges per role on the root API and deferred payment and checkout with `REPOSITORY_BUDGET_LIMIT`. It published the six root contract and schema comparator facts through ordinary review. The checkout-only first feedback also exceeded the packet limit by 407 bytes. The separate scripted comparison reproduced the full targeted governed payment trace with zero graph source reads, and all 20 comparator tests passed. Multi-scope live readiness is held pending contract review and independent replay. [Developer evidence and reproduction](reports/adaptive-onboarding/bench-02r/ONLINE-BOUTIQUE-MULTI-SCOPE-READINESS.md)

### Bounded offline qualification profile

Frozen candidate `fa2ceea44bba0aff35b2e18dd411668bdb7dd352` completed all 12 local scripted exchanges through guided checkpoints. After independent review and separate publication, it reproduced the accepted payment graph revision, six semantic matches and the handler, checkout and deployment paths with zero graph source reads. All 64 focused engine tests and 20 comparator tests passed. Live readiness remains held and independent QE is pending. [Developer evidence and reproduction](reports/adaptive-onboarding/bench-02r/ONLINE-BOUTIQUE-OFFLINE-QUALIFICATION.md)

### Pending reservation correction

Frozen correction `c5e41482603c68494a4f562a9513b4310926d027` denies retrieval and consumption when the offline pending reservation is missing or inconsistent. The unchanged QE probes preserved exact restart and stopped both damaged cases. The 12-exchange guided replay reproduced the prior graph, citations and accounting. All 67 focused engine and 20 comparator tests passed. Independent QE is pending and live readiness remains held. [Developer evidence and reproduction](reports/adaptive-onboarding/bench-02r/ONLINE-BOUTIQUE-PENDING-RESERVATION.md)

### Guided session identity correction

Frozen correction `d40de4ceca509d31228fb61a03c147ab1b33950b` binds the offline packet and reservation ledger to the owning guided session. The real guided transplant and synthetic retrieval and consumption controls denied the foreign checkpoint before disclosure or mutation. The same-session restart, earlier reservation controls and 12-exchange governed replay passed. All 68 focused engine and 20 comparator tests passed. Independent QE is pending and live readiness remains held. [Developer evidence and reproduction](reports/adaptive-onboarding/bench-02r/ONLINE-BOUTIQUE-GUIDED-SESSION-IDENTITY.md)

### Supervised three-route run proposal

The offline proposal preserves the accepted `offline:` boundary and specifies the separate live approval contract, ten pinned read extents, two independent role destinations, fixed accounting limits, stop conditions and graph-only benchmark checks. Developer rehashed all ten extents against the clean pinned source and cross-checked the reported wire maxima against the accepted replay. The live engine pin, actual destination IDs and exact UTC window remain open. The proposal is ready for independent QE review. [Developer proposal](reports/adaptive-onboarding/bench-02r/ONLINE-BOUTIQUE-SUPERVISED-THREE-ROUTE-PROPOSAL.md)

### Supervised candidate offline build

Frozen candidate `1cf083c51ebab855be2231a2c0e537317b325c88` exercised the exact approved run binding, 12 send-once claims and 12 trusted dummy reply receipts through the guided exchange. The candidate and accepted offline profile reproduced the same governed payment graph and six facts with zero graph source reads and zero provider dispatches. All 71 focused engine tests and 20 comparator tests passed. Independent QE is pending and live setup and dispatch remain held. [Developer evidence and reproduction](reports/adaptive-onboarding/bench-02r/ONLINE-BOUTIQUE-SUPERVISED-CANDIDATE.md)

### Supervised reply acceptance timing correction

Frozen correction `5147cbf446879fcb91f125cd993cdc8ee0ad7978` rechecks authority and both deadlines after trusted reply observation. Expiry and revocation preserved the reservation and claim with zero receipt writes or subsequent reads. Both 12-exchange offline replays reproduced the prior graph and ledger measurements. All 73 focused engine and 20 comparator tests passed. Independent QE is pending. [Developer evidence and reproduction](reports/adaptive-onboarding/bench-02r/ONLINE-BOUTIQUE-SUPERVISED-REPLY-TIMING.md)

## INT-01 · Ollama absolute deadline correction

Frozen correction `2e1347bcc7364e9f7a15ee526bbaaffaae908a36` carries the engine deadline into the Ollama role callback. Both roles made zero late POSTs after expired admission or late worker entry. Positive dispatch and the separately observed in-flight timeout passed, and all 45 focused engine tests passed. The approved 120-second independent local smoke and conditional source-bearing stage are with QE. [Developer evidence and reproduction](reports/adaptive-onboarding/int-01/OLLAMA-ABSOLUTE-DEADLINE.md)

### Ollama socket-send deadline correction

Frozen correction `a2a9b9a7fb181208921b8ec874836762ce5b8d6f` prevents late socket writes for both roles after a delayed connect. The intact and separately dispatched in-flight controls passed, as did all 46 focused engine tests. The capture-first helper preserved the synthetic outcome and telemetry when access-log parsing failed. Independent offline QE and retest preparation are pending. Renewed live and source-bearing work remain held. [Developer evidence and reproduction](reports/adaptive-onboarding/int-01/OLLAMA-SOCKET-SEND-DEADLINE.md)

### Ollama effective role budget and first read

Frozen correction `2138baf4665d88b010bb2986c84b5ffe1e5949f1` applies the opt-in two-call cap to both roles and advertises two then one even across checkpoint restart. The offline transport double completed both direct-read and final-submission sequences, and approved publication exposed the ten fabricated facts with both snapshot readers blocked. All 54 focused engine, 31 profile compatibility and 20 comparator tests passed. Independent QE and the separately authorized synthetic-only retest are pending. [Developer evidence and reproduction](reports/adaptive-onboarding/int-01/OLLAMA-ROLE-BUDGET-AND-FIRST-READ.md)

### Sock Shop engineering preflight

On frozen engine `2138baf4665d88b010bb2986c84b5ffe1e5949f1`, ordinary preflight passed source checks for all three clean public pins. The Node caller routed to model-assisted acquisition, the Spring adapter withheld the selected collection GET, and the Kubernetes declarations had no scoped acquisition mechanism. The legacy matcher passed an exact synthetic bind and six negative controls. The application proof proposal is ready for Architect review. [Developer proposal and offline replay](reports/adaptive-onboarding/int-01/SOCK-SHOP-ENGINEERING-PREFLIGHT.md)
