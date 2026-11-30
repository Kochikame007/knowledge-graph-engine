"""Replay the third-repository declaration alongside the accepted HTTP path."""

import argparse
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import guided_http_control as http
from kge_v5.graph.query import GraphQuery
from kge_v5.proof.deployment_declaration import DeploymentDeclarationProfile


REPO = "repo:microservices-demo"
DIRECTORY = "deploy/kubernetes/manifests"
README = "deploy/kubernetes/README.md"
SERVICE = DIRECTORY + "/02-carts-svc.yml"
WORKLOAD = DIRECTORY + "/01-carts-dep.yaml"
NAMESPACE = DIRECTORY + "/00-sock-shop-ns.yaml"
TREE = "1d3456f042c2c42dad917c2c099ae4bca40e18a9"
CONTROLS = ("missing-member", "wrong-digest", "malformed", "wrong-port", "wrong-protocol", "duplicate-service",
            "overlap-service", "second-workload", "overlap-workload", "distinct-namespace", "irrelevant",
            "readme-visible", "readme-comment", "readme-code")
POSITIVE = {None, "distinct-namespace", "irrelevant", "readme-visible"}


def fixture(root, pinned, control):
    original = pinned / "microservices-demo"
    commit = http.PINS["microservices-demo"]
    source = original
    if control is not None:
        source = root / "declarations"
        docs = {path: http.git_blob(original, commit, path) for path in (README, SERVICE, WORKLOAD, NAMESPACE)}
        sibling = DIRECTORY + "/99-competitor.yaml"
        if control == "wrong-port":
            docs[SERVICE] = docs[SERVICE].replace("targetPort: 80", "targetPort: 81")
        elif control == "wrong-protocol":
            docs[SERVICE] = docs[SERVICE].replace("targetPort: 80", "targetPort: 80\n    protocol: UDP")
        elif control == "malformed":
            docs[sibling] = "unsupported: [\n"
        elif control == "duplicate-service":
            docs[sibling] = docs[SERVICE]
        elif control == "overlap-service":
            docs[sibling] = docs[SERVICE].replace("  namespace: sock-shop\n", "")
        elif control.startswith("readme-"):
            link = "[Manifests](manifests/)"
            docs[README] = {"readme-visible": link + "\n", "readme-comment": f"<!-- {link} -->\n",
                            "readme-code": f"```markdown\n{link}\n```\n"}[control]
        elif control in {"second-workload", "overlap-workload", "distinct-namespace", "irrelevant"}:
            mutated = docs[WORKLOAD].replace("name: carts", "name: alternate", 1)
            if control == "overlap-workload":
                mutated = mutated.replace("  namespace: sock-shop\n", "")
            if control == "distinct-namespace":
                mutated = mutated.replace("namespace: sock-shop", "namespace: elsewhere")
            if control == "irrelevant":
                mutated = mutated.replace("name: carts", "name: alternate")
            docs[sibling] = mutated
        commit = http.pin(source, docs)
    tree = http.git(source, "rev-parse", f"{commit}:{DIRECTORY}")
    paths = http.git(source, "ls-tree", "-r", "--name-only", commit, "--", DIRECTORY).splitlines()
    if control is None:
        assert tree == TREE and len(paths) == 29
    if control == "missing-member":
        paths.remove(NAMESPACE)
    members = tuple((path, "0" * 64 if path == SERVICE and control == "wrong-digest" else
                     sha256(http.git_blob(source, commit, path).encode()).hexdigest()) for path in sorted(paths))
    profile = DeploymentDeclarationProfile(http.PINNED_ENTERPRISE, REPO, commit, DIRECTORY, tree, README,
                                           sha256(http.git_blob(source, commit, README).encode()).hexdigest(),
                                           members, "sock-shop", "carts", "carts", 80)
    return source, profile


def check(graph, profile, control):
    declarations = [node for node in graph["concepts"].values() if node["kind"] in
                    {"KubernetesService", "KubernetesDeployment"}]
    selection = [row for row in graph["assertions"].values() if row["type"] == "SELECTS_WORKLOAD"]
    assert bool(selection) is (control in POSITIVE), (control, selection)
    assert all(node["ownerId"] == node["contributionId"] == profile.repository for node in declarations)
    assert not any(row["type"] in {"CONFIGURED_TARGET", "DECLARED_IMAGE_OF"} for row in graph["assertions"].values())
    if selection:
        edge, = selection
        assert edge["properties"] == {"claimClass": "declared", "port": 80, "protocol": "TCP", "targetPort": 80,
                                      "container": "carts"}
        assert len(edge["evidenceIds"]) == len(profile.members) + 1
        assert {graph["evidence"][key]["path"] for key in edge["evidenceIds"]} == {README, *(p for p, _ in profile.members)}
        query = GraphQuery(graph, allowed=lambda *_: True)
        directions = ((edge["from"], edge["to"], "outgoing"), (edge["to"], edge["from"], "incoming"))
        for source, target, direction in directions:
            assert query.paths(source, target, edge_types={"SELECTS_WORKLOAD"}, direction=direction)["paths"]
        for key in edge["evidenceIds"]:
            denied = GraphQuery(graph, allowed=lambda kind, value: (kind, value) != ("evidence", key))
            assert not any(row["type"] == "SELECTS_WORKLOAD" for row in denied._view["assertions"].values())
    elif control in {"wrong-port", "wrong-protocol", "overlap-service", "second-workload", "overlap-workload"}:
        assert len(declarations) == 2
    return {"declarations": len(declarations), "selections": len(selection),
            "selectionId": selection[0]["id"] if selection else None}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pinned", type=Path, default=Path("demo-output/sock-shop-pinned"))
    parser.add_argument("--control", choices=CONTROLS)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="sock-shop-declarations-") as directory:
        root = Path(directory).resolve()
        source, profile = fixture(root, args.pinned.resolve(), args.control)
        sources = http.pinned(args.pinned.resolve()) if args.control is None else http.fabricated(root, None)
        if args.control is not None:
            profile = replace(profile, enterprise=http.ENTERPRISE)
        result = http.run(root, sources, deployment=(source, profile, lambda graph: check(graph, profile, args.control)))
        print(json.dumps({**result, "deploymentControl": args.control}, sort_keys=True))
