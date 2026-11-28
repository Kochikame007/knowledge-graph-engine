# Product requirements — guided knowledge acquisition
## Product vision and users
A developer with a repository, an enterprise engineer with a journey document, and an automated caller must all use the same product without knowing graph schemas. The system guides setup, discovers what is permitted, explains blockers, and owns the ingestion lifecycle. It creates trusted reusable technical knowledge, not prefilled domain facts. A single repository may contain many applications; a journey may ultimately resolve to one repo. Cardinality is a planning result, not a business taxonomy.

## Scope and priorities
P0 = standalone V5 product gate; E = actual enterprise readiness gate. Reuse existing F01/F04/F06/F07/F08/F10 and T01/T02/T04/T05/T07/T08/T09/T11/T12/T13/T14. F09 remains E and cannot be marked passed without real authorized access. Preserve all other F02/F03/F05 protections and tests. No new mandatory model provider, database, embeddings, cloud, harness or UI framework. Guided CLI is sufficient for MVP. Existing explicit CLI commands remain supported. No requirement for omniscient extraction; report limits.

| ID | Priority | SHALL | Existing trace |
|---|---|---|---|
| G-R01 | P0 | Guide new/existing workspace through create/add/refresh/resume/explore; ask scope once, accept local path, remote URL, list, or document. | R01/R17 F01 |
| G-R02 | P0 | Parse bounded authorized Markdown/text and structured manifest into typed context proposal; track provenance and distinguish claims from approved facts. | R17/R03 F01/F04 |
| G-R03 | P0 | Ask only missing/ambiguous mandatory questions, preserve answers across resume, show optional omissions and validation errors; headless returns typed diagnostics without stdin. | R17/R23 F01 |
| G-R04 | P0 | Accept a repository without app code, journey, Discovery, or enterprise business entity; no fabricated placeholder. | R01/R02/R19 F01 |
| G-R05 | P0 | Permit approved optional ownership and participation, including existing journey/Discovery/app-code semantics, without changing technical IDs. | R02/R07/R21 F06 |
| G-R06 | P0 | Validate repository identity, actual authority, source access, snapshot, workspace, model prerequisites, and relevant context before generation; no queued generation for incomplete approved batch. | R03/R22/R24 F04 |
| G-R07 | P0 | Distinguish metadata discovery authorization, exact content scope approval, model egress and publication approval; a document is not a grant. | R09/R12/R24 F02/F04 |
| G-R08 | P0 | Produce reviewed plan from existing knowledge, source snapshots, inventory, applicable adapters, budgets, unknowns and jobs; adapt when facts change. | R04/R07/R23 F04 |
| G-R09 | P0 | Durable deterministic lifecycle with typed phase outputs, checkpoint/resume/cancel, stale-base checks, bounded retries and observable failures; no silent partial success. | R09/R11/R23 F04 |
| G-R10 | P0 | Specialized role responsibilities for context, planning, generation, independent verification, stewardship and optional retrieval; role outputs untrusted and no self-approval. | R03/R05/R06 F02/F04 |
| G-R11 | P0 | Reuse unchanged attested contributions when semantic inputs match; add/refresh only affected repos; preserve source evidence, canonical IDs and version history. | R02/R07/R11 F05 |
| G-R12 | P0 | Reconcile independently acquired contributions with evidence; ambiguous references stay unresolved; equivalent fixed inputs compile equivalently independent of order. | R07/R08 F06/F07 |
| G-R13 | P0 | Display highest meaningful available scope with direct repository navigation, no artificial hierarchy, access filtering and bounded projections. | R08/R15 F06 |
| G-R14 | P0 | Context Resolver accepts task objective and optional scope/seeds, plans relevant bounded retrieval and returns evidence, gaps, freshness, conflicts and truncation. | R10/R12 F07 |
| G-R15 | P0 | Validate complete unfamiliar public repositories, independent ground truth, actual pipeline, manual review and regression; preserve negative tests. | R14/R20/R25 F07/F10 |
| G-R16 | P0 | Final native four-platform matrix and deterministic output checks for same candidate/input; no acceptance solely on old CI. | R13/R20 F08 |
| G-R17 | E | Run real approved enterprise integration with exact scopes, actual prefix and mapping; Helios only if authorized sample supplied; no simulated pass for workplace. | R22/R25 F09 |
| G-R18 | P0 | Preserve physical layout and one authority per fact; document migration, backup, rollback, permissions and compatibility. | R16/R09 F10 |

## User stories and success criteria
- As an individual developer I provide only a Git URL or local Git path, choose deterministic or combined mode, and answer only what cannot be derived. No app-code prompt is required. A ready plan is previewed before source knowledge generation.
- As an enterprise engineer I provide a journey description and mappings. KGE extracts them, shows ambiguities and missing credential profile or naming rule, discovers candidate metadata after authority is granted, and asks me to approve exact sources. Prefix matches are candidates, not proof of Discovery relevance.
- As a returning user I can extend a graph, add a provider, associate existing technical knowledge with a new app code, or remove an association without duplicating or invalidating unrelated knowledge. Changes use existing approval gates.
- As an automated caller I can supply the same facts in a manifest, get NEEDS_INPUT/WAITING_AUTHORIZATION with paths and next actions, and resume without interactive prompts or unauthorized writes.
- As a knowledge consumer I supply an objective such as impact of changing an operation. KGE finds relevant authorized knowledge, not all graph nodes; it reports insufficient coverage. The future harness decides if the overall task can proceed.

## Product decisions
The user need not supply languages, modules, controllers, APIs, business rules or tests before onboarding. These are discoveries. Required documents depend on desired scope: no journey metadata for standalone; if the user asks for a journey projection, approved mappings are required. Missing Helios sample is optional unless explicitly required for the requested result. If access fails for a requested repo, block generation for the approved batch until corrected or scope is explicitly changed/reapproved; do not silently drop it. Authorized discovery and bounded read-only preflight may run before generation. Independent verification and final publication remain later gates. A user may choose deterministic-only mode without an LLM; disclose limits. No automatic external service configuration or remote writes.
