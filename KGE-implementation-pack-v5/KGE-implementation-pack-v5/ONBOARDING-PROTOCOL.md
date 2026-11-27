# Onboarding protocol — interactive and headless
Enterprise Context Agent is a role inside KGE, separate from technical generation. It collects context, reads authorized documents as untrusted data, emits proposed registry changes and missing-field diagnostics. It cannot grant access, approve or publish. Deterministic onboarding can work without an LLM via forms/manifest.

## Steps
1. Load existing registry and authenticated actor; choose new journey, Discovery, app code, repository or document import. Ask only missing data; resolve known IDs before asking again. If name ambiguity, present choices, do not merge.
2. Collect approved Journey↔Discovery and Discovery↔AppCode participation, purpose where known; confirm unknowns rather than fabricate. Record evidence and proposed changes.
3. If remote discovery requested, collect approved GitHub host, organization, exact prefix rule, exclusions and credential mechanism; never ask for a token in conversation or store it in graph. Verify metadata-list permission separately from contents permission and model data-transfer permission.
4. Preview registry delta and scope (including reused entities); human approval bound to delta digest and base. Persist approved registry transaction through protected writer. No accepted semantic graph changes until publication gate; operational approved registration permits subsequent inventory.
5. Enumerate matching metadata only, present candidates, exclusions, incomplete results and ambiguous assignments. Approve exact repo IDs and refs/allowed branches for source acquisition; no wildcard grants by default.
6. Build resumable ingestion plan; pin source commits after approval and confirm repo identity. Newly discovered module ownership requires review before candidate generation. Existing knowledge at same snapshot/adapter/schema/policy may be reused.
7. Show status and missing info; cancel without publishing; resume by session/plan ID. Missing required fields in headless mode returns NEEDS_INPUT and field paths, no stdin or side effects. Dry run shows proposals only.

## Interaction sample (illustrative)
User: Add Investment journey, Discovery Switching, app codes 1001 and 1002. KGE: 1002 exists; reuse? Confirm GitHub host/org and exact prefix convention. User confirms. KGE: presents approved context delta; after approval lists metadata matches with repo ID, name, archive/fork flag and default branch. User selects repos; KGE stages plan. For later Journey B with 1002, only new participation is proposed; no automatic reingest of unchanged sources.

## Errors and safe resume
NEEDS_INPUT, AMBIGUOUS_ENTITY, INVALID_SCOPE, ACCESS_DENIED, REGISTRY_STALE_BASE, INVENTORY_INCOMPLETE, SOURCE_IDENTITY_MISMATCH. A changed proposal or scope requires renewed approval. Use durable session IDs; persist no prompts containing credentials. Report whether context approval, source approval or publication approval is pending. Do not mix these three approvals.
