# Enterprise context contract
## Identity and semantics
Enterprise (optional root) lists Journeys. Journey references Discovery; Discovery references AppCode. Both participation edges support many-to-many, with only approved links stored. AppCode may participate in multiple Discoveries and journeys. AppCode registers repositories; applications/modules may span repositories and a repository can contain multiple applications. Do not equate repository with application. Nested app codes are optional and require explicit approved containment without cycles. No physical folder changes. Existing config/scope.json or its approved equivalent is the single registration authority; manifest/import is input, not second registry.

| Fact | Authority | Canonical representation |
|---|---|---|
| Journey / Discovery ID, purpose | Approved business owner/context | Journey / Discovery concept |
| Journey participation | Approved enterprise context | Journey→Discovery participation edge |
| AppCode participation | Approved enterprise context | Discovery→AppCode participation edge |
| Repository association | Approved registration | AppCode→Repository association |
| Application/module ownership | Approved mapping + technical evidence | Scoped application/module |
| Application relevance to Discovery | Approved business context or reviewed evidence | Separate participation/relevance assertion; unknown allowed |
| Technical dependencies | Pinned source + verification | Typed semantic assertion |

A prefix match is not an enterprise fact. No guessed journey memberships. Shared app codes, packages, APIs and business rules retain canonical identities. Existing v4 direct Journey→AppCode assertions remain legacy explicit links until approved migration; never create synthetic Discovery to fill a gap. When a reviewed Discovery path fully explains a direct link, projection may hide redundant summary; retain historical evidence. Registry imports use ID-based merge, preview additions/removals, reject conflicting owners and duplicate codes within namespace, no deletion merely because absent in import. Provenance records source/user assertion, approved reviewer, timestamp, scope and revision; no sensitive information.

## Minimal onboarding input
Knowledge workspace; enterprise ID (namespace), GitHub host and org if remote discovery desired; journey/discovery IDs or approved new names, purpose if known, participating app codes (strings preserving leading zeros), exact naming convention and exceptions; authorized actor and permitted discovery/ingestion scopes from trusted runtime. Local repo-only onboarding allowed even if no journey/discovery known. Existing IDs reused. Machine checkout paths and credentials never canonical facts. See examples/onboarding-request.json.

## Example
Journey A → Discovery X → appcode:1001, appcode:1002. Journey B → Discovery Y → appcode:1002, appcode:1003. AppCode 1002 is indexed once; two projections reference it. A new Journey B requires only new registry links and previously unindexed authorized repos. Existing knowledge is reused subject to freshness and policy. Application relevance is unknown unless supported; group app-code inventory separately from confirmed Discovery participants.

## Coverage
Per registered scope report visible known repos, approved/excluded/unknown, indexed/partial/stale/failed, and inventory completeness. Unknown denominators remain unknown. Do not count the same repository twice in enterprise totals; never disclose restricted counts.
