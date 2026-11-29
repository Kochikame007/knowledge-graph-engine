"""Publish and query the approved payment-handler proof with local scripted roles."""

from argparse import ArgumentParser
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import runpy
import shutil
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

from kge_v5.agents import RoleAdapter
from kge_v5.evidence import EvidenceRegistry, SnapshotReader
from kge_v5.execution import AdapterFactory
from kge_v5.lifecycle import GuidedSessions, preflight
from kge_v5.onboarding import SourceOnboarding
from kge_v5.publication import RevisionStore
from kge_v5.query import GraphQuery, TraversalBudget
from kge_v5.queue import IngestionQueue
from kge_v5.registry import RegistryError, _load
from kge_v5.runtime import IngestionRuntime
from kge_v5.semantic import asset_id
from kge_v5.source import LocalBinding, propose_source_scope


PIN = "c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712"
TREE = "a74a104f4f41aad8d50bbb479c1313f4b08dfbbc"
REPO = "repo:c33e24cac738621ccd978c9ae1382d1c4995a903919a6e4e87cc49fb27998580"
ENTERPRISE = "enterprise:benchmark"
MODULE_PATH = "src/paymentservice"
SHARED = "protos/demo.proto"
SERVER, START, LOCAL = (f"{MODULE_PATH}/{name}" for name in ("server.js", "index.js", "proto/demo.proto"))
SYMBOL = "HipsterShopServer.ChargeServiceHandler"
CONTRACT = {"namespace": "hipstershop", "name": "PaymentService", "version": ""}
OPERATION = {**CONTRACT, "operation": "Charge"}
ORIGIN = "https://github.com/GoogleCloudPlatform/microservices-demo"


def policy(actor, operation, scope):
    if operation == "approve_change" or operation == "approve_source_scope":
        return actor == "reviewer"
    if operation in {"publish_change", "publish_source_revision"}:
        return actor == "publisher"
    if operation == "read_revision":
        return actor == "reader"
    if operation == "model_egress":
        return actor == "operator" and scope in {(ENTERPRISE, REPO, PIN, "offline-generation"),
                                                 (ENTERPRISE, REPO, PIN, "offline-verification")}
    return actor == "operator"


AUTH = {"actor": "operator", "policy": policy}


def read(path, line=None):
    return {"tool": "read", "args": {"path": path, **({"startLine": line, "endLine": line} if line else {})}}


def claim(kind, attrs, feedback, *, anchor):
    return {"kind": kind, "attributes": attrs, "observationIds": [item["observationId"] for item in feedback],
            "anchorObservationId": anchor["observationId"]}


def responder(role, trace):
    def respond(packet):
        assert packet["role"] == ("adaptive-planner" if role == "generation" else "adaptive-verifier")
        scope = packet["requirement"]["scope"]
        plan = {"requirementId": packet["requirement"]["requirementId"], "status": "DEFER", "actions": []}
        trace[role, scope] += 1
        feedback = [(row["action"]["args"], row["result"]) for row in packet["feedback"]]
        field = "candidates" if role == "generation" else "witnesses"
        if scope == ".":
            if not feedback:
                return {**plan, "status": "CONTINUE", "actions": [read(SHARED)]}
            (_, source), = feedback
            contract = re.search(r"service PaymentService\s*\{[^}]*\}", source["text"])[0]
            request, response = re.search(r"rpc Charge\s*\(\s*(\w+)\s*\)\s*returns\s*\(\s*(\w+)", contract).groups()
            refs = {"request": {"name": request, "version": ""}, "response": {"name": response, "version": ""}}
            rows = [claim("interface", CONTRACT, [source], anchor=source),
                    claim("operation", {**OPERATION, **refs}, [source], anchor=source)]
            for name in (request, response):
                rows.append(claim("schema", {**CONTRACT, "name": name}, [source], anchor=source))
            return {**plan, "status": "SUBMIT", field: rows}
        if scope == MODULE_PATH:
            if not feedback:
                return {**plan, "status": "CONTINUE", "actions": [read(path) for path in (START, SERVER, LOCAL)]}
            if len(feedback) == 3:
                server = next(source for args, source in feedback if args["path"] == SERVER)
                line, = [number for number, text in enumerate(server["text"].splitlines(), 1)
                         if re.match(r"^\s*static ChargeServiceHandler\(", text)]
                return {**plan, "status": "CONTINUE", "actions": [read(SERVER, line)]}
            anchor, = [source for args, source in feedback if "startLine" in args]
            return {**plan, "status": "SUBMIT", field: [
                claim("implementation", {**OPERATION, "symbol": SYMBOL}, [source for _, source in feedback],
                      anchor=anchor)]}
        return plan
    return respond


def rejected_evidence(workspace, onboarding, approval, citation):
    scope, binding = onboarding.resume(approval, **AUTH)
    allow_source = True

    def source_policy(actor, operation, scope):
        return (allow_source or operation != "read_local_source") and policy(actor, operation, scope)

    reader = SnapshotReader(workspace, scope, binding, actor="operator", policy=source_policy)
    registry = EvidenceRegistry()
    assert registry.verify(reader, citation)
    stale = {**citation, "snapshotId": "snap:" + "0" * 64}
    with patch("kge_v5.evidence._git", side_effect=AssertionError("rejected evidence read source")):
        try:
            registry.verify(reader, stale)
        except RegistryError as error:
            assert error.code == "EVIDENCE_CHANGED"
        else:
            raise AssertionError("stale binding evidence was accepted")
        allow_source = False
        try:
            registry.verify(reader, citation)
        except RegistryError as error:
            assert error.code == "ACCESS_DENIED"
        else:
            raise AssertionError("binding evidence remained readable after revocation")
    return ["EVIDENCE_CHANGED", "ACCESS_DENIED"]


def replay(root, source, approved_registry, reference):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(source), *args], timeout=15)

    assert git("rev-parse", "HEAD").decode().strip() == PIN
    assert git("rev-parse", "HEAD^{tree}").decode().strip() == TREE
    assert git("status", "--porcelain") == b""
    workspace = root / "knowledge"
    (workspace / "config").mkdir(parents=True)
    shutil.copyfile(approved_registry, workspace / "config" / "scope.json")
    registry = _load(workspace, ENTERPRISE)
    payment, = [item for item in registry["modules"]
                if item["sourcePath"] == MODULE_PATH and item["repositoryId"] == REPO]
    module = payment["id"]
    store = RevisionStore(root / "published", ENTERPRISE)
    queue = IngestionQueue(root / "queue", workspace, ENTERPRISE, store)
    onboarding = SourceOnboarding(workspace, root / "source", ENTERPRISE)
    guided = GuidedSessions(root / "sessions", workspace, ENTERPRISE, queue)
    trace = Counter()
    roles = {role: (lambda role=role: RoleAdapter(
        "scripted-" + role, "offline-" + role, responder(role, trace), adaptive_only=True))
             for role in ("generation", "verification")}
    runtime = IngestionRuntime(onboarding, queue, store, adapter_factory=AdapterFactory({"scripted": roles}))
    onboarding.bind(LocalBinding(REPO, source, expected_origin=ORIGIN), **AUTH)
    proposal = propose_source_scope(workspace, ENTERPRISE, REPO, PIN, **AUTH)
    approval = onboarding.approve(proposal, proposal["digest"], actor="reviewer", policy=policy)
    session = guided.save({
        "mode": "adaptive", "profile": "scripted", "objective": "Verify static service registrations",
        "sources": [{"location": str(source), "repositoryId": REPO, "commit": PIN}],
        "knowledgeRequirements": [{"category": "api", "format": ".proto", "repositoryId": REPO}],
        "limits": {"timeout": 120},
    }, **AUTH)
    ready = preflight(session, [approval], runtime, policy_version="payment-handler-offline", **AUTH)
    assert ready["readyForGeneration"], ready["checks"]
    saved = guided.save_readiness(session, ready, **AUTH)
    result = guided.run(saved, ready["planDigest"], runtime, policy_version="payment-handler-offline", **AUTH)
    assert result["state"] == "AWAITING_APPROVAL"
    reviewed = store.review(result["proposalId"], **AUTH)
    try:
        store.publish(reviewed["id"], actor="publisher", policy=policy)
    except RegistryError as error:
        assert error.code == "APPROVAL_REQUIRED"
    else:
        raise AssertionError("publication requires separate approval")
    store.approve(reviewed["id"], reviewed["digest"], actor="reviewer", policy=policy)
    active = store.publish(reviewed["id"], actor="publisher", policy=policy)
    expected_operation = asset_id("operation", REPO, OPERATION)
    with patch.object(SnapshotReader, "read", side_effect=AssertionError("graph query read source")) as guard:
        graph = store.published(actor="reader", policy=policy)
        query = GraphQuery(graph, allowed=lambda *_: True)
        actual, = query.discover("Charge", kind="InterfaceOperation")["items"]
        assert actual["id"] == expected_operation
        route = query.traverse([actual["id"]], direction="incoming", edge_types=["IMPLEMENTS_OPERATION"],
                               budget=TraversalBudget(depth=1))
        handlers = [item for item in route["concepts"] if item["kind"] == "CodeSymbol"]
        assert len(handlers) == 1, [item["id"] for item in route["concepts"]]
        handler, = handlers
        edge, = route["assertions"]
        assert handler["properties"]["symbol"] == SYMBOL and handler["ownerId"] == module
        assert (edge["from"], edge["to"]) == (handler["id"], expected_operation)
        predicate = ("REQUEST_SCHEMA", "RESPONSE_SCHEMA")
        schema_edges = [item for item in graph["assertions"].values()
                        if item["from"] == expected_operation and item["type"] in predicate]
        assert {item["type"] for item in schema_edges} == set(predicate)
        assert {graph["concepts"][item["to"]]["name"] for item in schema_edges} == {"ChargeRequest", "ChargeResponse"}
        guard.assert_not_called()
    citations = [graph["evidence"][key] for key in edge["evidenceIds"]]
    assert {citation["path"] for citation in citations} == {SHARED, LOCAL, SERVER, START}
    for citation in citations:
        text = git("show", f"{PIN}:{citation['path']}").decode().replace("\r\n", "\n").replace("\r", "\n")
        if citation["startLine"] is not None:
            text = "\n".join(text.split("\n")[citation["startLine"] - 1:citation["endLine"]])
        assert hashlib.sha256(text.encode()).hexdigest() == citation["contentDigest"]
        assert citation["repositoryId"] == REPO and citation["snapshotId"] == reviewed["contributions"][REPO]["snapshotId"]
    comparator = runpy.run_path(str(Path(__file__).parent.with_name("bench-02r") / "compare.py"))
    scores = comparator["compare"](graph, json.loads(reference.read_text(encoding="utf-8")),
                                  blob=comparator["checkout_reader"]([f"{REPO}={source}"]))["families"]
    matched = sum(len(family["matched"]) for family in scores.values())
    denominator = sum(family["referenceDenominator"] for family in scores.values())
    assert matched == denominator == 6, (matched, denominator)
    anchor, = [citation for citation in citations if citation["path"] == SERVER and citation["startLine"]]
    rejections = rejected_evidence(workspace, onboarding, approval, anchor)
    return {"revision": active["revision"], "registryRevision": registry["revision"], "sourceCommit": PIN,
            "operation": expected_operation, "handler": handler["id"], "module": module, "relationship": edge,
            "citations": [{key: citation[key] for key in ("path", "startLine", "endLine", "contentDigest")}
                          for citation in citations], "graphSourceReads": 0, "paymentFacts": [matched, denominator],
            "rejectedEvidence": rejections,
            "publication": {"earlyPublish": "APPROVAL_REQUIRED", "reviewer": "reviewer", "publisher": "publisher"},
            "scriptedAttempts": [{"role": role, "scope": scope, "calls": count}
                                 for (role, scope), count in sorted(trace.items())]}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("approved_registry", type=Path)
    parser.add_argument("--reference", type=Path, default=Path(__file__).parent.with_name("bench-02r")
                        / "online-boutique-payment-reference.json")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="kge-payment-") as tmp:
        print(json.dumps(replay(Path(tmp), args.source.resolve(), args.approved_registry.resolve(), args.reference),
                         indent=2))
