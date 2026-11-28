# v5 release checklist
All unchecked until observed. No production readiness claim solely from passing synthetic fixtures.

- [ ] T01–T14 accepted with review evidence and requirement traceability.
- [ ] AT01–25 pass; critical F01–11 and negative assertions pass, enterprise and portability fixture oracles pass.
- [x] Actual local-model generation and independent source-first verification smoke ran on authorized synthetic source. The T14 report records the provider, model version, policy, evidence and observed failure mode.
- [x] Approved one-page public GitHub metadata smoke and exact source scope checks on synthetic fixture repositories. Enterprise GitHub permissions remain unverified.
- [x] Pinned PiggyMetrics and PetClinic sample independently checked. Polyglot extraction was exercised with the synthetic fixture. See the T13 handoff for scope and gaps.
- [x] Four native runners passed all 108 tests and produced matching graph, context and portability digests on candidate `97e7962`. [Native run 45949038942](https://github.com/Kochikame007/knowledge-graph-engine/actions/runs/45949038942)
- [ ] No duplicate API, invented internals, unauthorized write, source escape or secret leakage in controlled tests; actual OS/process security boundary documented.
- [x] Approval, rejection, retry, crash recovery, stale base, refresh and rollback exercised with controlled fixtures.
- [x] Basic read-only nested explorer uses engine projections. Offline browser and export tests are recorded in the T14 handoff.
- [x] Offline harness and source-only comparison results recorded in the T12 handoff. Real model assessment is tracked separately.
- [x] Supported adapter subsets and coverage gaps documented. Helios remains unsupported without authorized definitions. [Extraction contract](CONTRACTS.md#extraction-coverage)
- [ ] Current knowledge folder structure preserved; migration round-trip checked; OKF compatibility claims verified or explicitly unverified.
- [x] The deterministic workflow uses Git and file-based storage, without mandatory hosted infrastructure or a database.
- [ ] User accepts release evidence and approves post-MVP backlog separately.

Record actual test environment, commands, commit, dates, artifacts and blockers. Distinguish fixture-verified, public-repo sampled, enterprise-verified and unsupported. Any required gate blocked means v5 incomplete for that scope; continue unrelated implementation only when safe.

Review the [task handoffs](PROGRESS.md) and [acceptance matrix](ACCEPTANCE-MATRIX.md) together. The feature branches contain the implementation and recorded test evidence. Release acceptance is a separate user review.

## Release candidate disposition

- [x] CLI setup, scope approval, ingestion, publication, refresh and rollback exercised through separate authenticated processes.
- [x] Static coverage, capability limits, evidence binding and local host trust boundary recorded in [CONTRACTS.md](CONTRACTS.md).
- [x] Browser smoke, independent warehouse benchmark and targeted public repository results recorded. These are offline and sampled public results.
- [x] Existing knowledge layout exercised by the regression tests. OKF compatibility remains unverified.
- [ ] Authorized enterprise smoke. The host, organization, approved source scopes and associations are pending.
- [x] Matched live-model fixture edit and independent role smoke ran on the release candidate with cloud disabled. The proof covers a bounded synthetic task. [Live edit report](fixtures/remediation/warehouse-live-windows.json) · [Role smoke](fixtures/remediation/model-smoke-windows.json)
- [ ] Product-owner decision on formal scenarios and release. Candidate code is available on the feature branch.

## Guided lifecycle release gate

- [x] A full clean pinned public PetClinic REST checkout completed guided deterministic intake, preflight, independent approval and publication in an isolated workspace.
- [x] The pinned standalone PetClinic REST remediation rerun matched eight of eight independently checked facts, all evidence digests and both declared relationships. Repository-wide coverage remains partial.
- [x] The four required public samples completed scoped Windows validation. Angular matched five approved links in both publication orders. Microservices and FastAPI matched four and five sampled facts respectively. Unsupported patterns remain documented.
- [x] Local Windows x64 verification passed 120 tests on each of Python 3.12.10 and 3.14.3, with matching fixed-input fixture outputs and a passing Chrome explorer regression. [Evidence](reports/adaptive-onboarding/g08-local-windows-evidence.json)
- [ ] Final native portability on the guided candidate. The archived four-platform result applies to the earlier remediation commit.
- [ ] Real enterprise smoke. Approved host, organization, source scopes, credential profile, prefix rule and Journey/Discovery mappings remain required.
- [ ] Formal product-owner acceptance and release authorization.

[Guided runbook](reports/adaptive-onboarding/GUIDED-RUNBOOK.md) · [Public validation results](reports/adaptive-onboarding/g07-petclinic-rest-windows.json) · [Progress](PROGRESS.md)
