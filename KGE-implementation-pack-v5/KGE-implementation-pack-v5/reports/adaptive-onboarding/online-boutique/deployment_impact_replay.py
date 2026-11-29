"""Publish and verify the frozen Online Boutique deployment-impact checklist offline."""

from argparse import ArgumentParser
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

from kge_v5.graph.publication import RevisionStore
from kge_v5.graph.query import GraphQuery, TraversalBudget
from kge_v5.proof.deployment_impact import prove_deployment
from kge_v5.sources.evidence import SnapshotReader
from kge_v5.sources.onboarding import SourceOnboarding
from kge_v5.sources.registry import RegistryError, _load
from kge_v5.sources.source import propose_source_scope


CHECKOUT = runpy.run_path(str(Path(__file__).with_name("checkout_consumer_replay.py")))
BUILD = ("BUILD_DEFINED_BY", "PRODUCES", "DECLARED_IMAGE_OF")
NETWORK = ("INVOKES", "CONFIGURED_TARGET", "SELECTS_WORKLOAD")
CHECKOUT_MANIFEST = "kubernetes-manifests/checkoutservice.yaml"
PAYMENT_MANIFEST = "kubernetes-manifests/paymentservice.yaml"


def build_path(query, module, workload):
    path, = query.paths(module, workload, edge_types=BUILD)["paths"]
    assert path["directions"] == ["outgoing"] * 3
    return path["assertionIds"]


def graph_only(graph, semantic):
    assert graph["ontologyVersion"] == "1.3"
    workload_by_name = {item["properties"]["resourceName"]: item["id"] for item in graph["concepts"].values()
                        if item["kind"] == "KubernetesDeployment"}
    caller_workload, backend_workload = (workload_by_name[name] for name in ("checkoutservice", "paymentservice"))
    operation = semantic["operation"]
    with (patch.object(SnapshotReader, "read", side_effect=AssertionError("query read source")) as reader,
          patch.object(SnapshotReader, "_read", side_effect=AssertionError("query read blob")) as blob):
        query = GraphQuery(graph, allowed=lambda *_: True)
        target, = query.paths(operation, backend_workload, direction="both", edge_types=NETWORK)["paths"]
        assert target["directions"] == ["incoming", "outgoing", "outgoing"]
        request, = query.traverse([operation], edge_types=["REQUEST_SCHEMA"],
                                  budget=TraversalBudget(depth=1))["assertions"]
        request_path, = query.paths(request["to"], backend_workload, direction="both",
                                    edge_types=("REQUEST_SCHEMA", *NETWORK), budget=TraversalBudget(depth=4))["paths"]
        assert request_path["assertionIds"] == [request["id"], *target["assertionIds"]]
        assert request_path["directions"] == ["incoming", *target["directions"]]
        new = [graph["assertions"][identity] for identity in target["assertionIds"][1:]]
        configured, selects = new
        assert configured["from"] == semantic["invocation"]["from"]
        assert configured["properties"] == {
            "claimClass": "declared", "environmentKey": "PAYMENT_SERVICE_ADDR",
            "address": "paymentservice:50051", "port": 50051, "protocol": "TCP",
        }
        assert selects["properties"] == {
            "claimClass": "declared", "port": 50051, "targetPort": 50051, "protocol": "TCP", "container": "server",
        }
        service = graph["concepts"][configured["to"]]
        assert service["properties"]["resourceName"] == "paymentservice"
        handler, = query.traverse([operation], direction="incoming", edge_types=["IMPLEMENTS_OPERATION"],
                                  budget=TraversalBudget(depth=1))["assertions"]
        backend_module = graph["concepts"][handler["from"]]["ownerId"]
        build_paths = [build_path(query, semantic["checkoutModule"], caller_workload),
                       build_path(query, backend_module, backend_workload)]
        for path, context, image in zip(build_paths, ("src/checkoutservice", "src/paymentservice"),
                                        ("checkoutservice", "paymentservice")):
            refs = [graph["assertions"][identity] for identity in path]
            assert [edge["type"] for edge in refs] == list(BUILD)
            assert graph["concepts"][refs[0]["to"]]["properties"]["context"] == context
            assert graph["concepts"][refs[1]["to"]]["properties"]["image"] == image
        blocked, = [key for key in configured["evidenceIds"] if graph["evidence"][key]["path"] == CHECKOUT_MANIFEST]
        restricted = GraphQuery(graph, allowed=lambda kind, key: (kind, key) != ("evidence", blocked))
        denied = restricted.traverse([operation], direction="both", edge_types=NETWORK)
        assert configured["id"] not in {item["id"] for item in denied["assertions"]}
        assert semantic["invocation"]["id"] in {item["id"] for item in denied["assertions"]}
        reader.assert_not_called()
        blob.assert_not_called()
    return {"networkPath": target, "requestSchemaPath": request_path, "buildPaths": build_paths, "handler": handler["id"],
            "deniedCitation": blocked, "graphSourceReads": 0}


def evidence_controls(root, graph, paths):
    auth, enterprise, repo, pin = (CHECKOUT[name] for name in ("AUTH", "ENTERPRISE", "REPO", "PIN"))
    workspace = root / "knowledge"
    registry = _load(workspace, enterprise)
    onboarding = SourceOnboarding(workspace, root / "source", enterprise)
    request = propose_source_scope(workspace, enterprise, repo, pin, **auth)
    approval = onboarding.approve(request, request["digest"], actor="reviewer", policy=CHECKOUT["policy"])
    key, = [key for key in paths if graph["evidence"][key]["path"] == PAYMENT_MANIFEST]
    controls = CHECKOUT["PAYMENT"]["rejected_evidence"](workspace, onboarding, approval, graph["evidence"][key])
    store = RevisionStore(root / "published", enterprise)
    contribution = store.review(store._pointer()["proposalId"], **auth)["contributions"][repo]
    scope, binding = onboarding.resume(approval, **auth)
    reader = SnapshotReader(workspace, scope, binding, **auth)
    checked_read = lru_cache(maxsize=96)(reader.read)
    denials = {}
    for code in ("EVIDENCE_MISSING", "EVIDENCE_CHANGED", "ACCESS_DENIED"):
        def read(locator):
            if locator.path == PAYMENT_MANIFEST:
                raise RegistryError(code)
            return checked_read(locator)

        with patch.object(reader, "read", side_effect=read):
            proof, _ = prove_deployment(reader, contribution, registry)
        assert len(proof["builds"]) == 2 and not proof["targets"]
        assert all("workload" not in item for item in proof["builds"])
        assert "DEPLOYMENT_MANIFEST_SET_UNPROVED" in proof["gaps"]
        denials[code] = proof["gaps"]
    mutations = [
        ("context", "skaffold.yaml", "context: src/paymentservice", "context: src/unregistered", (1, 1, 0)),
        ("image", PAYMENT_MANIFEST, "image: paymentservice", "image: other-image", (2, 1, 0)),
        ("connection", "src/checkoutservice/main.go", "&svc.paymentSvcConn, svc.paymentSvcAddr",
         "&svc.paymentSvcConn, svc.emailSvcAddr", (2, 0, 0)),
        ("address", CHECKOUT_MANIFEST, 'value: "paymentservice:50051"', 'value: "other:50051"', (2, 0, 0)),
        ("namespace", PAYMENT_MANIFEST, "kind: Service\nmetadata:\n  name: paymentservice",
         "kind: Service\nmetadata:\n  name: paymentservice\n  namespace: elsewhere", (2, 0, 0)),
        ("selector", PAYMENT_MANIFEST, "selector:\n    app: paymentservice", "selector:\n    app: other", (2, 1, 0)),
        ("duplicate-selector", "kubernetes-manifests/emailservice.yaml", "app: emailservice",
         "app: paymentservice", (2, 1, 0)),
        ("service-port", PAYMENT_MANIFEST, "\n    port: 50051\n", "\n    port: 50052\n", (2, 0, 0)),
        ("target-port", PAYMENT_MANIFEST, "targetPort: 50051", "targetPort: 50052", (2, 1, 0)),
        ("container-port", PAYMENT_MANIFEST, "containerPort: 50051", "containerPort: 50052", (2, 1, 0)),
        ("name-only", "skaffold.yaml", "    context: src/", "    context: unrelated/", (0, 0, 0)),
    ]
    mutated = {}
    for name, path, original, replacement, expected in mutations:
        def read(locator):
            text = checked_read(locator)
            if locator.path == path and locator.start_line is None:
                assert original in text
                return text.replace(original, replacement)
            return text

        with patch.object(reader, "read", side_effect=read):
            proof, _ = prove_deployment(reader, contribution, registry)
        actual = (len(proof["builds"]), len(proof["targets"]), sum("selection" in item for item in proof["targets"]))
        assert actual == expected and proof["gaps"], (name, actual, proof["gaps"])
        mutated[name] = {"builds": actual[0], "configuredTargets": actual[1],
                         "selections": actual[2], "gaps": proof["gaps"]}
    return {"citationRejection": controls, "manifestReadFailures": denials, "sourceMutations": mutated}


def replay(root, source, registry, reference):
    semantic = CHECKOUT["replay"](root, source, registry, reference)
    store = RevisionStore(root / "published", CHECKOUT["ENTERPRISE"])
    graph = store.published(actor="reader", policy=CHECKOUT["policy"])
    result = graph_only(graph, semantic)
    asserted = [identity for path in [*result["buildPaths"], result["networkPath"]["assertionIds"][1:]]
                for identity in path]
    citations = sorted({key for identity in asserted for key in graph["assertions"][identity]["evidenceIds"]})
    cache = {}
    for key in citations:
        record = graph["evidence"][key]
        path = record["path"]
        assert record["repositoryId"] == CHECKOUT["REPO"]
        if path not in cache:
            raw = subprocess.check_output(["git", "-C", str(source), "show", f"{CHECKOUT['PIN']}:{path}"])
            cache[path] = raw.decode().replace("\r\n", "\n").replace("\r", "\n")
        content = cache[path]
        if record["startLine"] is not None:
            content = "\n".join(content.split("\n")[record["startLine"] - 1:record["endLine"]])
        assert sha256(content.encode()).hexdigest() == record["contentDigest"], key
    controls = evidence_controls(root, graph, citations)
    return {**semantic, **result, "deploymentAssertions": asserted,
            "deploymentCitations": {key: graph["evidence"][key] for key in citations}, "evidenceControls": controls}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for argument in ("source", "registry", "reference"):
        parser.add_argument(argument, type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="kge-deploy-") as temporary:
        print(json.dumps(replay(Path(temporary), args.source.resolve(), args.registry.resolve(),
                                args.reference.resolve()), indent=2, sort_keys=True))
