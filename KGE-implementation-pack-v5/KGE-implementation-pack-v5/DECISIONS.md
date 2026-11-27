# Proposed architecture decisions
| ADR | Decision | Alternative rejected / tradeoff |
|---|---|---|
| 01 | Repository-scoped contributions, one accepted knowledge model | Independent journey copies drift; full distributed federation deferred |
| 02 | Journey navigation is participation, not ownership | Tree-only model cannot represent shared apps |
| 03 | Existing physical layout retained | New directory hierarchy would create competing authorities |
| 04 | Generation and verification roles separated, deterministic extraction preferred | One self-approving agent is unreliable; second agent still not proof |
| 05 | Human approval of semantic changes initially | Fully automatic publication premature; index rebuild alone may be automatic |
| 06 | Immutable snapshots + single controlled publisher | In-place file updates risk partial reads; local lock and recovery needed |
| 07 | Typed semantic graph + derived projections | Flat graph noisy; nested duplicate graphs misleading |
| 08 | CLI/library first, basic read-only UI at release | No UI dependency for autonomy |
| 09 | Local file/Git storage, provider-neutral agent interface | No vector/graph DB or mandatory external runtime |
| 10 | Native cross-platform test matrix | WSL cannot verify macOS; target support not verified support |

Open decisions for T01 (see council review): exact enterprise app-code nesting, authoritative registry owner, OKF version/profile, actual current schema and directory authority, source access/approval trust boundary, supported languages, actual Helios integration, runtime and dependencies. Record user review before implementation; do not assume corporate permission.


| ADR extension | Decision | Tradeoff |
|---|---|---|
| 11 | Explicit onboarding, optional bounded inventory discovery | No guessed enterprise identity or automatic repository crawl |
| 12 | Separate machine source bindings from stable enterprise IDs | Local setup needed on each machine, portable graph retained |
| 13 | Trusted pluggable technology adapters, optional hierarchy levels | Initial coverage limited; unsupported formats explicit |
| 14 | Four native runner gate initially | Windows/Linux ARM and other Unix targets not claimed tested |

| ADR | v5 decision | Tradeoff |
|---|---|---|
| 15 | Multiple journeys and Discoveries, shared app-code identities | Participation edges not ownership; only approved memberships |
| 16 | Context agent + deterministic onboarding | User confirms enterprise facts; avoids guessed hierarchy |
| 17 | Authorized GitHub metadata prefix discovery | Exact configurable prefix, stable ID, review before source access |
| 18 | Sequential resumable repository jobs | Simpler failure isolation; concurrency of extraction deferred |
| 19 | Three distinct approval gates | Extra review but prevents scope creep and self-publication |
| 20 | Basic explorer required, advanced observability deferred | MVP demonstrates hierarchy without UI driving engine semantics |
