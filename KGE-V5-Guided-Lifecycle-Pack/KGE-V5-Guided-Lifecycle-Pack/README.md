# KGE V5 — Guided onboarding and composable lifecycle addendum

> **Historical delivery sequence · 28 November 2026.** The original G00–G08 plan below documents the guided baseline. Follow [shared agent instructions](../../AGENTS.md) and the [active roadmap](../../KGE-ARCHITECTURE-AND-ROADMAP.md#current-task) for current work. Retain verified requirements and contracts within this addendum’s scope.

**Product owner decision package | Proposed for approval | Baseline: candidate 97e7962, evidence follow-up 2b8ee3a (as reported)**

## Start here
Do not discard the ongoing investigation or stop a running transaction. Ask the coding agent to finish its current safe investigation checkpoint, preserve its findings, test evidence and working tree, and hand off a mapping to this addendum. Do not start parallel implementations. If it is already editing code, record the exact changes and tests, finish or safely isolate the current atomic unit, and review compatibility before further work. Do not reset, revert, merge, push or tag without authorization. Continue valid work; supersede only overlapping future instructions. The previous prompt's Phase 1 remains useful and its findings are inputs to G00. Do not repeat already evidenced F01–F10 remediation.

## Authority and reading order
This proposed addendum clarifies V5, not V6. Original ARCHITECTURE, REQUIREMENTS, CONTRACTS, ONBOARDING-PROTOCOL, AGENT-INSTRUCTIONS, ACCEPTANCE-MATRIX and the latest PROGRESS remain authoritative for unchanged constraints. The release-candidate gap specification remains the remediation baseline. Once the owner approves this addendum, its explicit scope/contract changes override contradictory assumptions only; record approved deltas in existing documents. No blanket acceptance or reopening. New G identifiers are traceability labels for extensions to existing F/T tasks, not a second competing backlog. The current agent's unshared findings must be reconciled before implementation.

Read: 01-PRODUCT-REQUIREMENTS → 02-ARCHITECTURE → 03-CONTRACTS → 04-ONBOARDING-PROTOCOL → 05-AGENT-CONTRACTS → 06-ACCEPTANCE-AND-VALIDATION → 07-DELIVERY-PLAN → individual tasks. 08-ARCHITECTURE-REVIEW records simulated architect review; 09-BASELINE-EVIDENCE records directly inspected code; 10-HANDOFF-PROMPT is ready to paste. Examples are conceptual inputs, not current CLI-compatible manifests. PROGRESS-TEMPLATE is for reporting into existing PROGRESS.md.

## Definition of the product
One guided product, two source cardinalities (one repo or multiple); extend/refresh/resume are operations, not new graph engines. Optional enterprise relationships enrich one canonical graph. Guided dialogue and documents feed the same validated contracts as structured/headless clients. Specialized roles propose; deterministic workflow controls execution and human approval. KGE returns relevant application knowledge; future Context Orchestrator assembles full harness context and is excluded.

## Evidence and limits
Latest supplied ZIP `knowledge-graph-engine(2).zip` was read for this addendum. The original specs and F01–F10 remediation document were inspected. The supplied PROGRESS reports 108 passing tests on four native runners, warehouse and public samples, local model evidence, and F09 blocked. These are reported historical results, not independently rerun here. The ongoing coding agent's latest findings and changes are not supplied. No external architects were consulted; architecture review is a simulated multidisciplinary review. No source code or baseline documents modified. New contracts are proposed, not existing commands or tested behavior.
