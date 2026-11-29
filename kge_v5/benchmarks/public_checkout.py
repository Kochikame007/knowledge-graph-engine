"""Execute a configured local benchmark against a pinned checkout."""

import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from kge_v5.acquisition.extraction import extract_snapshot
from kge_v5.benchmarks.benchmark import score_cases
from kge_v5.graph.compiler import compile_graph
from kge_v5.sources.evidence import Locator, SnapshotReader
from kge_v5.graph.reconcile import prepare_contribution, reconcile
from kge_v5.sources.registry import approve_registry, setup
from kge_v5.sources.source import LocalBinding, approve_source_scope, propose_source_scope


def _source_facts(reader, sample):
    controller = reader.read(Locator(sample["controller"]))
    pom = reader.read(Locator(sample["pom"]))
    found = {("dependency", dependency) for dependency in sample["dependencies"]
             if f"<artifactId>{dependency}</artifactId>" in pom}
    for method, route, handler in sample["routes"]:
        if sample["syntax"] == "request_mapping":
            annotation = f'@RequestMapping(path = "{route}", method = RequestMethod.{method})'
        else:
            annotation = f'@{method.title()}Mapping("{route}")'
        if annotation in controller and handler + "(" in controller:
            found.add(("route", f"{method} {route} {handler}"))
    return found


def evaluate(name, root, workspace, *, sample, enterprise, policy):
    start = perf_counter()
    repo, app = f"repo:{name}", f"app:{name}"
    plan = setup(workspace, {"enterpriseId": enterprise,
                             "appCodes": [{"id": "appcode:public", "code": "001"}],
                             "repositories": [{"id": repo, "name": name, "appCodeId": "appcode:public"}],
                             "applications": [{"id": app, "name": name, "appCodeId": "appcode:public"}]},
                 actor="operator", policy=policy)
    registry = approve_registry(workspace, plan, plan["digest"], actor="reviewer", policy=policy)
    proposed = propose_source_scope(workspace, enterprise, repo, sample["commit"], actor="operator", policy=policy)
    scope = approve_source_scope(workspace, proposed, proposed["digest"], actor="reviewer", policy=policy)
    reader = SnapshotReader(workspace, scope, LocalBinding(repo, root, sample["origin"]),
                            actor="operator", policy=policy)
    expected = _source_facts(reader, sample)
    if len(expected) != len(sample["dependencies"]) + len(sample["routes"]):
        raise ValueError("Independent source predicates did not reproduce the pinned sample")
    extraction = extract_snapshot(reader, paths=[sample["controller"], sample["pom"]])
    graph = compile_graph(reconcile(registry, {repo: prepare_contribution(repo, app, extraction)}))
    observed = {("dependency", fact["artifactId"]) for fact in graph["engineering"][repo]
                if fact["kind"] == "dependency.maven.declared"
                and fact["artifactId"] in sample["dependencies"]}
    sampled_routes = {(method, path) for method, path, _ in sample["routes"]}
    for edge in graph["assertions"].values():
        if edge["type"] != "HANDLED_BY":
            continue
        route = graph["concepts"][edge["from"]]["properties"]
        if (route["method"], route["path"]) in sampled_routes:
            handler = graph["concepts"][edge["to"]]["properties"]["symbol"]
            observed.add(("route", f"{route['method']} {route['path']} {handler}"))
    evidence = []
    for record in graph["evidence"].values():
        source = reader.read(Locator(record["path"]))
        evidence.append(hashlib.sha256(source.encode("utf-8")).hexdigest() == record["contentDigest"])
    report = score_cases(expected, observed, evidence_checked=evidence,
                         duration_ms=round((perf_counter() - start) * 1000, 2))
    coverage = extraction["coverageReport"]
    return {"repo": name, "origin": sample["origin"], "commit": sample["commit"], "revision": graph["revision"],
            "sampledFiles": [sample["controller"], sample["pom"]],
            "coverage": {"selection": coverage["inventory"]["selection"], "reasons": coverage["reasons"],
                         "repositoryConstructTotal": None,
                         "sampledAdapterIssues": [{"path": row["path"], "reason": row["reason"]}
                                                  for row in extraction["coverage"] if row["state"] != "OMITTED"
                                                  and "reason" in row]}, **report}


def run_checkout(arguments, *, samples, enterprise, policy):
    """Resolve the legacy checkout command's two positional arguments."""
    name, checkout = arguments
    with TemporaryDirectory() as workspace:
        return evaluate(name, Path(checkout), Path(workspace).resolve(), sample=samples[name],
                        enterprise=enterprise, policy=policy)
