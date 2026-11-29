"""Exercise checkout proof and resolution using synthetic Go text."""
import json
from test_go_grpc_proof import CALLER, HEADER, STUB, PROTO, CONTRACT, OPERATION, REPO, fixture, bind, document
from kge_v5.source_witness import SourceProof
from kge_v5.semantic import project_review, asset_id
from kge_v5.reconcile import _assertion, _binding_candidates, _verified_rpc_targets

def proof(name, documents, witnesses, full, *, positive=False, expected=None):
    reader = lambda path: full
    native = SourceProof(documents, read_source=reader).check(witnesses[1])
    bindings, gaps = bind(documents, witnesses, read_source=reader) if expected != "missing evidence" else ({}, {})
    review = {
        "repositoryId": REPO, "evidence": {item["evidenceId"]: item for item in documents},
        "candidates": [{**row, "id": str(index), "outcome": "supported"}
                       for index, row in enumerate(witnesses)
                       if str(index) not in gaps and SourceProof(documents, read_source=reader).check(row) is None],
        "verificationProvenance": {"grpcConsumerTargets": bindings},
    }
    nodes, edges, _, _ = project_review(review, _assertion, registered_modules={"console": "module:console"})
    invocations = [edge for edge in edges.values() if edge["type"] == "INVOKES"]
    assert len(invocations) == int(positive), (name, native, bindings, gaps)
    results.append({"case": name, "native": native or "SUPPORTED", "trustedBindings": len(bindings),
                    "projectedTypedInvokes": len(invocations), "gaps": gaps})
    return nodes, invocations, review

results = []
nodes, invokes, review = proof("differentServiceAndCaller", *fixture(), positive=True)
invoke, = invokes
assert nodes[nodes[invoke["from"]]["ownerId"]]["properties"]["symbol"] == "shell.sync"
assert invoke["from"] == invoke["callSite"]
mapping = {"serviceKey": "lab.inventory.Mirror", "protocol": "rpc", "namespace": CONTRACT["namespace"],
           "repositoryId": REPO, "approvalId": "approval:fixture"}
constraints = _verified_rpc_targets({REPO: {"semanticReview": review}})
target = asset_id("operation", REPO, OPERATION)
for name, providers, targets, expected in (
    ("oneApprovedProvider", [mapping], constraints, target),
    ("noApprovedMapping", [], constraints, None),
    ("contradictoryProvedTarget", [mapping], {invoke["to"]: {"other"}}, None),
    ("ambiguousProviders", [mapping, {**mapping, "repositoryId": "repo:elsewhere"}], constraints, None),
):
    matches, unresolved = _binding_candidates(nodes, providers, witnessed_targets=targets)
    assert [row["targetId"] for row in matches] == ([expected] if expected else []), name
    assert bool(unresolved) is (expected is None)
    results.append({"case": name, "resolvedTarget": expected, "unresolved": bool(unresolved)})

variants = {
    "wrongGoPackage": {"caller": CALLER.replace("/console/wire", "/console/alternate")},
    "ambiguousAlias": {"caller": CALLER.replace('"context"', '"context"\n    pb "elsewhere.example/wire"')},
    "shadowedPackageBeforeCall": {"caller": CALLER.replace("    result, err :=", "    pb := other; result, err :=")},
    "otherConstructor": {"caller": CALLER.replace("pb.CreateMirror", "pb.OtherFactory")},
    "wrongCallerMethod": {"caller": CALLER.replace(").Refresh(", ").Remove(")},
    "stubsWithoutCaller": {"caller": CALLER.replace("pb.CreateMirror(s.connection).Refresh(ctx, &pb.RefreshRequest{Item: item})", "unrelated(ctx, item)")},
    "wrongGeneratedService": {"stub": STUB.replace(".Mirror/Refresh", ".Other/Refresh")},
    "wrongFullMethod": {"stub": STUB.replace("/Refresh", "/Remove")},
    "wrongGeneratedMessage": {"stub": STUB.replace("RefreshResponse", "OtherResponse")},
    "unprovedInvokeReceiver": {"stub": STUB.replace("c.connection.Invoke", "fallback.Invoke")},
    "reassignedInvokeReceiver": {"stub": STUB.replace("    err :=", "    c.connection = fallback\n    err :=")},
}
for name, options in variants.items():
    proof(name, *fixture(**options))
docs, witnesses, full = fixture()
proof("missingStubCitation", docs[:4] + docs[5:], witnesses, full, expected="missing evidence")
docs, witnesses, full = fixture()
docs[4]["startLine"] += 1
docs[4]["endLine"] += 1
proof("inertGeneratedBlockComment", docs, witnesses, HEADER + "/*\n" + STUB + "\n*/")
docs, witnesses, full = fixture()
docs.append(document("alternate", "alternate/mirror.proto", PROTO))
proof("multipleCanonicalWitnesses", docs, [*witnesses, {**witnesses[-1], "anchorEvidenceId": "alternate",
                                                      "evidenceIds": ["alternate"]}], full)
print(json.dumps(results, indent=2))
