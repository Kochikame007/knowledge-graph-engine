# v5 release checklist
All unchecked until observed. No production readiness claim solely from passing synthetic fixtures.

- [ ] T01–T14 accepted with review evidence and requirement traceability.
- [ ] AT01–25 pass; critical F01–11 and negative assertions pass, enterprise and portability fixture oracles pass.
- [ ] Actual model-backed generation and independent verification smoke run on authorized synthetic source; fake agents alone insufficient. Record provider/model/version, policy, evidence and limitations. No need to run LLM on all native CI jobs.
- [ ] Approved GitHub metadata smoke test; source scope tested on authorized fixture repository. If inaccessible, mark remote discovery unverified and release incomplete for that feature.
- [ ] Pinned public repo evaluation (PiggyMetrics and PetClinic; one approved polyglot sample if available) with independently inspected ground truth and reported gaps.
- [ ] Windows x64, Linux x64, macOS ARM64 and Intel actual test results and identical canonical graph digest for deterministic fixtures. Other platforms unverified.
- [ ] No duplicate API, invented internals, unauthorized write, source escape or secret leakage in controlled tests; actual OS/process security boundary documented.
- [ ] Approval, failure/retry, crash recovery, concurrent base conflict, refresh and rollback validated.
- [ ] Basic read-only nested explorer demonstrably uses engine projections, no independent semantic logic.
- [ ] Harness comparison results and quality metrics recorded; no unmeasured performance claims.
- [ ] Supported technology/adapter matrix and known coverage gaps published; Helios remains unsupported/not verified without authorized definitions.
- [ ] Current knowledge folder structure preserved; migration round-trip checked; OKF compatibility claims verified or explicitly unverified.
- [ ] No vector/graph DB, embeddings, distributed federation, autonomous deployment or mandatory hosted infrastructure introduced.
- [ ] User accepts release evidence and approves post-MVP backlog separately.

Record actual test environment, commands, commit, dates, artifacts and blockers. Distinguish fixture-verified, public-repo sampled, enterprise-verified and unsupported. Any required gate blocked means v5 incomplete for that scope; continue unrelated implementation only when safe.
