# Progress tracker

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
