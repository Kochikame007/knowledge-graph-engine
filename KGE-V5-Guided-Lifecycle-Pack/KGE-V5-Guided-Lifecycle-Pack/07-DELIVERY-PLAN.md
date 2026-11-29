# Delivery plan and task governance

> **Superseded planning · 28 November 2026.** Historical reference only. Use the [active roadmap and current task](../../KGE-ARCHITECTURE-AND-ROADMAP.md#current-task) for work sequencing.

## Decision on ongoing agent
Do not ask the agent to abandon its findings. The previous prompt was investigation-first and remains valid. Ask for a safe checkpoint now: complete current investigation or atomic change, capture findings and branch/tree state, map each to existing requirements/F tasks/G labels, and stop before new significant changes. If only investigating, finish report; if already implementing, isolate in branch/commit or preserve diff according to owner-approved workflow. Never revert or overwrite work blindly. Review G00 first; then use this addendum as the single remaining-work sequence after owner approval. Reuse valid fixes and tests, mark verified/reported/blocked distinctly. No concurrent agents editing overlapping contracts.

| Work package | Existing task mapping | Dependency | Exit gate |
|---|---|---|---|
| G00 Current-state reconciliation | F10/T01 | none | findings and scope approved |
| G01 Identity and optional context | F01/F06 T01/T02/T06/T07 | G00 | standalone schema and migration verified |
| G02 Guided intake and document interpretation | F01/F04 T01/T05 | G01 | structured and guided parity |
| G03 Preflight and adaptive planning | F04 T04/T08/T10 | G02 | mandatory gates and plan integrity |
| G04 Lifecycle and specialized roles | F02/F04 T05/T08/T10 | G03 | durable phase orchestration and failure safety |
| G05 Composable knowledge and projections | F05/F06 T06/T07/T09/T14 | G01/G04 | attach/detach/reconcile and browse |
| G06 Objective context resolver | F07 T09/T11 | G05 | scoped bounded task retrieval |
| G07 Public repository validation | F07 T12/T13 | G06 | full public workflow and measured ground truth |
| G08 Release evidence and enterprise gate | F08/F09/F10 T13/T14 | G07 | final candidate evidence and owner verdict |

G labels are subtasks/extensions, not separate competing backlog. If an existing fix satisfies one, reference evidence instead of reimplementing. G00 may recommend merging tasks or changing sequence based on dependencies; owner approves. G01 is prerequisite because null ownership must not become shared scope. G02/03 can reuse existing `setup`/`propose_context`, `SourceOnboarding`, inventory and `plan_ingestion`. G04 must preserve existing F02 verification receipts and combined mode. G05 must preserve F05 engineering and F06 explorer behavior. G06 excludes future context orchestrator. G07 validates actual normal CLI, not benchmark-only code. G08 reruns native CI only on final code candidate; external access remains blocked.

## Definition of done (all tasks)
Read original and addendum contracts; inspect actual current tree; state plan and affected files; reproduce gap; implement minimal compatible changes; migrate safely if required; run positive/negative tests and full relevant regression; retain exact commands/results and source references; report limitations and decisions; update existing PROGRESS, acceptance matrix, traceability, README/CLI docs; no acceptance by coding agent; stop at review gate. No secrets in artifacts; no remote writes without authorization. Maintain backward compatibility or approved migration. Product owner alone accepts, defers or rejects.

## Gates
A G00 approval: consolidated gap register and decision log. B G01–G03: one repo and document-guided multi-repo preflight, typed headless equivalent. C G04–G05: end-to-end published revision, failure/resume, identity preservation and governance. D G06–G07: task retrieval and independent full public validation. E G08: native final evidence and separate standalone/enterprise verdict. Stop at each gate; do not start next if critical defects unresolved.
