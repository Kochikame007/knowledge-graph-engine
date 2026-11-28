# Acceptance and real-world validation
New cases supplement AT01–AT25; none currently passed by virtue of this document. Preserve prior evidence and rerun impacted cases; final candidate full regression. Results must distinguish reported vs reproduced vs blocked. Existing 108 tests reported at 97e7962 are baseline, not a fixed count requirement.

| Case | Given / when / expected | Trace |
|---|---|---|
| G-AT01 | Empty workspace + one approved Git URL, guided answers only missing mandatory fields; no app-code request; actual publication after approval | G-R01/03/04, AT01 |
| G-AT02 | Markdown with mappings and profile ref; parse provenance, missing prefix/profile targeted; no secret or invented fields; structured manifest equivalent | G-R02/03, AT01–04 |
| G-AT03 | Headless missing required field or unauthorized doc; typed blocked response, no stdin/queue/source/model call | G-R03/06/07, AT01/15 |
| G-AT04 | Prefix inventory with pagination, similar code, forks, archives, ambiguous membership; exact candidates, exclusions and incomplete coverage; no content acquisition preapproval | G-R07/08, AT04 |
| G-AT05 | Two unrelated unassigned repos with same module/API path; distinct identities, no shared null owner | G-R04/05/12, AT08/13 |
| G-AT06 | Standalone monorepo + library/infra without controllers; discover distinct modules, no fake hierarchy | G-R04/13, AT08/21/25 |
| G-AT07 | Add provider after consumer; unresolved reference until approved mapping/evidence; reverse order equal fixed-input graph | G-R11/12, AT12/13 |
| G-AT08 | Attach standalone repo to app code, then Discovery/journey, reuse across another journey, detach association; technical IDs/evidence stable, no model/source reanalysis solely for membership | G-R05/11/18, AT02/03/14 |
| G-AT09 | Existing unchanged repo at valid fingerprint; reuse; changed commit/adapter/policy/evidence triggers scoped revalidation | G-R08/11, AT18/19 |
| G-AT10 | Requested multi-repo batch missing content permission, pinned commit or combined verifier; final readiness blocked; generation spy zero calls | G-R06/07, AT15/17 |
| G-AT11 | Revoke authorization/change scope/base/commit/plan after ready; resume rechecks and invalidates affected approvals; old graph unchanged | G-R07/09, AT17/19 |
| G-AT12 | Fail job 4 of 10, restart process; retain valid staged outputs, block requested full publication, retry or approve narrowed scope; no repeated valid jobs | G-R09/11, AT19/20 |
| G-AT13 | Cancel during model call, late response and duplicate resume; no unauthorized state transition or publication | G-R09/10, AT17/20 |
| G-AT14 | Forged receipt, changed assertion, unrelated evidence, prompt injection, secret canary; rejected/withheld, no leakage or accepted pointer change | G-R02/07/10, AT15–17 |
| G-AT15 | Guided/direct manifest produce equivalent normalized approved scope and fixed-input graph; existing explicit CLI remains functional | G-R01/03/18, AT01/24 |
| G-AT16 | Standalone explorer and app-code/journey views of same graph; evidence and reverse links, no duplicate authoritative records or unauthorized topology | G-R13, AT21/22 |
| G-AT17 | Objective without seeds retrieves relevant authorized paths from repo scope; ambiguous objective prompts/returns choices; denied graph data never reaches model | G-R14, AT22/23 |
| G-AT18 | Budget exhaustion, stale evidence and unsupported constructs return partial/expand/blocked with reasons; continuation actor/revision bound | G-R14, AT23/25 |
| G-AT19 | Old approved workspace migration with backup; ID mapping and content comparison; rollback restores usable prior revision; no widened permissions | G-R18, AT14/20 |
| G-AT20 | Complete PetClinic REST ingestion via normal interface and independent sample scoring, no manually seeded facts | G-R15, AT05/09/10/15 |
| G-AT21 | Add compatible pinned Angular revision, score frontend-to-backend links and unresolved refs; reverse order fixed outputs | G-R12/15, AT06/12/13 |
| G-AT22 | Public monorepo and non-Java polyglot examples; honest unsupported reporting | G-R15, AT07/08/25 |
| G-AT23 | Final same candidate native Windows x64/Linux x64/macOS ARM64/Intel, full tests and canonical digest comparison | G-R16, AT24 |
| G-AT24 | Real approved enterprise host/org/scopes/profile/mappings; authorized read-only smoke and optional Helios authorized sample | G-R17, AT04/11/25 |

## Public validation runbook
Use isolated workspace and full clean pinned repos (not selected controller/POM inputs). Candidate URLs from prior discussion; verify availability, license and compatibility before cloning. No automatic remote writes or source execution. Record source SHA, origin, license, KGE SHA/tree state, config redacted, model settings, inventory counts, stage logs, exact commands, approval records, graphs/projections and independent reference facts. Keep model access local or explicitly approved. Stop on first gate failure, record defect rather than manually repairing generated graph. Test-only fixtures are not production inputs.

1. `https://github.com/spring-petclinic/spring-petclinic-rest` — standalone, Java/Maven, operations, handlers, config, tests. Review source-backed facts from representative controllers, services, build and tests independently before scoring. Test objective: affected operations and tests if owner data changes.
2. `https://github.com/spring-petclinic/spring-petclinic-angular` — verify compatible pinned backend/frontend contracts; incremental ingestion then reverse order with equivalent fixed extraction inputs. Angular support may be partial; record missing routes/HTTP calls rather than claim success. Attach approved fictional app code and journey mapping after technical ingestion, compare IDs and source/model calls.
3. `https://github.com/spring-petclinic/spring-petclinic-microservices` — multi-module, gateway, services, declared/effective distinctions. Do not assume repo equals application.
4. `https://github.com/fastapi/full-stack-fastapi-template` — Python/React/TypeScript; router mounting and deployment declarations, unsupported patterns.
5. `https://github.com/GoogleCloudPlatform/microservices-demo` — optional stress test after earlier gates; gRPC, Kubernetes, polyglot. Unsupported technologies not automatic failure if honestly reported. Do not demand universal parser coverage in V5.

## Scoring
Independent expected facts must be authored from pinned source without using generated graph as ground truth. Predeclare scope and fact classes, expected positives and negatives, evidence locators, supported constructs. Count TP, FP, FN, precision TP/(TP+FP), recall TP/(TP+FN), evidence correctness; undefined denominator = N/A. Repository-wide completeness unknown unless measured. Critical planted unsupported assertions and unauthorized actions must all be rejected; no fabricated source-verified facts, no duplicate canonical identities in scored set. Existing V5 critical-fixture acceptance applies. For public samples report every missing/incorrect fact and severity; owner reviews before broad acceptance; do not invent arbitrary performance thresholds. Compare source-only vs graph-assisted task under same model/task/source/budget; multiple representative trials if feasible; record input/output tokens, source reads/bytes, correctness, wall time/cold load and context bytes, avoid generalizing from one run. Track ingestion reuse/refresh counts, model calls and timing, identity diffs. Archive raw evidence and reproducible steps.

## Release gates
Standalone/product gate requires G-AT01–23 as applicable to agreed supported scope, with optional stress scope explicitly documented and owner sign-off; tests and artifacts not claims. Public repository validation cannot close actual enterprise gate G-AT24/F09. Prior progress reports 108 native tests, warehouse 10/10, four negative checks, seven evidence checks, one live trial per mode and selected public samples; reuse as historical evidence, not final candidate verification. Helios remains unsupported without authorized specification. No release tag/push without owner instruction.
