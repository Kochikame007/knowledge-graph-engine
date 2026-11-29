"""Reproduce the offline GATE-01 checkout invocation through governed publication."""

from argparse import ArgumentParser
from collections import Counter
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

from kge_v5.agents import RoleAdapter
from kge_v5.evidence import SnapshotReader
from kge_v5.execution import AdapterFactory
from kge_v5.lifecycle import GuidedSessions, preflight
from kge_v5.onboarding import SourceOnboarding
from kge_v5.publication import RevisionStore
from kge_v5.query import GraphQuery, TraversalBudget
from kge_v5.queue import IngestionQueue
from kge_v5.reconcile import _binding_candidates, _verified_rpc_targets
from kge_v5.registry import RegistryError, _load, approve_registry, setup
from kge_v5.runtime import IngestionRuntime
from kge_v5.semantic import asset_id
from kge_v5.source import propose_source_scope


PAYMENT = runpy.run_path(str(Path(__file__).with_name("payment_handler_replay.py")))
PIN, REPO, ENTERPRISE = (PAYMENT[key] for key in ("PIN", "REPO", "ENTERPRISE"))
CHECKOUT = "src/checkoutservice"
MAIN, MOD, STUB = (f"{CHECKOUT}/{name}" for name in ("main.go", "go.mod", "genproto/demo_grpc.pb.go"))
SYMBOL = "checkoutService.chargeCard"
OPERATION = PAYMENT["OPERATION"]
MAPPING = {"serviceKey": "hipstershop.PaymentService", "protocol": "rpc", "namespace": "hipstershop",
           "repositoryId": REPO}
REFERENCE = {**OPERATION, "serviceKey": MAPPING["serviceKey"], "protocol": "rpc"}


def policy(actor, operation, scope):
    if operation == "approve_registry":
        return actor == "fixture-reviewer"
    if operation == "propose_registry":
        return actor == "fixture-proposer"
    return PAYMENT["policy"](actor, operation, scope)


AUTH = {"actor": "operator", "policy": policy}


def read(path, first, last):
    return {"tool": "read", "args": {"path": path, "startLine": first, "endLine": last}}


def responder(role, trace):
    payment = PAYMENT["responder"](role, trace)

    def respond(packet):
        requirement = packet["requirement"]
        if requirement["category"] == "api":
            return payment(packet)
        plan = {"requirementId": requirement["requirementId"], "status": "DEFER", "actions": []}
        if requirement["scope"] != CHECKOUT:
            return plan
        trace[role, CHECKOUT] += 1
        feedback = packet["feedback"]
        if not feedback:
            return {**plan, "status": "CONTINUE", "actions": [
                PAYMENT["read"](MAIN), PAYMENT["read"](MOD), read(STUB, 1, 28)]}
        if len(feedback) == 3:
            return {**plan, "status": "CONTINUE", "actions": [read(MAIN, 370, 372), read(STUB, 773, 800)]}
        results = [item["result"] for item in feedback]
        site, = [item["result"] for item in feedback if item["action"]["args"] == read(MAIN, 370, 372)["args"]]
        field = "candidates" if role == "generation" else "witnesses"
        claim = PAYMENT["claim"]
        return {**plan, "status": "SUBMIT", field: [claim("reference", REFERENCE, results, anchor=site),
                                                   claim("invoke", {**REFERENCE, "symbol": SYMBOL}, results, anchor=site)]}

    return respond


def graph_checks(graph, registry, source):
    expected = asset_id("operation", REPO, OPERATION)
    owner, = [row["id"] for row in registry["modules"] if row["repositoryId"] == REPO and row["sourcePath"] == CHECKOUT]
    with (patch.object(SnapshotReader, "read", side_effect=AssertionError("graph read source")) as read_guard,
          patch.object(SnapshotReader, "_read", side_effect=AssertionError("graph read source")) as blob_guard):
        query = GraphQuery(graph, allowed=lambda *_: True)
        operation, = query.discover("Charge", kind="InterfaceOperation")["items"]
        assert operation["id"] == expected
        result = query.traverse([expected], direction="incoming", edge_types=["INVOKES", "HAS_INVOCATION"],
                                budget=TraversalBudget(depth=2))
        invoke, = [edge for edge in result["assertions"] if edge["type"] == "INVOKES"]
        caller, = [node for node in result["concepts"] if node["kind"] == "CodeSymbol"]
        assert caller["ownerId"] == owner and caller["properties"]["symbol"] == SYMBOL
        assert invoke["resolvedTargetId"] == expected and invoke["from"] == invoke["callSite"]
        holds, = [edge for edge in result["assertions"] if edge["type"] == "HAS_INVOCATION"]
        assert (holds["from"], holds["to"]) == (caller["id"], invoke["from"])
        binding, = [row for row in graph["bindings"].values() if row["referenceId"] == invoke["to"]]
        outbound = query.traverse([invoke["from"]], direction="outgoing", edge_types=["INVOKES"],
                                  budget=TraversalBudget(depth=1))
        assert outbound["assertions"] == [invoke]
        handler = query.traverse([expected], direction="incoming", edge_types=["IMPLEMENTS_OPERATION"],
                                 budget=TraversalBudget(depth=1))
        handlers = [node["properties"]["symbol"] for node in handler["concepts"] if node["kind"] == "CodeSymbol"]
        assert handlers == [PAYMENT["SYMBOL"]]
        schema = {edge["type"]: graph["concepts"][edge["to"]]["name"] for edge in graph["assertions"].values()
                  if edge["from"] == expected and edge["type"] in {"REQUEST_SCHEMA", "RESPONSE_SCHEMA"}}
        assert schema == {"REQUEST_SCHEMA": "ChargeRequest", "RESPONSE_SCHEMA": "ChargeResponse"}
        read_guard.assert_not_called()
        blob_guard.assert_not_called()

    citations = [graph["evidence"][key] for key in invoke["evidenceIds"]]
    assert {(item["path"], item["startLine"], item["endLine"]) for item in citations} == {
        (MAIN, None, None), (MAIN, 370, 372), (MOD, None, None), (STUB, 1, 28), (STUB, 773, 800),
        (PAYMENT["SHARED"], None, None)}
    for item in citations:
        blob = subprocess.check_output(["git", "-C", str(source), "show", f"{PIN}:{item['path']}"])
        text = blob.decode().replace("\r\n", "\n").replace("\r", "\n")
        if item["startLine"] is not None:
            text = "\n".join(text.split("\n")[item["startLine"] - 1:item["endLine"]])
        assert hashlib.sha256(text.encode()).hexdigest() == item["contentDigest"]
    return {"operation": expected, "checkoutModule": owner, "caller": caller["id"], "invocation": invoke,
            "binding": binding, "citations": citations, "graphSourceReads": 0}


def replay(root, source, approved_registry, reference):
    baseline = PAYMENT["replay"](root, source, approved_registry, reference)
    assert baseline["revision"] == "rev:f5ebad9f5cde52d94b17a771bba44b3193b72c5840d49647b9251aef0f3cb34b"
    workspace = root / "knowledge"
    assert not _load(workspace, ENTERPRISE).get("providerMappings")
    mapping = setup(workspace, {"enterpriseId": ENTERPRISE, "providerMappings": [MAPPING]},
                    actor="fixture-proposer", policy=policy)
    try:
        approve_registry(workspace, mapping, mapping["digest"], actor="fixture-proposer", policy=policy)
    except RegistryError as error:
        assert error.code == "ACCESS_DENIED"
    else:
        raise AssertionError("unapproved mapping activated")
    registry = approve_registry(workspace, mapping, mapping["digest"], actor="fixture-reviewer", policy=policy)
    receipt, = [row["approvalId"] for row in registry["providerMappings"]]
    checkout_scope, = [row["id"] for row in registry["modules"]
                       if row["repositoryId"] == REPO and row["sourcePath"] == CHECKOUT]
    store = RevisionStore(root / "published", ENTERPRISE)
    previous = store.published(actor="reader", policy=policy)
    queue = IngestionQueue(root / "queue", workspace, ENTERPRISE, store)
    onboard = SourceOnboarding(workspace, root / "source", ENTERPRISE)
    guided = GuidedSessions(root / "sessions", workspace, ENTERPRISE, queue)
    trace = Counter()
    roles = {role: (lambda role=role: RoleAdapter(
        "checkout-" + role, "offline-" + role, responder(role, trace), adaptive_only=True))
             for role in ("generation", "verification")}
    runtime = IngestionRuntime(onboard, queue, store, adapter_factory=AdapterFactory({"checkout": roles}))
    source_proposal = propose_source_scope(workspace, ENTERPRISE, REPO, PIN, **AUTH)
    approv = onboard.approve(source_proposal, source_proposal["digest"], actor="reviewer", policy=policy)
    session = guided.save({
        "mode": "adaptive", "profile": "checkout", "objective": "Verify checkout invocation and provider binding",
        "sources": [{"location": str(source), "repositoryId": REPO, "commit": PIN}],
        "knowledgeRequirements": [{"category": "api", "format": ".proto", "repositoryId": REPO},
                                  {"category": "call", "format": ".go", "repositoryId": REPO,
                                   "scopeId": checkout_scope}],
        "limits": {"timeout": 180},
    }, **AUTH)
    ready = preflight(session, [approv], runtime, policy_version="checkout-consumer-offline", **AUTH)
    assert ready["readyForGeneration"], ready["checks"]
    saved = guided.save_readiness(session, ready, **AUTH)
    result = guided.run(saved, ready["planDigest"], runtime, policy_version="checkout-consumer-offline", **AUTH)
    assert result["state"] == "AWAITING_APPROVAL", result
    reviewed = store.review(result["proposalId"], **AUTH)
    contribution = reviewed["contributions"][REPO]
    if not any(item["type"] == "INVOKES" and item.get("semanticSchema")
               for item in reviewed["graph"]["assertions"].values()):
        assessment = contribution.get("adaptiveAssessment", {}).get("requirements", [])
        checkout = [row for row in assessment if row["scope"] == CHECKOUT]
        raise AssertionError({"checkoutTrace": dict(trace), "checkoutAssessment": checkout,
                              "proof": contribution.get("semanticReview", {}).get("verificationProvenance", {})})
    try:
        store.publish(reviewed["id"], actor="publisher", policy=policy)
    except RegistryError as error:
        assert error.code == "APPROVAL_REQUIRED"
    else:
        raise AssertionError("publication requires separate approval")
    store.approve(reviewed["id"], reviewed["digest"], actor="reviewer", policy=policy)
    active = store.publish(reviewed["id"], actor="publisher", policy=policy)
    graph = store.published(actor="reader", policy=policy)
    assert store._graph(baseline["revision"]) == previous
    result = graph_checks(graph, registry, source)
    constraints = _verified_rpc_targets(reviewed["contributions"])
    unbound, unresolved = _binding_candidates(graph["concepts"], (), witnessed_targets=constraints)
    reference_id = result["binding"]["referenceId"]
    assert not unbound and {"referenceId": reference_id, "state": "unresolved"} in unresolved
    anchor, = [item for item in result["citations"] if item["path"] == MAIN and item["startLine"] == 370]
    rejected = PAYMENT["rejected_evidence"](workspace, onboard, approv, anchor)
    comparator = runpy.run_path(str(Path(__file__).parent.with_name("bench-02r") / "compare.py"))
    scores = comparator["compare"](graph, json.loads(reference.read_text(encoding="utf-8")),
                                   blob=comparator["checkout_reader"]([f"{REPO}={source}"]))["families"]
    assert sum(len(family["matched"]) for family in scores.values()) == 6
    return {**result, "baselineRevision": baseline["revision"], "revision": active["revision"], "source": PIN,
            "registryRevision": registry["revision"], "mappingProposal": mapping["digest"], "mappingApproval": receipt,
            "noMapping": "unresolved", "unapprovedMapping": "ACCESS_DENIED", "rejectedEvidence": rejected,
            "paymentFactsMatched": 6}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("registry", type=Path)
    parser.add_argument("reference", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="kge-checkout-") as temporary:
        print(json.dumps(replay(Path(temporary), args.source.resolve(), args.registry.resolve(), args.reference.resolve()),
                         indent=2))
