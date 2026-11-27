# v5 release checklist
All unchecked until observed. No production readiness claim solely from passing synthetic fixtures.

- [ ] T01–T14 accepted with review evidence and requirement traceability.
- [ ] AT01–25 pass; critical F01–11 and negative assertions pass, enterprise and portability fixture oracles pass.
- [x] Actual local-model generation and independent source-first verification smoke ran on authorized synthetic source. The T14 report records the provider, model version, policy, evidence and observed failure mode.
- [x] Approved one-page public GitHub metadata smoke and exact source scope checks on synthetic fixture repositories. Enterprise GitHub permissions remain unverified.
- [x] Pinned PiggyMetrics and PetClinic sample independently checked. Polyglot extraction was exercised with the synthetic fixture. See the T13 handoff for scope and gaps.
- [x] Windows x64, Linux x64, macOS ARM64 and macOS Intel produced identical graph and portability fixture digests.
- [ ] No duplicate API, invented internals, unauthorized write, source escape or secret leakage in controlled tests; actual OS/process security boundary documented.
- [x] Approval, rejection, retry, crash recovery, stale base, refresh and rollback exercised with controlled fixtures.
- [x] Basic read-only nested explorer uses engine projections. Offline browser and export tests are recorded in the T14 handoff.
- [x] Offline harness and source-only comparison results recorded in the T12 handoff. Real model assessment is tracked separately.
- [ ] Supported technology/adapter matrix and known coverage gaps published; Helios remains unsupported/not verified without authorized definitions.
- [ ] Current knowledge folder structure preserved; migration round-trip checked; OKF compatibility claims verified or explicitly unverified.
- [ ] No vector/graph DB, embeddings, distributed federation, autonomous deployment or mandatory hosted infrastructure introduced.
- [ ] User accepts release evidence and approves post-MVP backlog separately.

Record actual test environment, commands, commit, dates, artifacts and blockers. Distinguish fixture-verified, public-repo sampled, enterprise-verified and unsupported. Any required gate blocked means v5 incomplete for that scope; continue unrelated implementation only when safe.

Review the [task handoffs](PROGRESS.md) and [acceptance matrix](ACCEPTANCE-MATRIX.md) together. The feature branches contain the implementation and recorded test evidence. Release acceptance is a separate user review.
