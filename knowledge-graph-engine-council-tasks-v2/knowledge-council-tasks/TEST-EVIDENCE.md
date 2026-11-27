# KGE test evidence

Append results under each task as it is reviewed. Record the date, platform and architecture, runtime and Git versions, command or fixture, test counts, skips, exit status, and any reproducible failure or artifact digest. Link retained logs when available. Use the [progress tracker](PROGRESS.md) for task status.

## KG-01 — Architecture boundaries and OKF profile

Windows 11 x64, Python 3.14.3, Git 2.45.1.windows.1. Unit suite passed with 17 tests, zero skips, and exit 0. Two temporary Git repositories resolved to separate commits under one app and passed inventory, coverage, and validation. Missing, blank, and relative registry roots were rejected before inventory. Synthetic validation passed with 21 nodes and 22 edges, and traversal and Mermaid generation succeeded.

Ubuntu 24.04 on WSL 2 x86-64, Python 3.12.3, Git 2.43.0. The 17-test baseline passed with zero skips and exit 0 on the Linux filesystem.

An earlier Windows containment probe failed: a junction in a registered temporary repository pointed outside that root, and inventory listed `junction/outside.md`. The November 26 regression run below verifies that inventory no longer follows it.

**Run date** November 26, 2026, America/Toronto. Windows 11 x64 (build 26200), Python 3.14.3, Git 2.45.1.windows.1. The full suite passed with 24 tests, zero skips, exit 0. A Windows junction from a registered source root to an outside directory was not traversed or inventoried. Native Linux/macOS verification remains pending.

## KG-02 — Stable concept identity and granularity

**Run date** November 26, 2026, America/Toronto.

- **Windows 11 x64 (build 26200)**. Python 3.14.3 and Git 2.45.1.windows.1. Unit suite passed with 23 tests, zero skips, exit 0. Synthetic CLI validation passed.
- **Ubuntu 24.04 on WSL 2 x86-64**. Python 3.12.3 and Git 2.43.0. Unit suite passed with 23 tests, zero skips, exit 0. Synthetic CLI validation passed. The engine and fixtures ran from the Linux filesystem.

A temporary copy of the original synthetic bundle also validated on Windows with 21 nodes and 22 edges. Its original Markdown had no KGE logical ID declarations.

From the workspace root, the unit test command is `python -B -m unittest discover -s .agents/skill/scripts -v`. For WSL, use `python3` in a checkout or temporary engine copy on its Linux filesystem. Tests cover a Markdown move to a path containing spaces and non-ASCII characters, alias and duplicate ID rejection, rejection of duplicate internal/external HTTP identities, distinct owners exposing the same route, stable ordering, preservation of the previous index after invalid input, and portable filename rules.

For the identity index check, initialize an empty temporary bundle with `--app-code TEST --project identity`, run `seed-demo`, and add `knowledge/domain/Règle de test.md`. The fixture uses UTF-8, CRLF, and this frontmatter:

```yaml
---
type: Business Rule
x-kge-id: "rule:fixture"
---
```

Run `validate --output <bundle>` and hash `knowledge/graph/identity-index.json`. Both runs returned 21 nodes, 22 edges, and one provenance source with no reported errors. Both produced the same SHA-256:

```text
92548f0e08383feee597da42d709a2dbd32c35c2452c2200dab8584c625af14a
```

Native Linux, Apple Silicon macOS, and Intel macOS remain unverified.

## KG-03 — Typed relationship ontology

**Run date** November 26, 2026, America/Toronto. Windows 11 x64 (build 26200), Python 3.14.3, Git 2.45.1.windows.1. The full suite passed with 27 tests, zero skips, exit 0. Added regression checks confirm invalid endpoint types and unknown endpoints are rejected, and incoming traversal preserves the ontology's canonical edge direction. The existing typed vocabulary was retained rather than adding generic aliases. Native Linux/macOS verification remains pending.

## KG-04 — Evidence and knowledge trust

**Run date** November 26, 2026, America/Toronto. Windows 11 x64 (build 26200), Python 3.14.3, Git 2.45.1.windows.1. The full suite passed with 32 tests, zero skips, exit 0. Git-backed fixtures verify clean pinned tracked source and valid line ranges; dirty tracked/untracked worktrees, absolute or escaping locators, and missing approval references fail verification. Conflicting claims remain present as unresolved/reported records only when a conflict group has multiple evidence sources. Native Linux/macOS verification remains pending.

## KG-05 — Behavior and implementation traceability

**Run date** November 26, 2026, America/Toronto. Windows 11 x64 (build 26200), Python 3.14.3, Git 2.45.1.windows.1. The full suite passed with 33 tests, zero skips, exit 0. The synthetic flow regression verifies distinct allowed, denied, and error outcomes, caller-to-invocation links, the reported downstream call direction, and that the candidate test is not presented as executed. This is synthetic behavior evidence, not a Piggymetrics source-analysis result. Native Linux/macOS verification remains pending.

## KG-06 — Deterministic graph compiler

**Run date** November 26, 2026, America/Toronto. Windows 11 x64 (build 26200), Python 3.14.3, Git 2.45.1.windows.1. The full suite passed with 36 tests, zero skips, exit 0. CLI compilation from an output path containing spaces produced stable serialized output and a content-derived revision when source record order changed. The compiled artifact contains forward/reverse adjacency and source indexes, omits absolute source locations, and is preserved when validation or atomic publication fails. Native Linux/macOS digest comparison remains pending.

## KG-07 — Graph traversal and discovery

**Run date** November 26, 2026, America/Toronto. Windows 11 x64 (build 26200), Python 3.14.3, Git 2.45.1.windows.1. The full suite passed with 40 tests, zero skips, exit 0. CLI search and path queries work from a directory containing spaces. Tests cover exact lookup, empty search, type filtering, incoming edge direction, cycles, deterministic ordering, multiple paths, unresolved nodes, missing IDs, and node/edge/path budgets. Native Linux/macOS verification remains pending.

## KG-08 — Validation and coverage

**Run date** November 26, 2026, America/Toronto. Windows 11 x64 (build 26200), Python 3.14.3, Git 2.45.1.windows.1. Command: `py -3.14 -B -m unittest discover -s .agents/skill/scripts -v`. The full suite passed with 48 tests, zero skips, exit 0.

Coverage fixtures verify category-level `complete_for_scope`, `not_indexed`, and aggregate `partial`/`stale` states, structured findings, and explicit non-confirmation of absence. Validator fixtures cover duplicate service identities across internal/external node types, dangling links, verified links to unresolved nodes, false and evidenced test-pass claims, unknowns, and empty-graph warnings. Safety regression checks include parent/absolute/drive-relative source locators, Windows junction containment, malformed UTF-8, and explicit `PermissionError` propagation through a simulated inaccessible-file read. The junction fixture ran natively on Windows; permission denial was simulated, not induced through an OS ACL. Native Linux/macOS runs and actual ACL-denial testing remain pending.

## KG-09 — Harness context resolver and autonomy

**Run date** November 26, 2026, America/Toronto. Windows 11 x64 (build 26200), Python 3.14.3, Git 2.45.1.windows.1. Command: `py -3.14 -B -m unittest discover -s .agents/skill/scripts -v`. The full suite passed with 56 tests, zero skips, exit 0; `py_compile` passed for the engine, resolver and tests.

Resolver fixtures confirm denial occurs before graph reads, application mismatch and restricted coverage return no graph content, budgets cap returned nodes/serialized characters, and the compiled knowledge revision is reused. Tests also cover paths/evidence/constraints, persona defaults, depth-driven expansion, unanchored claims, and explicit `proceed`/`expand`/`blocked` signals. A trusted host callback is mandatory and runs before bundle access. No identity provider or external agent host is present in this repository; wiring the callback to an authenticated production principal remains host-specific. Native Linux/macOS runs remain pending.

## KG-10 — Git freshness and knowledge stewardship

**Run date** November 26, 2026, America/Toronto. Windows 11 x64 (build 26200), Python 3.14.3, Git 2.45.1.windows.1. Command: `py -3.14 -B -m unittest discover -s .agents/skill/scripts -v`. All 65 tests passed, zero skips, exit 0. AST parsing of the engine, refresh module and test module passed.

Refresh fixtures cover changed endpoint and rule files, changed-path-to-evidence/entity mapping, approved-claim conflict reporting without graph/provenance mutation, clean CRLF worktrees, dirty-worktree rejection, no-op byte-for-byte idempotency, empty commits, deletion, case-only rename casing, shared writer-lock contention, and atomic publication interruption preserving the prior proposal. The CLI refresh command is exercised. Native Linux/macOS behavior remains unverified. The report inventories path changes but does not embed source hunks; reviewers must inspect the corresponding Git diff before approving updates. A stale writer lock requires an operator to verify that no writer remains before removing it.

## KG-11 — Independent benchmark and harness demonstration

**Partial checkpoint, November 26, 2026.** On Windows 11 x64 (build 26200) with Git 2.45.1.windows.1, `python -B -m unittest discover -s .agents/skill/scripts -v` passed all 69 tests with zero skips under both Python 3.12.12 and 3.14.3. The installed interpreter executables were invoked directly because the shell aliases were inaccessible. The benchmark scorer, fixture and four KG-11 tests were uncommitted on top of KG-10 commit `de1b40a`.

The synthetic eligibility-fallback case returned the expected rule-to-candidate-test path. Recall was 100% for concepts, edges, evidence IDs and paths. Precision against the answer key was 3/7 for concepts, 2/6 for edges and 1/1 each for evidence IDs and paths. The resolver returned 4,662 serialized characters against a 10,000-character cap, equivalent to about 1,166 tokens by the scorer's characters-divided-by-four estimate. The outcome was `expand` because coverage was incomplete and retrieval was truncated. The other three tests cover conflicting instruction-like graph text, missing seeds and test-pass claims without execution evidence.

The fixture includes an answer key and revision pin for PiggyMetrics. Public-repository scoring for PiggyMetrics and Spring PetClinic, an independent source-only comparison, the end-to-end harness run, and native cross-platform digest comparison remain pending. Synthetic evidence-ID matching does not establish real source-locator accuracy. V5 T12 and T13 reference KG-11 and can reuse this checkpoint.
