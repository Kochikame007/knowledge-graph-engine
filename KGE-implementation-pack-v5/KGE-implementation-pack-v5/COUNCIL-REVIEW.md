# Simulated architecture council — v5 scope freeze
This is a simulated design review, not external professional approval. Input: inspected v4 pack and agreed conversation requirements. Decision: retain centralized accepted facts with repository-scoped contributions; add enterprise onboarding and bounded GitHub discovery, not distributed graph federation.

| Perspective | Risk / objection | Decision and release evidence |
|---|---|---|
| Enterprise architecture | GitHub names cannot establish business journey membership | Approved enterprise registry; many-to-many participation; AT01–04,14 |
| Graph architecture | Duplicate API and app identities across journeys | Provider-scoped IDs, reference bindings, proof-backed summaries; AT12–14,21–22 |
| Agentic architecture | Agents self-approve or invent internals | Separate onboarding/generation/verification/steward roles; deterministic authority; AT15–17 |
| Software architecture | Hardcoded Java or repo layout | Pluggable extractors; generic entry points; AT05–08,25 |
| DevOps | Interrupted batches, wrong Git refs, CI assumptions | Sequential resumable jobs, pinned snapshots, no script execution, pipeline declared vs observed; AT09–11,18–20 |
| Security | Token leak, prefix scan overreach, unauthorized model transfer | Approved host/org, metadata vs source access, least privilege, redaction, sandbox/publisher boundary; negative tests |
| QA | Schema-valid misinformation and missing facts | Hand-authored oracle, independent source inspection, mutation tests and native matrix; AT15,24–25 |
| UX / information architecture | Flat graph or ownership confusion | Lazy nested views, canonical links, no redundant summaries, read-only UI; AT21–23 |
| Product / delivery | Ever-growing MVP | Keep T01–T14, defer advanced replay/federation/vector search; no new functionality before measured release review |

## Alternatives rejected
Independent repo graphs with cross-graph federation: premature complexity and drift. Separate full journey graphs: duplicates shared facts. Direct agent writes: no review boundary. Automatic indexing of every prefix match: names are candidate association, not permission. Mandatory live GitHub access: blocks local/offline tests. Mandatory universal code parser: false coverage promises.

## Decisions needing user confirmation
Journey–Discovery relationship terminology; whether a Discovery may belong to multiple journeys; exact app-code prefix delimiter/case/exception rules and GitHub host/org; GitHub authentication and data egress policy; existing authority/schema/OKF profile; model provider and execution sandbox. Default design supports many-to-many participation but asserts only approved edges. Unknowns block only affected registration/ingestion, not unrelated work. No real Helios support claim until authorized sample tested. Freeze feature scope; changes to these contracts require ADR and regression evidence.
