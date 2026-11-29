# KGE documentation and agent handoff

**Active governance procedure · 28 November 2026 · Architect-owned**

The Architect, Developer and QA use the same repository. The [architecture and roadmap](KGE-ARCHITECTURE-AND-ROADMAP.md) owns direction and the [sole current-task reference](KGE-ARCHITECTURE-AND-ROADMAP.md#current-task). The [decision register](KGE-ARCHITECTURE-DECISIONS.md) owns current rationale and decision status. [AGENTS.md](AGENTS.md) is the entry point. Each role records its handoff in the repository and delivers it to the next participant through their existing Codex chat when the owner has authorized that messaging.

## Precedence

Use current source and exact-commit evidence for implementation facts. Apply the relevant approved schema, security policy, acceptance contract and task specification. Escalate discrepancies to the Architect rather than changing a contract based on an old plan. Historical ADRs retain their identities and provenance. The roadmap resolves competing sequencing.

## Document migration inventory

The supplied `KGE-Architecture-Handoff.zip` remains the original incoming snapshot. The three reconciled Markdown documents belong at the repository root. Superseded plans retain their original paths. The inventory is the archive index for records preserved in place.

### Active

- [Roadmap](KGE-ARCHITECTURE-AND-ROADMAP.md), [decision register](KGE-ARCHITECTURE-DECISIONS.md), this handoff and [AGENTS.md](AGENTS.md). Keep the root [README](README.md) as the product entry point and link to these authorities.
- [V5 architecture baseline](KGE-implementation-pack-v5/KGE-implementation-pack-v5/ARCHITECTURE.md), [requirements](KGE-implementation-pack-v5/KGE-implementation-pack-v5/REQUIREMENTS.md), [contracts](KGE-implementation-pack-v5/KGE-implementation-pack-v5/CONTRACTS.md), [extractor contract](KGE-implementation-pack-v5/KGE-implementation-pack-v5/EXTRACTOR-CONTRACT.md), [enterprise model](KGE-implementation-pack-v5/KGE-implementation-pack-v5/ENTERPRISE-CONTEXT.md), [onboarding](KGE-implementation-pack-v5/KGE-implementation-pack-v5/ONBOARDING-PROTOCOL.md), [discovery](KGE-implementation-pack-v5/KGE-implementation-pack-v5/DISCOVERY.md), [repository discovery](KGE-implementation-pack-v5/KGE-implementation-pack-v5/REPOSITORY-DISCOVERY.md) and [lifecycle](KGE-implementation-pack-v5/KGE-implementation-pack-v5/INGESTION-LIFECYCLE.md). Retain applicable implemented constraints and review scope. Legacy scheduling references defer to the roadmap.
- [Guided requirements](KGE-V5-Guided-Lifecycle-Pack/KGE-V5-Guided-Lifecycle-Pack/01-PRODUCT-REQUIREMENTS.md), [guided architecture addendum](KGE-V5-Guided-Lifecycle-Pack/KGE-V5-Guided-Lifecycle-Pack/02-ARCHITECTURE.md), [guided contracts](KGE-V5-Guided-Lifecycle-Pack/KGE-V5-Guided-Lifecycle-Pack/03-CONTRACTS.md), [guided onboarding](KGE-V5-Guided-Lifecycle-Pack/KGE-V5-Guided-Lifecycle-Pack/04-ONBOARDING-PROTOCOL.md), [guided role contracts](KGE-V5-Guided-Lifecycle-Pack/KGE-V5-Guided-Lifecycle-Pack/05-AGENT-CONTRACTS.md) and [guided acceptance](KGE-V5-Guided-Lifecycle-Pack/KGE-V5-Guided-Lifecycle-Pack/06-ACCEPTANCE-AND-VALIDATION.md). Retain verified contracts and requirements in their scope. The roadmap directs further work.
- [Acceptance matrix](KGE-implementation-pack-v5/KGE-implementation-pack-v5/ACCEPTANCE-MATRIX.md), [test plan](KGE-implementation-pack-v5/KGE-implementation-pack-v5/TEST-PLAN.md), [traceability](KGE-implementation-pack-v5/KGE-implementation-pack-v5/TRACEABILITY.md), [release checklist](KGE-implementation-pack-v5/KGE-implementation-pack-v5/RELEASE-CHECKLIST.md) and [guided runbook](KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/GUIDED-RUNBOOK.md). Use their applicable criteria and procedures. Reconcile stale examples against the current CLI and pinned tests.
- The specification selected by the [current-task reference](KGE-ARCHITECTURE-AND-ROADMAP.md#current-task) is active for its approved scope. Its QA evidence remains separate from its implementation handoff.

### Superseded planning, retained in place

- [Release candidate gap plan](KGE-V5-Release-Candidate-Gap-and-Remediation.md), [guided delivery plan](KGE-V5-Guided-Lifecycle-Pack/KGE-V5-Guided-Lifecycle-Pack/07-DELIVERY-PLAN.md), [guided handoff prompt](KGE-V5-Guided-Lifecycle-Pack/KGE-V5-Guided-Lifecycle-Pack/10-HANDOFF-PROMPT.md), [guided progress template](KGE-V5-Guided-Lifecycle-Pack/KGE-V5-Guided-Lifecycle-Pack/PROGRESS-TEMPLATE.md) and [adaptive onboarding remediation plan](KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/REMEDIATION.md). Keep the original content and mark planning as superseded by the [active roadmap](KGE-ARCHITECTURE-AND-ROADMAP.md).
- [V5 implementation guide](KGE-implementation-pack-v5/KGE-implementation-pack-v5/IMPLEMENTATION-GUIDE.md) and [pack agent instructions](KGE-implementation-pack-v5/KGE-implementation-pack-v5/AGENT-INSTRUCTIONS.md). Legacy task order and invocation examples defer to [AGENTS.md](AGENTS.md) and the roadmap. Retain execution, role and security contracts.
- The [V5 pack index](KGE-implementation-pack-v5/KGE-implementation-pack-v5/README.md) and [guided addendum index](KGE-V5-Guided-Lifecycle-Pack/KGE-V5-Guided-Lifecycle-Pack/README.md) retain baseline reading orders for historical reference and direct agents to the active roadmap for current work.
- The [G00 checkpoint](KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/G00-CONSOLIDATED.md) retains the original observations and proposed G01–G08 sequence as historical evidence.

### Historical archive in place

- [Original ADRs](KGE-implementation-pack-v5/KGE-implementation-pack-v5/DECISIONS.md), [council review](KGE-implementation-pack-v5/KGE-implementation-pack-v5/COUNCIL-REVIEW.md), [guided architecture review](KGE-V5-Guided-Lifecycle-Pack/KGE-V5-Guided-Lifecycle-Pack/08-ARCHITECTURE-REVIEW.md), [guided baseline evidence](KGE-V5-Guided-Lifecycle-Pack/KGE-V5-Guided-Lifecycle-Pack/09-BASELINE-EVIDENCE.md), [architecture compliance review](KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/ARCHITECTURE-COMPLIANCE.md), [progress history](KGE-implementation-pack-v5/KGE-implementation-pack-v5/PROGRESS.md) and [Architect review](KGE-implementation-pack-v5/KGE-implementation-pack-v5/ARCHITECT-REVIEW.md). Preserve the historical findings, proposed decisions, test evidence and disposition dates.
- Preserve completed T/F/G/AR task specs, fixture sources and expected outputs, implementation and QA reports, browser results, historic graph revisions, transcripts, reference inventory, digests, checkpoints and replay scripts. Preserve [BENCH-02](KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/bench-02/REPORT.md) and [GATE-01](KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/bench-02/gate-01/REPORT.md) in place. Their reported recommendations are historical evidence.

### Potential removal after separate approval

- **Duplicate export.** See the completed [Developer cleanup checklist](#developer-cleanup-checklist).
- **Original imports.** `KGE-Architecture-Handoff.zip` and `KGE-Codex-Skills.zip` contain the original supplied versions. The active documents and skills are in the repository. These archives can move to owner-controlled storage if the original snapshots are still needed.
- **Loose diagrams.** `architecture.svg` and `composability.png` have no active links in the checked-in instructions or roadmap. Historical task and benchmark records mention their presence. Review their remaining value before retiring or moving them.
- **Historical plans and generated output.** Keep superseded plans in place because historical reports link to them. `demo-output/` is already ignored and can contain QA reproduction evidence. Review individual outputs before removing any.

### Developer cleanup checklist

**Completed with owner approval on 28 November 2026.** Removed the untracked `KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports.zip`. Before removal, 38 of its 40 files matched their in-tree copies after line-ending normalization. The other two differed only by the documented historical-status banners. After removal, all 40 in-tree files retained their original checksums and all 205 checked local documentation links resolved. The cleanup was kept out of the staged INT-02 changes.

1. Confirm the owner approved that exact path. Verify the archive is still untracked and its 40 files still match the in-tree copies after normalizing line endings and allowing the two documented historical-status banners. If the contents differ further, record the difference for review before removal.
2. Remove only the approved duplicate export. Preserve the extracted reports, historical plans, QA artifacts, fixtures and original architecture and skills archives.
3. Verify the archive is absent, the 40 in-tree files are present and documentation links still resolve. Record the outcome here. Keep cleanup separate from the staged INT-02 changes and leave the smoke workflow disabled.

### Workspace consolidation on 29 November 2026

The owner authorized removing redundant material after checkout QE finished. The Architect verified 58 tar files and extracted scratch directories against fresh Git archives and removed only those duplicate copies from `demo-output/`. The verified copies totaled 630,278,690 bytes. Each entry has a pinned reconstruction command and original path in the [archive map](docs/replay-archives.md). Source checkouts, distinct archived plans and reports, the original handoff and skills snapshots, and unique QE artifacts were retained. The active architecture and task entry points now sit behind the [documentation index](docs/README.md), and [Online Boutique evidence](KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/online-boutique/README.md) links the reproducible checkout acceptance.

## Ownership and handoff

- **Architect** maintains the active roadmap, decisions, task specification and technical disposition. Reconciles code and QA evidence and proposes changes where constraints conflict.
- **Developer** owns implementation, its regressions and its task report. Records exact implementation commit, production digest when applicable, reproducible commands, results and known gaps.
- **QA** owns independent tests, fixtures, benchmark references and QA findings. Tests a pinned commit and source pin in an isolated or stable checkout and records separate evidence.
- **Owner** authorizes material scope, policy, egress, budget and deployment changes, destructive document migrations, release and messaging between the role chats. The owner can deliver a handoff directly.

For each handoff record the task ID and specification, status, commit and production digest where applicable, source pin, implementation and QA artifacts, blockers, and next owner and action. Update the [current-task reference](KGE-ARCHITECTURE-AND-ROADMAP.md#current-task) for status and disposition. Append evidence to [progress history](KGE-implementation-pack-v5/KGE-implementation-pack-v5/PROGRESS.md). Keep historical reports and task versions intact and link them from the handoff. Use a separately agreed checkout for parallel work when needed.

### Codex chat routing

**Standing owner authorization, 28 November 2026.** In the **KGE Architect** chat, the owner wrote: “I authorize the Architect, Developer, and QE to message one another in their existing KGE chats when a repo handoff is ready.” Developer and QE can verify the original user message in that chat if they need authorization evidence. This applies to ready KGE handoffs between these three chats.

A file update alone leaves the receiving chat idle. The sending participant delivers one follow-up to the existing chat after recording a ready handoff and confirming owner authorization to message that chat. Include the task ID, spec or handoff link, approved action, tested or candidate commit where applicable, and any gating conditions.

1. **KGE Architect → KGE - DEV.** Send an approved implementation handoff. The Developer checks the scope and starts the authorized change.
2. **KGE - DEV → KGE - QE.** Send a reviewable commit with reproduction commands, Developer test results and the required QE checks. QE checks the exact commit independently and reports any unqualified tests as blocked.
3. **KGE - QE → KGE Architect.** Send the completed evidence and disposition, or the blocker that needs an Architect decision. The Architect records acceptance, required changes or a hold in the repository.

The receiving participant checks the handoff against the current task before acting. Send a follow-up only when work is ready for the next role or a blocker needs that role’s decision. An active task can follow an in-flight handoff through completion and surface the result here. The existing source-bearing, egress and budget gates apply to INT-02.

On acceptance or a changes-required decision, the Architect records and sends the next authorized task while the handoff is active. If part of the next milestone needs approval, hand off the independent work that can proceed and identify the exact action still waiting for approval.

## Reconciliation findings

- The incoming roadmap predates merged INT-01 and the INT-02 candidate. INT-01 adds Ollama to the retained HTTPS boundary and has a reproduced late-chat deadline defect. INT-02 recorded live diagnostics, but Windows isolation and resource qualification remain open for source-bearing use. The roadmap records the measured result and exit gates. [Architect review](KGE-implementation-pack-v5/KGE-implementation-pack-v5/ARCHITECT-REVIEW.md)
- The original BENCH-02 reference was built independently from pinned source after acquisition. The roadmap now states the recorded procedure and the forward QA rule separately. The declarative fallback used no approved capability, and the matched score was 79 of 376. GATE-01 reproduced the deterministic semantic gap. [Benchmark evidence](KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/bench-02/REPORT.md)
- The archived scorer ignores canonical semantic facts when building comparison keys. The Architect reproduced QA’s in-memory `DataContract` probe, where adding a record changed the kind count and left every schema score field unchanged. A qualified, versioned semantic comparator is now a prerequisite for BENCH-02R scoring. [QA baseline](KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/qa-baseline/REPORT.md)
- V2-A/B shows governed, manually authored capability reuse in fixtures. Automatic cross-strategy selection, learned-method proposals and full enterprise readiness remain unqualified. AR05-V2-CDE stays held. [Decision register](KGE-ARCHITECTURE-DECISIONS.md)
