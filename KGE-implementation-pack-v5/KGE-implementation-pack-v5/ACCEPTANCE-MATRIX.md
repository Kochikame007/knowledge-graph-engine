# MVP acceptance matrix
All 25 scenarios mandatory at final release. Each row needs executable test(s), actual result, artifact/commit reference and reviewer sign-off. NOT RUN is not PASS. See TEST-PLAN for E01–15 and negative cases. Real GitHub smoke and public benchmark are separately tracked gates; no fabricated access.

| ID | Requirements | Tasks | Scenario | Expected outcome | Status |
|---|---|---|---|---|---|
| AT-01 | R01 R17 R21 R24 | T01 T05 | Empty registry onboarding interactive + headless missing input | Only missing fields requested; no writes on missing scope; context delta approved; deterministic fallback works | NOT RUN |
| AT-02 | R21 R08 | T01 T07 T09 | Two journeys | Both projections refer to canonical shared entities | NOT RUN |
| AT-03 | R21 R24 | T01 T02 | Multiple Discoveries | Approved membership only; unknown relevance explicit | NOT RUN |
| AT-04 | R22 R24 | T03 T04 T10 | Mock GitHub inventory + authorized smoke | Exact prefix, pagination/dedupe, ambiguity/exclusions; no read before scope approval; incomplete results marked | BLOCKED |
| AT-05 | R04 R05 R18 | T04 T05 T12 | Java fixture | F01–04 supported; no invented facts | NOT RUN |
| AT-06 | R18 R19 R20 | T04 T12 | TypeScript fixture | Expected route/handler shape; distinct provider ID | NOT RUN |
| AT-07 | R18 R19 R20 | T04 T12 | Python fixture | Expected route/handler shape; no core changes | NOT RUN |
| AT-08 | R18 R19 R20 | T04 T12 | Polyglot fixture | All supported modules detected; no mandatory controllers | NOT RUN |
| AT-09 | R04 | T04 T12 | POM and project/package JSON | F08 F10; declared vs resolved distinct | NOT RUN |
| AT-10 | R04 R05 | T04 T05 T12 | Properties and bindings | F07; dev override distinct, no unproven timeout usage | NOT RUN |
| AT-11 | R04 | T04 T12 | Workflow | F09; declared jobs/needs, no observed run; Helios unsupported absent sample | NOT RUN |
| AT-12 | R03 R05 R07 | T05 T06 T12 | Consumer first | External reference exists; no fabricated provider internals | NOT RUN |
| AT-13 | R02 R07 R23 | T06 T08 T12 | Provider later and reverse order | One provider API, original evidence preserved, semantic equivalence | NOT RUN |
| AT-14 | R02 R21 R23 | T06 T07 T08 T12 | Shared app in new journey | Reuse accepted matching repo; canonical entity count unchanged | NOT RUN |
| AT-15 | R03 R06 R14 | T03 T05 T06 T12 | Invalid candidate + adversarial source | Wrong relationship, fallback, test claim flagged or rejected; secret and path safety | NOT RUN |
| AT-16 | R09 R12 R24 | T08 T11 | Request change | Digest-bound KCP, trusted actor; no self-approval | NOT RUN |
| AT-17 | R09 R23 R24 | T08 T12 | Reject/tamper/fail or resume job | Active revision unchanged; no duplicate publication; stale base rejected | NOT RUN |
| AT-18 | R11 | T10 T12 | Change source | Evidence-linked affected knowledge stale, missing source unknown | NOT RUN |
| AT-19 | R11 R23 | T10 T12 | Refresh one repo / inventory | Unrelated contribution unchanged; absent repo not deleted | NOT RUN |
| AT-20 | R09 R11 | T08 T10 T12 | Rollback / interrupt publish | New audit revision, old content readable, freshness accurate | NOT RUN |
| AT-21 | R08 R15 | T07 T09 T14 | Expand nested graph | Canonical node once per view; summary replaced by precise edge; ownership clear | NOT RUN |
| AT-22 | R10 R15 | T09 T14 | Forward and reverse queries | Actual typed paths; cycles terminate; limits explicit | NOT RUN |
| AT-23 | R12 R15 | T11 T12 T14 | Bounded context + restricted graph | No leaks including counts; evidence, gaps and sufficiency; explorer uses same APIs | NOT RUN |
| AT-24 | R13 R20 R25 | T13 | Four native OS/CPU jobs | Actual runner architecture and equal deterministic canonical digests | NOT RUN |
| AT-25 | R06 R18 R19 | T04 T12 | Unsupported language / fake adapter | Honest coverage and new adapter without core modifications | NOT RUN |

## Execution evidence

The automated evidence below supports release review. Scenario rows retain their formal status until every condition is recorded and a reviewer signs off.

- AT-01–04 and AT-14 use onboarding, shared registry identities, fixture-backed inventory and source reuse tests. The real metadata smoke used one public GitHub page. [T01–T04 and T13 reports](PROGRESS.md)
- AT-05–13 and AT-15 use pinned engineering fixtures, source safety, independent role tests, reconciliation, compiler checks and the consumer/provider benchmark. The targeted fixture matched 11 of 11 expected facts. [T12 report](PROGRESS.md#t12-fixture-benchmark-checkpoint)
- AT-16–20 use proposal, queue, freshness and rollback tests. They cover stale bases, rejected changes, interrupted pointer replacement and publication-before-status recovery. [T08 report](PROGRESS.md#t08-publication-checkpoint) · [T10 report](PROGRESS.md#t10-freshness-checkpoint)
- AT-21–23 use compiled projections, bounded traversal, scoped context, export checks and the offline explorer browser smoke. [T09 report](PROGRESS.md#t09-traversal-checkpoint) · [T11 report](PROGRESS.md#t11-harness-context-checkpoint) · [T14 report](PROGRESS.md#t14-explorer-and-release-handoff)
- AT-24 and AT-25 use the four-runner digest comparison, portable fixtures and explicit adapter extension tests. [T13 report](PROGRESS.md#t13-native-release-gate)

### V5-F02 execution evidence

- **AT-15.** `test_agents.py` and `test_reconcile.py` exercised forged reviews, candidate and evidence tampering, foreign scope, receipt replay after a source change, self-verification, unsupported routes and test execution claims. A valid independent witness survived reopening the ledger. An attested deterministic refresh accepted a replacement route and retired the changed route. Existing `test_evidence.py` regressions covered pinned locators, secret filtering and egress policy.
- **AT-16 and AT-17.** `test_end_to_end.py` and `test_publication.py` covered digest-bound approval, no self-approval, rejection, stale base and publish recovery. The receipt-backed rollback test restored the earlier graph and audit. When the next approved proposal lost its receipt, publication failed and the active revision remained unchanged.
- **AT-12 and AT-13.** `test_end_to_end.py` confirmed the consumer remained unresolved until provider publication, both ingestion orders produced equal graphs, and sampled evidence matched pinned source. The harness resolved the approved path after provider publication.

The full V5 suite passed 93 tests on Windows x64 on Python 3.12.12 and 3.14.3. The roles in the end-to-end tests are offline fixtures. The scenario rows retain their formal status pending product-owner review. [F02 reproduction, fixture revision and limitations](PROGRESS.md#v5-f02-verification-integrity-and-evidence-binding)

### V5-F03 execution evidence

- **AT-05–08.** `test_extraction.py` exercised existing Java and polyglot fixtures, plus literal, constant and dynamic Express routes, and literal and unresolved FastAPI prefixes and mounts. Unsupported cases retain known facts and emit diagnostics.
- **AT-09–11.** The same suite covered minimal Maven coordinates, packaging and modules, and retained the existing Maven dependency, Nx, Spring properties and workflow regressions.
- **AT-15 and AT-25.** Extraction tests exercised malformed and empty files, unknown language with supported build and delivery inputs, custom adapters in disagreement, incomplete inventories, file budgets and selective inspection. The compiled graph rejects a completeness claim against a bounded coverage report.
- **AT-23.** `test_context.py`, `test_end_to_end.py` and the headless Chrome smoke verified authorized coverage, separate evidence requirements, and explorer rendering.

All 99 V5 tests passed on Windows x64 on Python 3.12.12 and 3.14.3. Scenario status is pending product-owner review. [F03 reproduction, fixture results and limitations](PROGRESS.md#v5-f03-honest-extraction-coverage)

### V5-F04 execution evidence

- **AT-05, AT-12, AT-15–17 and AT-23.** `test_end_to_end.py` drives the configured runtime with separate fixture roles through ingestion and refresh. It verifies deterministic operation without adapters, no downgrade after typed failures, approval separation, durable execution metadata, withheld unsupported candidates and successful authorized context. The separate local-model smoke withheld the invented route and matched evidence on the synthetic fixture. [F04 execution results and limits](PROGRESS.md#v5-f04-integrated-execution)

### V5-F01 execution evidence

- **AT-01–04, AT-12–14, AT-16–20 and AT-23.** Both CLI system tests passed on Windows x64 with Python 3.12.12 and 3.14.3. The tests used mocked GitHub metadata, separate credentials, approved Git snapshots, resumed jobs, rejected and stale proposals, refresh, rollback and scoped explorer output. [F01 execution results and limits](PROGRESS.md#v5-f01-command-line-workflow)

### V5-F05 execution evidence

- **AT-05–11, AT-15 and AT-23.** The full suite passed 106 tests on Windows x64 with Python 3.12.12 and 3.14.3. Engineering tests verified static declarations, scope and profile separation, shared package identities, meaningful source-backed edges, unsupported-format diagnostics and authorized retrieval. No runtime or effective dependency observation was claimed. [F05 execution results and limits](PROGRESS.md#v5-f05-engineering-knowledge-and-connections)

### V5-F06 execution evidence

- **AT-02–03, AT-13–14, AT-21–23 and AT-25.** The full Windows suite passed 107 tests with both Python versions. Extraction, compiler and explorer tests demonstrated scoped groups, unchanged API identity, shared projections, directional links, restricted output and original proof on expansion. Headless Chrome exercised controller search, inbound links, focus and evidence. [F06 execution results and limits](PROGRESS.md#v5-f06-hierarchical-navigation-and-explorer)

### V5-F07 execution evidence

- **AT-05–15, AT-18–23 and AT-25.** The warehouse fixture matched all 10 static facts, preserved evidence in both publication orders and passed four negative checks. Existing regression fixtures exercise combined roles, refresh, scopes and unsupported technologies. The targeted public reruns matched seven independently checked facts. Both local-model modes passed the independent grading checks on a single structured editing fixture. [F07 benchmark results and limits](PROGRESS.md#v5-f07-independent-benchmarks)

## Candidate scenario evidence

The candidate code SHA is `97e79628dd0e92a0debdf0def45cc297271dbc45`. The test paths below are relative to `tests/v5`. Product-owner sign-off is pending for each row. The formal status above is separate from the observed automated evidence below.

- **AT-01** `test_onboarding.py`, `test_agents.py`, `test_cli.py`. Missing headless input left the registry unwritten. Approved setup and deterministic fallback succeeded.
- **AT-02** `test_compiler.py`, `test_cli.py`. Multiple Journeys and Discoveries shared a canonical app code.
- **AT-03** `test_onboarding.py`, `test_compiler.py`. Participation followed approved membership. Unconfirmed app relevance was omitted.
- **AT-04** `test_onboarding.py`, `test_cli.py`, `public_benchmark.py --metadata-smoke`. Fixture coverage and the one-page public smoke ran. Enterprise scope and access block the complete scenario.
- **AT-05** `test_extraction.py`, `test_end_to_end.py`. The Spring fixture preserved its supported routes, call and fallback predicates. An invented route was withheld.
- **AT-06** `test_extraction.py`, `test_unfamiliar_benchmark.py`. Static TypeScript routes had a distinct provider. Dynamic paths yielded partial coverage.
- **AT-07** `test_extraction.py`, `test_cli.py`. Python routes and static mount prefixes were recognized. The unrelated FastAPI repository completed CLI ingestion.
- **AT-08** `test_extraction.py`, `native_gate.py`. Module ownership distinguished same-path providers. Portability fixtures include group-less libraries and infrastructure-only repositories.
- **AT-09** `test_extraction.py`. Maven coordinates, declared dependency ranges, Nx targets and build links were observed. Effective dependency versions remained unknown.
- **AT-10** `test_extraction.py`. Profile overrides remained distinct. Configuration edges required supported source bindings.
- **AT-11** `test_extraction.py`, `test_unfamiliar_benchmark.py`. Declared prerequisites and artifacts were linked. Workflow success and Helios behavior were absent from observed facts.
- **AT-12** `test_end_to_end.py`, `test_cli.py`, `test_unfamiliar_benchmark.py`. A consumer reference remained unresolved until the approved provider arrived.
- **AT-13** `test_end_to_end.py`, `test_unfamiliar_benchmark.py`. Both ingestion orders yielded equal graphs and retained original evidence.
- **AT-14** `test_cli.py`, `test_publication.py`. A membership-only update reused a pinned contribution.
- **AT-15** `test_agents.py`, `test_evidence.py`, `test_reconcile.py`. Fabricated or replayed verification was rejected. Unsupported execution claims and sensitive source were filtered.
- **AT-16** `test_publication.py`, `test_context.py`, `test_cli.py`. Intake granted no write authority. Publication required independent digest-bound approval.
- **AT-17** `test_publication.py`, `test_end_to_end.py`, `test_cli.py`. Stale, rejected and missing-receipt proposals could not change the active graph.
- **AT-18** `test_freshness.py`, `test_end_to_end.py`. Affected evidence was identified from the change and refreshed under an approved commit.
- **AT-19** `test_freshness.py`, `test_reconcile.py`. Selective refresh retained unrelated contributions and missing inventory did not retire repositories.
- **AT-20** `test_publication.py`, `test_freshness.py`, `test_cli.py`. Interrupted publication preserved the active pointer. Rollback rechecked receipts and wrote a separate audit entry.
- **AT-21** `test_compiler.py`, `test_extraction.py`, `explorer_browser_smoke.cjs`. Expanded groups showed exact proof. Controller search and focus worked in headless Chrome.
- **AT-22** `test_query.py`, `test_explorer.py`, `explorer_browser_smoke.cjs`. Direction, cycle handling and query limits were exercised. Incoming connections retained original assertions.
- **AT-23** `test_context.py`, `test_explorer.py`, `test_cli.py`. Evidence and coverage limits were surfaced. Restricted topology and records were omitted.
- **AT-24** `native_gate.py`. Windows x64, Linux x64, macOS ARM64 and macOS Intel each passed 108 tests using Python 3.12.10. The comparison job and local recheck matched graph, context and portability digests on the exact candidate. [Native run](https://github.com/Kochikame007/knowledge-graph-engine/actions/runs/45949038942) · [Archived digest records](fixtures/remediation/native-45949038942.json)
- **AT-25** `test_extraction.py`, `test_unfamiliar_benchmark.py`. Unsupported inputs produced coverage gaps. Fixture adapters extended the parser interface without graph changes.

## Guided lifecycle evidence update

- **G-AT01/03/05/08/15/16 and AT01/08/14/21/22.** Guided and explicit CLI fixtures exercise standalone publication, separate technical identities for equal routes, Journey and Discovery projections, approved attachment and removal, and membership-only reuse. Full parity for registry inputs from free-form documents and provider identity aliases remains open.
- **G-AT02/04/09/10/11 and AT04/15/17–19.** Labeled document intake and a structured manifest normalized to the same intent. Guided prefix selection reused stable provider metadata and required a separate approved source pin before readiness. Missing source approval, denied verifier egress on the second repository and changed authorization blocked generation. The combined-mode spy recorded zero invocations. Unchanged sealed contributions were reused.
- **G-AT12/13/14 and AT15–17/20.** A controlled failure at the fourth of ten repository jobs preserves the first three checkpoints. A restarted process retries only the pending job. A cancellation injected during staging discards late completion and leaves the accepted history unchanged. Existing verification tests reject forged or unrelated evidence. A live external model cancellation was not exercised.
- **G-AT07/17/18/19 and AT12/13/20/22/23.** Evidence-bound standalone provider mapping and fixed-input equivalence have fixture evidence. Objective retrieval and access denial have standalone CLI evidence. Tests exercised stale evidence and cursor binding to actor, scope, visibility and revision. An isolated schema 1.0 registry backup, schema 1.1 migration and rollback preserved stable identities. A production registry migration remains unverified.
- **G-AT20 and AT05/09/10/15.** Full pinned PetClinic REST ingestion initially matched two of eight independent facts. The OpenAPI remediation rerun matched all eight, all eight evidence digests and both declared relationships. The objective returned bounded partial context with source evidence. See the [initial results](reports/adaptive-onboarding/g07-petclinic-rest-windows.json) and [remediation rerun](reports/adaptive-onboarding/g07-petclinic-rest-openapi-windows.json).
- **G-AT21/22 and AT06–08/12/13/25.** The pinned Angular pair matched five calls and their approved links in both publication orders, with zero prior bindings and no technical identity changes during membership-only reconciliation. The full Microservices and FastAPI reruns matched four of four and five of five sampled facts and their source digests. Unmeasured and unsupported patterns remain visible as partial coverage. [Paired result](reports/adaptive-onboarding/g07-petclinic-pair-angular-http-windows.json) · [Microservices](reports/adaptive-onboarding/g07-microservices-windows.json) · [FastAPI](reports/adaptive-onboarding/g07-fastapi-windows.json)
- **G-AT23/24 and AT24.** The guided working tree passed 120 tests on each of Python 3.12.10 and 3.14.3 on Windows x64 with equal fixed-input fixture outputs. The exact candidate still needs the final four-platform comparison and authorized enterprise smoke. The earlier 108-test four-platform result is historical evidence. [Local Windows evidence](reports/adaptive-onboarding/g08-local-windows-evidence.json)

## AR01 execution evidence

- **AR01-R01–R10.** All 125 tests passed on Windows x64 with Python 3.14.3. Five focused regressions exercised source and registry approval, repeat ingestion planning, incomplete and conflicting evidence, and safe identity resolution. The public benchmark independently confirmed the evidence-backed `adservice` Application and Module and the three scoped hierarchy links. A repeated ingestion staged the identical graph revision using the accepted contribution. This adds technical structure evidence for guided lifecycle and projection workflows. Full visualization and release acceptance still require their own scenario evidence. [Traceability and regressions](tasks/AR01-technical-structure-discovery.md) · [Public evidence](reports/adaptive-onboarding/ar01/REPORT.md)

Formal acceptance remains open.

## Explorer navigation follow-up

The original Online Boutique investigation reproduced the missing canonical hierarchy, node-link view and bounded continuation. [Original browser evidence and proposed cases](reports/adaptive-onboarding/online-boutique/EXPLORER-INVESTIGATION.md)

- **T14, F06 and G-AT16 explorer follow-up.** Headless Chrome verified the approved Online Boutique ownership projection and evidence on the existing public revision. Signed CLI continuation recovered the complete authorized outgoing set across two pages. A synthetic consumer/provider control exercised both graph directions and summary-to-exact replacement. Real Online Boutique RPC/interface navigation and evidence-backed cross-service navigation remain open. [Explorer evidence and limitations](reports/adaptive-onboarding/explorer-followup/REPORT.md)

## AR04-V1 execution evidence

- **Stages A and B.** Focused tests recovered observation 260 beyond the retained audit, rejected unauthorized paths and invalid actions, and demonstrated bounded replanning from a declaration to its registration. [Tool and planner evidence](tasks/AR04-V1-adaptive-acquisition.md#v1-a-investigation-contract)
- **Stage C and AT-15–17.** The independent verifier accepted the exact registered occurrence, withheld an identical-looking unregistered occurrence and rejected fabricated and stale evidence. Model output cannot select or act as the verifier. [Verification evidence](tasks/AR04-V1-adaptive-acquisition.md#v1-c-independent-semantic-verification)
- **Stage D and G-AT10–14.** The scripted two-repository fixture exercised whole-batch preflight, durable adaptive restart, stale-plan rejection, an exact cross-repository binding with evidence from both sides, withheld ambiguity, independent approval and historical revision reads. The underlying real-model and fresh native-platform qualifications remain open. [Test traceability](tasks/AR04-V1-adaptive-acquisition.md#requirement-to-test-traceability) · [Scripted benchmark](reports/adaptive-onboarding/ar04-v1/aster-benchmark.json)
- **Regression evidence.** All 170 V5 tests passed on Windows x64 with Python 3.14.3. Twelve compatibility captures and both 50-repository runs matched the prior C3 results. [Commands and results](reports/adaptive-onboarding/ar04-v1/checkpoint.json)

## AR04-V1R execution evidence

- **R01–R06.** A separate verification role independently reads authorized source using restricted tools. Deterministic controls reject fabricated citations, duplicate interface identities, missing definitions, unsupported assertions and false implementation matches. The existing V1 registration verifier passed its regression controls. The guided queue recovered a verifier interruption and rejected changed pins, role versions and egress. [Proof and negative-test traceability](tasks/AR04-V1R-adaptive-semantic-verification.md#requirement-and-negative-test-traceability)
- **R07–R09.** The scripted Protobuf and Forge cases each published ten independently specified static items with zero false positives or misses in that scope. Publication required separate approval. Live-model qualification remains open pending an approved model profile and source egress. [Qualification artifacts](reports/adaptive-onboarding/ar04-v1r/qualification.json)
- **Regression evidence.** All 180 final V5 tests passed on Windows x64 with Python 3.14.3. The 12 historical captures and both 50-repository runs matched V1. [Reproducible checkpoint](reports/adaptive-onboarding/ar04-v1r/checkpoint.json)

## AR05-V2-A/B execution evidence

- **V2-A.** Focused tests exercise immutable records, independent authorization, scoped visibility and execution, tamper detection, incompatible and inactive capabilities and historical reads. [Library contract and tests](tasks/AR05-V2-AB-acquisition-library.md#v2-a-library-contract)
- **V2-B.** The Protobuf and Anvil fixtures demonstrate bounded extraction and separately approved proof over current source. The independent proof withheld unsupported and ambiguous content. Existing approval was required for publication. Two separate Python processes reused the same Anvil version in unrelated repositories while retaining isolated evidence and historical revisions. [Qualification](reports/adaptive-onboarding/ar05-v2-ab/qualification.json) · [Separate-process evidence](reports/adaptive-onboarding/ar05-v2-ab/process-restart.json)
- **Regression evidence.** All 191 final V5 tests passed on Windows x64. The V1, V1R, 12 historical capture and 50-repository comparison controls preserved the earlier canonical results. [Reproducible checkpoint](reports/adaptive-onboarding/ar05-v2-ab/checkpoint.json)
