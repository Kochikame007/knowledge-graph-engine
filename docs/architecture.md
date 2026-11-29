# Architecture map

KGE acquires evidence from approved Git snapshots, checks typed claims, and publishes an immutable graph revision. The boundaries below describe the current engine. See the [package reorganization task](../KGE-implementation-pack-v5/KGE-implementation-pack-v5/tasks/KGE-package-boundaries.md) for the proposed directory layout.

| Boundary | Responsibility | Current entry points |
|---|---|---|
| Intake and source authority | Resolve approved repositories and pins, register technical ownership, and authorize source access. | [Registry](../kge_v5/registry.py), [onboarding](../kge_v5/onboarding.py), [source](../kge_v5/source.py), [evidence](../kge_v5/evidence.py) |
| Lifecycle and execution | Validate plans, schedule durable jobs, checkpoint progress, and manage runtime and role execution. | [Lifecycle](../kge_v5/lifecycle.py), [queue](../kge_v5/queue.py), [runtime](../kge_v5/runtime.py), [execution](../kge_v5/execution.py) |
| Acquisition | Plan bounded discovery, run extractors, and apply approved declarative capabilities. | [Adaptive planning](../kge_v5/adaptive.py), [adaptive execution](../kge_v5/adaptive_execution.py), [extraction](../kge_v5/extraction.py), [acquisition library](../kge_v5/acquisition_library.py) |
| Verification | Validate observations and scoped proof independently of model proposals. | [Adaptive verification](../kge_v5/adaptive_verification.py), [verification ledger](../kge_v5/verification.py), [native source proof](../kge_v5/source_witness.py) |
| Provider boundary | Supply optional reasoning and manage role identity, exchange and budgets. | [Provider roles](../kge_v5/agents.py), [Codex CLI](../kge_v5/model_codex.py), [supervised exchange](../kge_v5/supervised_exchange.py) |
| Canonical graph and publication | Resolve ownership and accepted references, compile graph facts, and separately approve and activate a revision. | [Semantics](../kge_v5/semantic.py), [reconciliation](../kge_v5/reconcile.py), [graph compiler](../kge_v5/compiler.py), [publication](../kge_v5/publication.py) |
| Consumption | Apply reader authorization, traverse typed edges, and expose evidence and unresolved paths. | [Query](../kge_v5/query.py), [context](../kge_v5/context.py), [explorer](../kge_v5/explorer.py) |
| Benchmarks | Run pinned scenarios with an independent reference and score the governed graph. | [Local benchmark command](../kge_v5/benchmark.py), [BENCH-02R comparator](../KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/bench-02r/README.md), [Online Boutique evidence](../KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/online-boutique/README.md) |

Use the [V5 architecture baseline](../KGE-implementation-pack-v5/KGE-implementation-pack-v5/ARCHITECTURE.md), [engine contracts](../KGE-implementation-pack-v5/KGE-implementation-pack-v5/CONTRACTS.md), and [guided lifecycle addendum](../KGE-V5-Guided-Lifecycle-Pack/KGE-V5-Guided-Lifecycle-Pack/02-ARCHITECTURE.md) for detailed constraints. The [roadmap](../KGE-ARCHITECTURE-AND-ROADMAP.md) identifies what is implemented and what remains to qualify.
