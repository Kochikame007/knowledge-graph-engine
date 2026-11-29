"""Compare compact legacy Go build markers at both source boundaries."""
import json
from test_go_grpc_proof import CALLER, HEADER, bind, fixture
from kge_v5.reconcile import _assertion, _binding_candidates, _verified_rpc_targets
from kge_v5.semantic import project_review
from kge_v5.source_witness import SourceProof

def observe(placement, directive):
    if placement == "caller":
        docs, witnesses, full = fixture(caller=directive + "\n\n" + CALLER)
        site = docs[1]
        site["startLine"] += 2
        site["endLine"] += 2
        site["text"] = docs[0]["text"].splitlines()[site["startLine"] - 1]
    else:
        docs, witnesses, full = fixture(header=directive + "\n\n" + HEADER)
    source = SourceProof(docs, read_source=lambda _: full)
    proof = [source.check(row) or "SUPPORTED" for row in witnesses]
    bindings, gaps = bind(docs, witnesses, read_source=lambda _: full)
    review = {"repositoryId": "repo:monorepo", "evidence": {row["evidenceId"]: row for row in docs},
              "candidates": [{**row, "id": str(index), "outcome": "supported"}
                             for index, row in enumerate(witnesses) if proof[index] == "SUPPORTED" and str(index) not in gaps],
              "verificationProvenance": {"grpcConsumerTargets": bindings}}
    nodes, edges, _, _ = project_review(review, _assertion, registered_modules={"console": "module:console"})
    mapping = {"serviceKey": "lab.inventory.Mirror", "protocol": "rpc", "namespace": "lab.inventory",
               "repositoryId": "repo:monorepo", "approvalId": "approval:fixture"}
    witnessed = _verified_rpc_targets({"repo:monorepo": {"semanticReview": review}})
    resolved, _ = _binding_candidates(nodes, [mapping], witnessed_targets=witnessed)
    return {"placement": placement, "directive": directive, "native": proof[:2], "trustedBindings": len(bindings),
            "projectedInvokes": sum(row["type"] == "INVOKES" for row in edges.values()),
            "resolvedCanonicalOperations": len(resolved)}

rows = [observe(placement, directive) for directive in ("// +build integration", "//+build integration")
        for placement in ("caller", "stub")]
assert [row["projectedInvokes"] for row in rows[:2]] == [0, 0]
print(json.dumps(rows, indent=2))
