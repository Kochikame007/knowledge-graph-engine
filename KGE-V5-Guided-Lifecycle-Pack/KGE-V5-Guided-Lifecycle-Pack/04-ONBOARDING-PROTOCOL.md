# Guided interaction and preflight
## Flow
1. Authenticate via existing trusted host. Select/create accessible workspace; detect existing state only within explicitly selected workspace (no machine-wide scans). Show current revision and pending jobs only if authorized.
2. Ask what user wants: analyze one repository, analyze multiple repositories (including app code/Discovery/journey), or extend/refresh/resume existing knowledge. Optional document upload may answer questions automatically. Ask source location or approved inventory profile only if missing.
3. Read approved document within size/type bounds, redact before any model access, normalize facts and provenance. Surface conflicting or ambiguous information and ask targeted questions. For unknown enterprise fields unrelated to requested scope, mark NOT_REQUIRED. For desired journey view, require approved mappings. Do not ask for passwords/tokens; direct user to secure host profile setup.
4. Preview registry delta and source discovery intent, reuse known IDs; obtain existing registry approval. Metadata discovery requires separate authorization and exact host/org/profile/prefix rule if used. Enumerate candidates and exclusions (archived/disabled/forks/template policy), pagination completeness and ambiguous mappings. User approves exact source set and refs; explicit URLs skip prefix search.
5. Verify content access, origin/identity, pinned Git commits, checkout binding and workspace safety. Inventory modules and languages from approved source only; propose module/application registration if necessary. Revalidate source approvals after registry delta if required. Do not run builds. Select extraction mode, providers, budgets and policy; combined needs separately authorized generation/verifier egress and distinct roles. Unsupported technology not a mandatory blocker unless user explicitly requires coverage and policy says so.
6. Produce readiness report and plan showing initial/reuse/refresh jobs, unknowns, excluded sources, estimated work only if labeled, approvals, exact commits and mode. Require final ready status and plan confirmation. Headless clients supply same fields and authenticated approval records; no stdin and no implicit approve.
7. Run sequential jobs, checkpoint, report actual progress and blockers. Verify evidence, reconcile, compile candidate and show publication diff. User approves exact publication proposal using existing process. No automatic publication. Return graph explorer/context access and known limitations.
8. Resume or extend later: reuse valid answers and evidence, recheck revision, authorization, policy, document digest and source bindings. If scope or plan changes, invalidate affected approvals, preserve valid staged work and ask targeted questions.

## Readiness decision table
| Check | Required when | Before |
|---|---|---|
| Authenticated caller, workspace access, protected state | Always | Any protected action |
| Document access/redaction/egress | Document processing / model use | Reading / prompt |
| Host/org/prefix/inventory authorization | Prefix discovery | Metadata listing |
| Approved organizational mapping | Requested enterprise projection | Final plan |
| Exact repo identities, refs and content authorization | Any source job | Acquisition/inventory |
| Accessible pinned revision and valid binding | Any source job | Generation |
| Explicit module/application ownership where needed | Source job | Generation |
| Model configuration, role separation and egress | Combined mode | Generation |
| Validated plan, budget and confirmation | Any generation | Queue execution |
| Candidate evidence, reconciliation, compile and human approval | Any authoritative change | Publication |
| Helios sample/authorization | Required Helios-specific objective | Relevant analysis |

## Dialogue examples (illustrative, not existing CLI)
Standalone: user gives URL; engine asks workspace and mode only if absent, checks source authority, previews exact source, discovers modules after approval, returns readiness. No app-code question. If URL is ambiguous or inaccessible, ask targeted correction.
Multi-repo: user supplies journey document; engine extracts app codes and mapping, asks only missing profile/prefix, lists candidate repositories with metadata exclusions, obtains exact approval, then plans. If inventory incomplete, do not imply completeness; user can approve an explicitly limited scope with gap noted, unless their requested full scope cannot be satisfied.
Existing graph: user requests app-code association for indexed repo; engine compares registry/technical identity, shows association-only proposal and reuses valid contribution, no unnecessary source/model call. If association conflicts with ownership, require review.
Headless: missing profile returns field path and next action; no prompt, no source clone, no queue. Resume with supplied profile rechecks permissions, not all questions.

## UX acceptance
Default guided experience can be a new subcommand or extension of existing setup. Do not promise specific command names until implementation. Existing `python -m kge_v5 --workspace ... --host-config ... setup --manifest ... --non-interactive` remains compatibility baseline. CLI outputs actual readiness and status, stable machine-readable JSON, help and sample config. User never needs to hand-write graph records. Dry run has no registry/published writes, no source content access without approval, and clearly says which metadata checks were executed. Session data may be saved only in authorized operational state with clear resume behavior.
