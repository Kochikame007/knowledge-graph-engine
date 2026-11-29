"""Compare an ordinary generated client file with a Go test-only file."""
import json
from test_go_grpc_proof import bind, fixture, REPO, CONTRACT, OPERATION
from kge_v5.reconcile import _assertion, _binding_candidates, _verified_rpc_targets
from kge_v5.semantic import asset_id, project_review
from kge_v5.source_witness import SourceProof

def audit(name, *, stub_suffix=None, caller_suffix=None):
    docs, witnesses, full = fixture()
    for doc in docs:
        path = doc["path"]
        if stub_suffix and path.endswith("service_grpc.pb.go"):
            doc["path"] = path[:-3] + stub_suffix + ".go"
        if caller_suffix and path.endswith("/main.go"):
            doc["path"] = path[:-3] + caller_suffix + ".go"
    source = SourceProof(docs, read_source=lambda _: full)
    results = [source.check(row) or "SUPPORTED" for row in witnesses]
    trusted, gaps = bind(docs, witnesses, read_source=lambda _: full)
    review = {"repositoryId": REPO,
              "evidence": {row["evidenceId"]: row for row in docs},
              "candidates": [{**row, "id": str(i), "outcome": "supported"} for i, row in enumerate(witnesses)
                             if results[i] == "SUPPORTED" and str(i) not in gaps],
              "verificationProvenance": {"grpcConsumerTargets": trusted}}
    nodes, edges, _, _ = project_review(review, _assertion, registered_modules={"console": "module:console"})
    mapping = {"serviceKey": "lab.inventory.Mirror", "protocol": "rpc", "namespace": CONTRACT["namespace"],
               "repositoryId": REPO, "approvalId": "approval:fixture"}
    targets = _verified_rpc_targets({REPO: {"semanticReview": review}})
    resolved, _ = _binding_candidates(nodes, [mapping], witnessed_targets=targets)
    assert all(row["targetId"] == asset_id("operation", REPO, OPERATION) for row in resolved)
    return {"case": name, "paths": sorted({row["path"] for row in docs}), "native": results[:2],
            "trustedBindings": trusted, "projectedInvokes": sum(edge["type"] == "INVOKES" for edge in edges.values()),
            "resolvedCanonicalOperations": len(resolved)}

rows = [audit("ordinarySources"), audit("generatedClientOnlyInTestFile", stub_suffix="_test"),
        audit("callerOnlyInTestFile", caller_suffix="_test")]
assert rows[0]["projectedInvokes"] == 1 and rows[0]["resolvedCanonicalOperations"] == 1
print(json.dumps(rows, indent=2))
