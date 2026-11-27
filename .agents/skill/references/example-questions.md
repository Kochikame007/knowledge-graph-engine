# Example agent queries and expansion strategy

## Common questions

- What APIs are exposed by the selected service?
- Which outgoing HTTP operations are invoked by the `getAccountList` implementation?
- Which of these operations are external and which have unresolved owners?
- What code location supports this call-site relationship?
- Which invocations execute only if SDS accounts are present?
- What business rules mention eligibility? Are they reported, source verified, or approved?
- What failure behavior is recorded, and what is still unknown?
- Which test cases are linked to that rule? Does the graph record only test existence, or actual passing test evidence? (POC: test existence only.)

Use `python scripts/kg_poc.py query --output <path> --node <id> --depth 3` for local exploration. If no relationship is returned, answer **not recorded / unknown**, not "does not exist." If asked to explain an edge, include its source references and verification state.

For a harness-ready bounded context bundle, use:

```bash
python scripts/kg_poc.py context --output <path> --node <id> --depth 3 --direction both --max-nodes 80 --max-edges 160 --max-chars 20000
```

The JSON response includes only reached nodes/edges and their referenced sources. `truncated` and `truncationReasons` must be checked before answering; a partial bundle is not evidence that omitted relationships do not exist.

## Agent context contract

A harness agent should receive a read-only JSON context package assembled from the graph:

```json
{
  "scope": {"appCode": "SB70", "project": "mutual-fund", "repoCommit": "..."},
  "traversal": {"root": "invocation:account-save-statistics", "depth": 3},
  "knowledge": {"nodes": [], "edges": [], "businessRuleDocuments": []},
  "sources": [],
  "truncated": false,
  "truncationReasons": []
}
```

The current `context` command implements bounded graph traversal and evidence packing, not persona behavior or access control. The context manager must filter by both scope and enterprise entitlements once real company data is used. Do not present this POC as implementing access control.

## Future migrations

1. Multiple repos for one project: use `repositories[]`, canonical IDs and a per-repo immutable commit selection. No simultaneous cross-repo claim until all revisions are pinned.
2. Multiple projects/app codes: add `Application`, `Department`, `Enterprise` nodes and an ownership registry. Keep cross-app dependencies as external references until resolved by evidence.
3. Branch awareness: use base snapshot + additions, modifications, and tombstones; an overlay must suppress removed edges. Do not mix snapshots by default.
4. Large-scale retrieval: add exact search and optional vector retrieval; the graph remains the relation/evidence layer. Authoritative documents remain separate.
5. Governance: approved enterprise standards, rule ownership, approval controls, policy engine, and immutable evidence/audit trail.

## POC success definition

Repeatable local scaffolding, one sample graph and Mermaid file, deterministic validation/query, no database or network dependency, no fabricated verified facts, no source changes, and an ontology demonstrably capable of future extensions.
