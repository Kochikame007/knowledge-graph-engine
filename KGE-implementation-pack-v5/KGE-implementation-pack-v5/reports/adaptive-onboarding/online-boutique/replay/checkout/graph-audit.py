"""Audit the published graph without either snapshot reader, then rehash pinned evidence."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

from kge_v5.evidence import SnapshotReader
from kge_v5.query import GraphQuery, TraversalBudget

root, source = map(Path, sys.argv[1:])
graph = json.loads((root / "published-graph.json").read_text(encoding="utf-8"))
checkout = json.loads((root / "replay.json").read_text(encoding="utf-8"))
baseline = json.loads((root.parent / "paylocalqe" / "published-graph.json").read_text(encoding="utf-8"))
pin = "c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712"
repo = "repo:c33e24cac738621ccd978c9ae1382d1c4995a903919a6e4e87cc49fb27998580"
operation_id = "semantic-operation:2071d5165d3ce164da881753babe83025a71dbb2c450f8b701dd04ef6b6bc3c1"
expected_extents = {
    ("src/checkoutservice/main.go", None, None),
    ("src/checkoutservice/main.go", 370, 372),
    ("src/checkoutservice/go.mod", None, None),
    ("src/checkoutservice/genproto/demo_grpc.pb.go", 1, 28),
    ("src/checkoutservice/genproto/demo_grpc.pb.go", 773, 800),
    ("protos/demo.proto", None, None),
}

with (patch.object(SnapshotReader, "read", side_effect=AssertionError("unexpected source read")) as read,
      patch.object(SnapshotReader, "_read", side_effect=AssertionError("unexpected blob read")) as blob):
    query = GraphQuery(graph, allowed=lambda *_: True)
    charge, = query.discover("Charge", kind="InterfaceOperation")["items"]
    assert charge["id"] == operation_id
    concepts = graph["concepts"]
    service = concepts[charge["ownerId"]]
    assert service["name"] == "PaymentService" and service["ownerId"] == repo
    inbound = query.traverse([operation_id], direction="incoming", edge_types=["INVOKES", "HAS_INVOCATION"],
                             budget=TraversalBudget(depth=2))
    assert not inbound["truncated"]
    invoke, = [edge for edge in inbound["assertions"] if edge["type"] == "INVOKES"]
    holds, = [edge for edge in inbound["assertions"] if edge["type"] == "HAS_INVOCATION"]
    binding, = [row for row in graph["bindings"].values() if row["referenceId"] == invoke["to"]]
    assert binding["targetId"] == invoke["resolvedTargetId"] == operation_id
    assert binding == checkout["binding"] and binding["approvalId"] == checkout["mappingApproval"]
    site = concepts[invoke["from"]]
    caller = concepts[holds["from"]]
    assert concepts[invoke["to"]]["kind"] == "ExternalReference"
    assert site["kind"] == "Invocation" and holds["to"] == site["id"] == invoke["callSite"]
    assert site["ownerId"] == caller["id"] and caller["kind"] == "CodeSymbol"
    assert caller["properties"]["symbol"] == "checkoutService.chargeCard"
    routes = query.paths(operation_id, caller["id"], direction="incoming",
                         edge_types=["INVOKES", "HAS_INVOCATION"], budget=TraversalBudget(depth=2))
    route, = routes["paths"]
    assert route["nodeIds"] == [operation_id, site["id"], caller["id"]]
    assert route["assertionIds"] == [invoke["id"], holds["id"]]
    assert route["directions"] == ["incoming", "incoming"]
    module = concepts[caller["ownerId"]]
    assert module["kind"] == "Module" and module["id"] == checkout["checkoutModule"] and module["ownerId"] == repo
    outward = query.traverse([site["id"]], direction="outgoing", edge_types=["INVOKES"],
                             budget=TraversalBudget(depth=1))
    assert not outward["truncated"] and outward["assertions"] == [invoke]
    handler_walk = query.traverse([operation_id], direction="incoming", edge_types=["IMPLEMENTS_OPERATION"],
                                  budget=TraversalBudget(depth=1))
    handler_edge, = handler_walk["assertions"]
    assert handler_edge == baseline["assertions"][handler_edge["id"]]
    assert concepts[handler_edge["from"]]["properties"]["symbol"] == "HipsterShopServer.ChargeServiceHandler"
    schemas = {}
    for edge in graph["assertions"].values():
        if edge["from"] == operation_id and edge["type"] in {"REQUEST_SCHEMA", "RESPONSE_SCHEMA"}:
            assert edge == baseline["assertions"][edge["id"]]
            schemas[edge["type"]] = concepts[edge["to"]]["name"]
    assert schemas == {"REQUEST_SCHEMA": "ChargeRequest", "RESPONSE_SCHEMA": "ChargeResponse"}
    assert read.call_count == blob.call_count == 0

citations = []
for identity in invoke["evidenceIds"]:
    citation = graph["evidence"][identity]
    path, first, last = (citation[key] for key in ("path", "startLine", "endLine"))
    expected_extents.remove((path, first, last))
    raw = subprocess.check_output(["git", "-C", str(source), "show", f"{pin}:{path}"])
    text = raw.decode().replace("\r\n", "\n").replace("\r", "\n")
    if first is not None:
        text = "\n".join(text.split("\n")[first - 1:last])
    assert hashlib.sha256(text.encode()).hexdigest() == citation["contentDigest"]
    if path.endswith("/main.go") and first is not None:
        assert "pb.NewPaymentServiceClient(cs.paymentSvcConn).Charge(ctx" in text
    citations.append({"path": path, "startLine": first, "endLine": last, "sha256": citation["contentDigest"]})
assert not expected_extents and len(citations) == 6
assert checkout["paymentFactsMatched"] == 6
assert checkout["noMapping"] == "unresolved" and checkout["unapprovedMapping"] == "ACCESS_DENIED"
assert checkout["rejectedEvidence"] == ["EVIDENCE_CHANGED", "ACCESS_DENIED"]
print(json.dumps({"graphSourceReads": 0, "charge": charge["id"], "caller": caller, "site": site,
                  "binding": binding, "outbound": invoke, "handler": handler_edge, "schemas": schemas,
                  "citations": citations}, indent=2))
