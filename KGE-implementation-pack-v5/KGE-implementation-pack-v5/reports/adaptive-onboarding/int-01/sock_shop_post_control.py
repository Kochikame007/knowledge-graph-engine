"""Offline control for the Sock Shop POST provider and the existing graph binding boundary."""

import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

from kge_v5.graph.ontology import ModelError, _check_bindings
from kge_v5.graph.publication import RevisionStore
from kge_v5.graph.query import GraphQuery
from kge_v5.graph.reconcile import _binding_candidates
from kge_v5.orchestration.queue import IngestionQueue
from kge_v5.orchestration.runtime import IngestionRuntime
from kge_v5.proof.node_http_proof import DefaultAuthority, PostOptions, default_authority, post_options
from kge_v5.sources.evidence import EvidenceRegistry, Locator, SnapshotReader
from kge_v5.sources.onboarding import SourceOnboarding
from kge_v5.sources.registry import RegistryError, approve_registry, setup
from kge_v5.sources.source import LocalBinding, propose_source_scope


PINS = {
    "front-end": "52dee656f4423be041619bbb090205f912e00113",
    "carts": "f4e80051668c6a83359c41b03a27baefa590adc8",
    "microservices-demo": "9dff06fae4981921caec6a62393a6ebfce4b3e3f",
}
ENTERPRISE = "enterprise:sock-post-control"
CONTROLLER = "src/main/java/works/weave/socks/cart/controllers/ItemsController.java"
PROVIDER_PATH = "/carts/{customerId:.*}/items"
CALLER_TEMPLATE = "/carts/{custId}/items"
APPROVERS = {"approve_registry", "approve_source_scope", "approve_change"}


def policy(actor, operation, scope):
    if operation in {"model_egress", "generate_candidates", "verify_candidates"}:
        return False
    if operation in APPROVERS:
        return actor == "reviewer"
    if operation in {"publish_change", "publish_source_revision"}:
        return actor == "publisher"
    if operation == "read_revision":
        return actor == "reader"
    return actor == "operator"


def git(root, *args):
    return subprocess.check_output(["git", "-C", root, *args], text=True).strip()


def capture_caller_witnesses(reader):
    # These are independent locator captures for engineering review. The ranges
    # are not submitted as a call contribution or used to bypass its verifier.
    witnesses = (
        ("server.js", 11, 18, 'cart         = require("./api/cart")'),
        ("server.js", 48, 48, "app.use(cart);"),
        ("api/cart/index.js", 4, 9, 'endpoints = require("../endpoints")'),
        ("api/cart/index.js", 65, 75, 'app.post("/cart"'),
        ("api/cart/index.js", 82, 90, "request(options, function"),
        ("api/cart/index.js", 157, 157, "module.exports = app;"),
        ("api/endpoints.js", 4, 15, 'arg[0] == "--domain"'),
        ("api/endpoints.js", 17, 21, 'cartsUrl:      util.format("http://carts%s/carts", domain)'),
        ("package.json", 19, 29, '"request": "^2.72.0"'),
    )
    records = EvidenceRegistry()
    for path, first, last, witness in witnesses:
        locator = Locator(path, first, last)
        record = records.record(reader, locator)
        text = records.read_verified(reader, record)
        assert witness in text, (path, first, last)
        if first == 82:
            assert 'uri: endpoints.cartsUrl + "/" + custId + "/items"' in text and "method: 'POST'" in text
        print("caller witness", path, first, last, record["contentDigest"])

    callback_record = records.record(reader, Locator("api/cart/index.js", 82, 97))
    endpoint_record = records.record(reader, Locator("api/endpoints.js"))
    options = post_options(records.read_verified(reader, callback_record))
    assert options == PostOptions("request", "endpoints", "cartsUrl", "custId", "items"), options
    authority = default_authority(records.read_verified(reader, endpoint_record), options.endpoint_member)
    assert authority == DefaultAuthority("carts", "/carts"), authority
    print("native declaration checks", callback_record["contentDigest"], endpoint_record["contentDigest"])


def test_legacy_boundary(operation, other_operation, mapping, ontology_version):
    reference = {"id": "ref:post-control", "kind": "ExternalReference",
                 "properties": {"serviceKey": "carts", "method": "POST", "path": CALLER_TEMPLATE, "version": ""}}
    key = operation["id"]
    objects = {reference["id"]: reference, key: operation, other_operation["id"]: other_operation}
    bindings, unresolved = _binding_candidates(objects, [mapping])
    assert not bindings and unresolved == [{"referenceId": reference["id"], "state": "unresolved"}]
    forced = {"referenceId": reference["id"], "apiId": key, "approvalId": mapping["approvalId"]}
    try:
        _check_bindings(objects, {"binding:forced-control": forced}, ontology_version)
    except ModelError as error:
        assert error.code == "BINDING_CONFLICT", error
    else:
        raise AssertionError("A forced unequal-path binding passed the canonical validator")

    # Mechanics control using the same verbatim key. This is synthetic and does
    # not claim the Node expression independently supplies Spring's constraint.
    exact = {**reference, "properties": {**reference["properties"], "path": PROVIDER_PATH}}
    controls = {**objects, reference["id"]: exact}
    results, unresolved = _binding_candidates(controls, [mapping])
    assert len(results) == 1 and results[0]["apiId"] == key and not unresolved
    assert not _binding_candidates(controls, [])[0]
    assert not _binding_candidates(controls, [{**mapping, "repositoryId": "repo:front-end"}])[0]
    for update in ({"method": "GET"}, {"path": "/carts/{customerId:.*}/items/extra"}, {"version": "v2"}):
        wrong = {**exact, "properties": {**exact["properties"], **update}}
        assert not _binding_candidates({**controls, reference["id"]: wrong}, [mapping])[0]
    ambiguous = {**operation, "id": "api:duplicate-control"}
    assert not _binding_candidates({**controls, ambiguous["id"]: ambiguous}, [mapping])[0]
    print("legacy boundary: faithful template unresolved, forced binding denied, exact key and negatives passed")


def run(source_root, workspace):
    knowledge = workspace / "knowledge"
    knowledge.mkdir()
    operator = {"actor": "operator", "policy": policy}
    reviewer = {"actor": "reviewer", "policy": policy}
    proposal = setup(knowledge, {"enterpriseId": ENTERPRISE,
                                 "repositories": [{"id": "repo:" + name, "name": name,
                                                   "ownershipMode": "repository"} for name in PINS]}, **operator)
    approve_registry(knowledge, proposal, proposal["digest"], **reviewer)
    mapping_proposal = setup(knowledge, {"enterpriseId": ENTERPRISE, "providerMappings": [
        {"serviceKey": "carts", "repositoryId": "repo:carts"}]}, **operator)
    try:
        approve_registry(knowledge, mapping_proposal, mapping_proposal["digest"], **operator)
    except RegistryError as error:
        assert error.code == "ACCESS_DENIED", error
    else:
        raise AssertionError("Mapping proposer was allowed to approve")
    registry = approve_registry(knowledge, mapping_proposal, mapping_proposal["digest"], **reviewer)
    mapping, = registry["providerMappings"]
    print("disposable mapping", registry["revision"], mapping_proposal["digest"], mapping["approvalId"])

    store = RevisionStore(workspace / "published", ENTERPRISE)
    onboarding = SourceOnboarding(knowledge, workspace / "source-state", ENTERPRISE)
    runtime = IngestionRuntime(onboarding, IngestionQueue(workspace / "queue", knowledge, ENTERPRISE, store), store)
    approvals, readers = {}, {}
    reads_allowed = True

    def source_policy(actor, operation, scope):
        return (operation != "read_local_source" or reads_allowed) and policy(actor, operation, scope)

    for name, pin in PINS.items():
        root = source_root / name
        assert git(root, "rev-parse", "HEAD") == pin and not git(root, "status", "--porcelain"), name
        repo = "repo:" + name
        onboarding.bind(LocalBinding(repo, root), **operator)
        request = propose_source_scope(knowledge, ENTERPRISE, repo, pin, **operator)
        approvals[name] = onboarding.approve(request, request["digest"], **reviewer)
        scope, binding = onboarding.resume(approvals[name], **operator)
        readers[name] = SnapshotReader(knowledge, scope, binding, actor="operator", policy=source_policy)

    capture_caller_witnesses(readers["front-end"])
    plan = runtime.create([approvals["carts"]], mode="deterministic", timeout=120, **operator)
    pending, = runtime.run_next(plan["id"], [approvals["carts"]], **operator)["jobs"]
    assert pending["state"] == "AWAITING_APPROVAL", pending
    reviewed = store.review(pending["proposalId"], **operator)
    store.approve(reviewed["id"], reviewed["digest"], **reviewer)
    store.publish(reviewed["id"], actor="publisher", policy=policy)
    graph = store.published(actor="reader", policy=policy)
    post, = [item for item in graph["concepts"].values() if item["kind"] == "APIOperation"
             and item["properties"]["method"] == "POST" and item["properties"]["path"] == PROVIDER_PATH]
    assert post["ownerId"] == "repo:carts"
    delete, = [item for item in graph["concepts"].values() if item["kind"] == "APIOperation"
               and item["properties"]["method"] == "DELETE" and item["properties"]["path"] ==
               PROVIDER_PATH + "/{itemId:.*}"]
    assert not [item for item in graph["concepts"].values() if item["kind"] == "APIOperation"
                and item["properties"]["method"] == "GET" and item["properties"]["path"] == PROVIDER_PATH]
    test_legacy_boundary(post, delete, mapping, graph["ontologyVersion"])
    evidence, = [graph["evidence"][key] for key in post["evidenceIds"]]
    records = EvidenceRegistry()
    assert evidence["path"] == CONTROLLER and records.verify(readers["carts"], evidence)
    try:
        records.verify(readers["front-end"], evidence)
    except RegistryError as error:
        assert error.code == "EVIDENCE_CHANGED", error
    else:
        raise AssertionError("The provider citation verified on the wrong snapshot")

    reads_allowed = False
    try:
        records.verify(readers["carts"], evidence)
    except RegistryError as error:
        assert error.code == "ACCESS_DENIED", error
    else:
        raise AssertionError("The provider citation verified after source permission was revoked")

    with patch.object(SnapshotReader, "read", side_effect=AssertionError("graph-only source read")) as source_read, \
            patch.object(SnapshotReader, "for_model", side_effect=AssertionError("graph-only model read")) as model_read:
        query = GraphQuery(graph, allowed=lambda *_: True)
        targets = query.connections(post["id"], direction="outgoing")["items"]
        handler, = [row["neighborId"] for row in targets if row["assertion"]["type"] == "HANDLED_BY"]
        reverse = query.connections(handler, direction="incoming")["items"]
        assert any(row["neighborId"] == post["id"] and row["assertion"]["type"] == "HANDLED_BY" for row in reverse)
        assert graph["concepts"][handler]["properties"]["symbol"] == "addToCart"
        assert not graph["bindings"]
        assert source_read.call_count == model_read.call_count == 0

    reads_allowed = True
    later = setup(knowledge, {"enterpriseId": ENTERPRISE,
                              "repositories": [{"id": "repo:later-control", "name": "Later"}]}, **operator)
    approve_registry(knowledge, later, later["digest"], **reviewer)
    try:
        records.verify(readers["carts"], evidence)
    except RegistryError as error:
        assert error.code == "REGISTRY_STALE_BASE", error
    else:
        raise AssertionError("The provider citation verified through a stale source authorization")

    print(json.dumps({"revision": graph["revision"], "operation": post["id"], "handler": handler,
                      "evidenceDigest": evidence["contentDigest"], "crossRepositoryBinding": False}, sort_keys=True))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source_root", type=Path)
    args = cli.parse_args()
    with TemporaryDirectory(prefix="sock-post-control-") as scratch:
        run(args.source_root.resolve(), Path(scratch))
