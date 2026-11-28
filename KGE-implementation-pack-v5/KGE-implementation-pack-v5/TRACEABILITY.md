# Requirements-to-task mapping

| Requirement | Tasks |
|---|---|
| R01 Registry and scope | T01 |
| R02 Identity and authority | T02, T06 |
| R03 Evidence and trust | T03, T05 |
| R04 Structured extraction | T04 |
| R05 Semantic generation | T05 |
| R06 Validation and coverage | T04, T05, T06, T12 |
| R07 Reconciliation | T02, T06, T08 |
| R08 Compilation and projections | T07, T09, T14 |
| R09 Governance and publication | T08, T10 |
| R10 Traversal | T09, T11 |
| R11 Freshness and concurrency | T10 |
| R12 Harness and access | T03, T11 |
| R13 Portability | T01, T07, T13 |
| R14 Quality benchmark | T12, T13 |
| R15 Explorer | T14 |
| R16 Compatibility | T01 |

Previous KG-01–KG-11 mapping is in each task. Baseline is preserved for reference only.


| inherited requirement | Tasks |
|---|---|
| R17 Discovery | T01, T03, T09, T11, T12 |
| R18 Extractor extensibility | T02–T07, T12 |
| R19 Codebase independence | T01, T02, T04, T07, T09, T12 |
| R20 Portable verification | T12, T13 |

| v5 requirement | Tasks |
|---|---|
| R21 Enterprise context | T01 T02 T05 T06 T07 T09 T11 T12 T14 |
| R22 GitHub discovery | T01 T03 T04 T10 T12 |
| R23 Queue | T04 T05 T06 T08 T10 T12 |
| R24 Governance and scope | T01 T02 T03 T06 T08 T10 T11 T12 |
| R25 Release | T12 T13 T14 |

See ACCEPTANCE-MATRIX.md for requirement-to-test IDs. T14 basic explorer is required; advanced replay is deferred.

## Release candidate remediation

- F01 covers the CLI, approved onboarding, scoped reads and human publication workflow for R01, R02, R08–12, R15, R17 and R21–24.
- F02 covers evidence, independent verification, reconciliation and approval integrity for R02, R03, R05–07, R09, R11, R23 and R24.
- F03 covers extractor scope, incomplete inventory and coverage reporting for R04, R06, R12 and R18–20.
- F04 covers source-approved execution modes and durable queue checkpoints for R05, R06, R09, R18 and R23–24.
- F05 covers evidence-backed engineering definitions and declared relationships for R03–04, R06–08, R10 and R15.
- F06 covers stable group identity, hierarchy and authorized navigation for R02, R07–08, R10, R12, R15 and R19.
- F07 covers independent static and live-fixture benchmark evidence for R14 and R25. The local model trial covered a single bounded editing task.
- F08 covers native equivalence for R13, R20 and R25. The acceptance record identifies the tested commit and run.
- F09 covers enterprise discovery and exact source governance for R22–25. Enterprise authorization is pending.
- F10 keeps R01–25 traceable to the scenario evidence and product-owner decision. R16 compatibility is covered by the knowledge-layout tests and preserved baseline. OKF compatibility remains unverified.

See the [candidate acceptance record](ACCEPTANCE-MATRIX.md#candidate-scenario-evidence) and [release checklist](RELEASE-CHECKLIST.md).

## Guided lifecycle traceability

- **G01, G02 and G03** extend F01/F04 and T01/T04/T05/T08/T10. Optional registry scope, authorized intake and digest-pinned preflight are implemented with mixed fixture coverage.
- **G04 and G05** extend F02/F04/F05/F06 and T05/T06/T07/T08/T09/T10/T14. Guided staging uses durable queue checkpoints. Independent publication, canonical identity, evidence-bound provider resolution and authorized projections have local evidence. An isolated schema migration and rollback passed. A live external model interruption was not exercised.
- **G06** extends F07 and T09/T11. Objective retrieval uses typed scopes and the existing authorized evidence and traversal interfaces. The checks exercised freshness, scoped visibility, bounded evidence and cursor rejection across actors and revisions.
- **G07** extends F07 and T12/T13. Full pinned public REST, Angular, Microservices and FastAPI workflows have scoped, independently scored Windows evidence across one engine snapshot. The remaining coverage limits are recorded in the public reports.
- **G08** extends F08/F09/F10 and T13/T14. Final native comparison, formal release acceptance and approved enterprise validation are pending.
