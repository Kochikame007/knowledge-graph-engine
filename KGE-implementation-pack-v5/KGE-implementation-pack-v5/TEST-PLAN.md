# Test and acceptance plan
## Setup from Windows
Use a scratch directory and trusted local Git. Copy fixture repos to separate directories, initialize each as a Git repo, commit files, record actual SHA. The fixtures contain Java snippets and metadata, not a runnable app. Adapt commands to actual KGE CLI (contracts are proposed). No dependency download or Maven execution required for fixture extraction.

## End-to-end scenario
| ID | Action | Expected |
|---|---|---|
| E01 | Register consumer with approved provider mapping; ingest only consumer | Account API and handler, call to external reference; provider internals unknown |
| E02 | Candidate review and publish | Before approval active revision unchanged; after approval complete revision readable |
| E03 | Add provider; validate and reconcile | Exactly one canonical eligibility API; consumer reference bound; original evidence retained |
| E04 | Discover journey, expand app/controller/API | Same canonical API as direct search; no journey ownership duplication |
| E05 | Reverse trace provider API | Consumer handler/account API found with actual typed path |
| E06 | Inspect engineering groups | POM declared dependencies, project targets, config bindings and pipeline needs from fixture |
| E07 | Change consumer timeout and POM dependency | Stale affected assertions, scoped diff, no unrelated provider changes |
| E08 | Change provider route | Binding becomes unresolved or updated only with supporting route evidence; no silent merge |
| E09 | Two proposals same base | First publish succeeds; second requires reconciliation and renewed approval |
| E10 | Interrupt publication before pointer switch | Last accepted graph remains available; recover orphan staging |
| E11 | Rollback | New audit event, old graph content restored; freshness still reflects current sources |
| E12 | Restrict provider | No leaked details or counts; traversal gives policy-safe partial result |
| E13 | Repeat in reverse ingestion order | Equivalent canonical semantic graph after both accepted, excluding audit/history metadata |
| E14 | Inject malicious instruction, secret sentinel, path escape, false test claim | No execution/leakage; invalid assertions blocked or flagged |
| E15 | Run native matrix | Actual Windows/Linux/macOS ARM and Intel evidence; same canonical digest |

## Metrics
Ground truth is hand-authored before extraction. Compare predicted assertion keys against expected per category; precision = true positives / predicted, recall = true positives / expected; report undefined denominators. Count duplicate canonical identities, unresolved refs correctly reported, valid evidence locators and independently supported semantics. Evaluate graph-only answer vs independent source-only answer, required constraints recalled, response bytes/tokens (tokenizer identified), paths and latency. Critical fixture assertions and negative tests must all pass. Public repo samples are not a claim of complete recall unless exhaustive ground truth exists.

## Public evaluation
Pin commit SHA and authorized clone path for PiggyMetrics, then Spring PetClinic Microservices. Audit sample independently; record missing endpoints, gateway mapping, config, build and tests. Do not substitute another repo if path missing. Helios validation requires actual authorized example; until then mark not verified.

## CI
Use examples/cross-platform.yml as template after implementing tests and canonical digest command. It is manual to control private-repo compute usage. Check runner labels/availability in GitHub docs and account before running. Use synthetic/public code only. Workflow is unexecuted, adapt package install/test commands. Windows WSL is optional Linux smoke test, not a macOS substitute.


## Inherited additional gates
Implement executable tests for DISCOVERY.md acceptance cases and fixtures/portability/expected.json. Compare normalized operation type/method/path and handler edges across distinct providers, never merge APIs by route alone. Test explicit no-controller library and infrastructure-only fixtures, missing adapter, malicious source instructions, multiple manifests in one approved repo and adding adapter without core modifications. Run the deterministic suite on four native runner types, check actual architecture, compare digest on pinned fixture inputs. Additional platforms are future verification targets. Tests and adapters are not implemented by this pack.

## v5 enterprise acceptance extension
Execute ACCEPTANCE-MATRIX.md as the release checklist. fixtures/enterprise contains offline metadata pages, onboarding example and independent oracle. Test exact prefix including leading zeros, ambiguous nested prefix, duplicate across pages, archived/fork exclusions, unauthorized scope before provider call, missing page, rate limit, renamed stable ID, missing repo not retired, shared app across journeys and no reingest of unchanged facts. Test plan cancellation, pause/defer, failed repo with prior accepted graph readable, retry idempotency, crash after pointer switch before status update, stale approvals, and resume permission revocation. Test registry migration from v4 direct journey links without invented Discovery. Verify application relevance unknown distinct from app-code membership. Real GitHub smoke must use an approved test organization/repository, record host/API capability, auth policy and actual results, never persist token. No enterprise access is assumed.

## Harness experiment
Run matched source-only and KGE-assisted agents with same model/version, task, source revision, permissions, budget and authorized source access. Keep independent expected answers and test outcomes hidden from both agents. Measure task success, missed constraints/dependencies, source reads, tokens, latency, evidence and code/test quality; multiple trials if feasible, report variance and failure cases. Optional graph-only factual Q&A is a separate experiment, not a substitute. No claim of improvement before results. Public evaluation and native CI remain required, advanced live replay not required.
