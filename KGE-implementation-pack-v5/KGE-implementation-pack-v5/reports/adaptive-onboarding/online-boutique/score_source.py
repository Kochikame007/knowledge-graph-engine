"""Score the published result with direct, independent reads of pinned Git blobs."""
import argparse
from decimal import Decimal
import hashlib
from pathlib import Path
import re

from run_validation import git, load, save


def score(checkout, out, fetch_seconds=None):
    run = load(out / "workflow.json")
    graph = load(out / "published-graph.json")
    events = load(out / "transcript.json")
    pin = run["pin"]
    data = {}

    def source(path):
        if path not in data:
            data[path] = git(checkout, "show", f"{pin}:{path}").decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        return data[path]

    def matches(path, pattern):
        return [dict(path=path, line=number, value=match.group(1))
                for number, row in enumerate(source(path).splitlines(), 1)
                if (match := re.search(pattern, row))]

    paths = git(checkout, "ls-tree", "-rz", "--name-only", pin).decode().rstrip("\0").split("\0")
    components = sorted({Path(path).parts[1] for path in paths if path.startswith("src/") and len(Path(path).parts) >= 3})
    candidates = {row["path"].split("/")[1] for row in run["ready"]["jobs"][0]["moduleCandidates"]}
    deployment_path, proto = "release/kubernetes-manifests.yaml", "protos/demo.proto"
    deployments = []
    offset = 0
    for doc in source(deployment_path).split("---"):
        lines = doc.splitlines(keepends=True)
        if any(row.strip() == "kind: Deployment" for row in lines):
            (name,) = [(n, re.match(r"  name: ([\w-]+)", row)[1])
                       for n, row in enumerate(lines, 1) if re.match(r"  name: ([\w-]+)", row)]
            deployments.append({"path": deployment_path, "line": offset + name[0], "value": name[1]})
        offset += doc.count("\n")
    services = matches(proto, r"^service (\w+)\s*\{")
    methods = matches(proto, r"^\s*rpc\s+(\w+)\(")
    checkout_calls = matches("src/checkoutservice/main.go",
                             r"New\w+ServiceClient\([^)]*\)\.(GetCart|Charge|ShipOrder|SendOrderConfirmation)\(")
    assert len(checkout_calls) == 4
    route, = matches("src/frontend/main.go", r'HandleFunc\(baseUrl\+"(/cart/checkout)".*Methods\(http.MethodPost\)')
    concepts, edges, evidence = graph["concepts"], graph["assertions"], graph["evidence"]
    checks = []
    for key, row in evidence.items():
        fragment = source(row["path"])
        if row["startLine"] is not None:
            fragment = "\n".join(fragment.splitlines()[row["startLine"] - 1:row["endLine"]])
        exact = hashlib.sha256(fragment.encode()).hexdigest() == row["contentDigest"]
        permission, substitutions = re.subn(r"(?m)^([ \t]*id-token:[ \t]*)(?:write|read|none)(?=\s|$)",
                                            r"\1[REDACTED]", fragment)
        redacted_match = bool(substitutions and hashlib.sha256(permission.encode()).hexdigest() == row["contentDigest"])
        checks.append({"evidenceId": key, "path": row["path"], "rawDigestMatch": exact,
                       "matchAfterKnownPermissionRedaction": redacted_match})
    valid = {row["evidenceId"] for row in checks if row["rawDigestMatch"] or row["matchAfterKnownPermissionRedaction"]}
    positives = []
    for directory in ("paymentservice", "currencyservice"):
        path = f"src/{directory}/package.json"
        source_line, = matches(path, r'"(@grpc/grpc-js)"')
        build = [item for item in concepts.values() if item["kind"] == "BuildDefinition"
                 and any(key in valid and evidence[key]["path"] == path for key in item.get("evidenceIds", []))]
        deps = {item["id"] for item in concepts.values() if item["kind"] == "DependencyPackage"
                and item.get("name") == source_line["value"]}
        linked = [edge for edge in edges.values() if edge["type"] == "DEPENDS_ON_LIBRARY" and edge["to"] in deps
                  and any(key in valid and evidence[key]["path"] == path for key in edge["evidenceIds"])]
        positives.extend([{"fact": f"{directory} npm build declaration", "found": bool(build), "path": path},
                          {"fact": f"{directory} declares @grpc/grpc-js", "found": bool(linked), **source_line}])
    for file in ("ci-main.yaml", "ci-pr.yaml", "kustomize-build-ci.yaml"):
        path = ".github/workflows/" + file
        row, = matches(path, r"^name:\s*(.+)$")
        name = row["value"].strip().strip("\"'")
        found = any(item["kind"] == "Pipeline" and item.get("name") == name
                    and any(key in valid and evidence[key]["path"] == path for key in item.get("evidenceIds", []))
                    for item in concepts.values())
        positives.append({"fact": f"{file} declared workflow name", "found": found, **row})
    api = [item for item in concepts.values() if item["kind"] in ("APIOperation", "EntryPoint")]
    invocations = [item for item in edges.values() if item["type"] in ("INVOKES", "CALLS")]
    output = {
        "pin": pin,
        "source": {"trackedFiles": len(paths), "sourceComponentDirectories": components,
                   "technologyFileCounts": {suffix: sum(path.lower().endswith(suffix) for path in paths)
                                            for suffix in (".go", ".cs", ".java", ".js", ".py", ".proto",
                                                           ".tf", ".yaml", ".yml")},
                   "kubernetesReleaseDeployments": deployments, "protoServices": services, "protoMethods": methods,
                   "checkoutCallSites": checkout_calls, "frontendCheckoutRoute": route},
        "comparison": {"observedModuleCandidates": sorted(candidates),
                       "missingComponentCandidates": sorted(set(components) - candidates),
                       "publishedModules": sum(item["kind"] == "Module" for item in concepts.values()),
                       "publishedAPIOperationsOrEntryPoints": len(api), "publishedCallEdges": len(invocations),
                       "publishedDeploymentNodes": sum(item["kind"] in ("Deployment", "Workload") for item in concepts.values()),
                       "supportedSample": positives},
        "independentEvidence": checks,
        "publishedEdgeCitationIntegrity": {"total": len(edges), "allCiteExistingEvidence": all(
            edge.get("evidenceIds") and all(key in evidence for key in edge["evidenceIds"]) for edge in edges.values())},
        "measured": {"sumCliSeconds": str(sum(Decimal(str(event["elapsedSeconds"])) for event in events)),
                     "cliInvocations": len(events),
                     "hostFetchAndCheckoutSecondsMeasuredSeparately": fetch_seconds},
    }
    save(out / "independent-score.json", output)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("checkout", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--fetch-seconds", type=float)
    options = cli.parse_args()
    score(options.checkout, options.output, options.fetch_seconds)
