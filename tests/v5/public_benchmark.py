"""Run a targeted, read-only sample against the two approved public V5 pins."""

import hashlib
import http.client
import json
from pathlib import Path
import sys
import tempfile
from time import perf_counter
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from kge_v5.benchmark import score_cases
from kge_v5.compiler import compile_graph
from kge_v5.evidence import Locator, SnapshotReader
from kge_v5.extraction import extract_snapshot
from kge_v5.inventory import GitHubInventory, read_inventory_page
from kge_v5.reconcile import prepare_contribution, reconcile
from kge_v5.registry import approve_registry, setup
from kge_v5.source import LocalBinding, approve_source_scope, propose_source_scope
from test_end_to_end import ENTERPRISE, _policy


REPOSITORIES = {
    "piggymetrics": {
        "origin": "https://github.com/sqshq/PiggyMetrics.git",
        "commit": "6bb2cf9ddbca980b664d3edbb6ff775d75369278",
        "controller": "account-service/src/main/java/com/piggymetrics/account/controller/AccountController.java",
        "pom": "account-service/pom.xml",
        "dependencies": ["spring-boot-starter-web"],
        "routes": [("GET", "/current", "getCurrentAccount"), ("PUT", "/current", "saveCurrentAccount")],
        "syntax": "request_mapping",
    },
    "petclinic": {
        "origin": "https://github.com/spring-projects/spring-petclinic.git",
        "commit": "3aae6ccdd35535054dc972439a461243d41655e2",
        "controller": "src/main/java/org/springframework/samples/petclinic/owner/OwnerController.java",
        "pom": "pom.xml",
        "dependencies": ["spring-boot-starter-data-jpa", "spring-boot-starter-thymeleaf"],
        "routes": [("GET", "/owners/new", "initCreationForm"),
                   ("POST", "/owners/new", "processCreationForm")],
        "syntax": "mvc",
    },
}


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


def evaluate(name, root, workspace):
    start = perf_counter()
    sample = REPOSITORIES[name]
    repo, app = f"repo:{name}", f"app:{name}"
    plan = setup(workspace, {"enterpriseId": ENTERPRISE,
                             "appCodes": [{"id": "appcode:public", "code": "001"}],
                             "repositories": [{"id": repo, "name": name, "appCodeId": "appcode:public"}],
                             "applications": [{"id": app, "name": name, "appCodeId": "appcode:public"}]},
                 actor="operator", policy=_policy)
    registry = approve_registry(workspace, plan, plan["digest"], actor="reviewer", policy=_policy)
    proposed = propose_source_scope(workspace, ENTERPRISE, repo, sample["commit"], actor="operator", policy=_policy)
    scope = approve_source_scope(workspace, proposed, proposed["digest"], actor="reviewer", policy=_policy)
    reader = SnapshotReader(workspace, scope, LocalBinding(repo, root, sample["origin"]),
                            actor="operator", policy=_policy)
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


def metadata_smoke():
    host, organization = "github.com", "spring-projects"

    def get_json(url):
        target = urlsplit(url)
        connection = http.client.HTTPSConnection(target.hostname, timeout=15)
        try:
            connection.request("GET", f"{target.path}?{target.query}", headers={
                "Accept": "application/vnd.github+json", "User-Agent": "kge-v5-public-metadata-smoke",
            })
            response = connection.getresponse()
            body = response.read(256000)
            return response.status, json.loads(body), response.getheader("Link")
        finally:
            connection.close()

    provider = GitHubInventory(host, organization, get_json)
    page = read_inventory_page(provider, ENTERPRISE, host, organization, actor="public-smoke",
                               policy=lambda actor, op, scope: actor == "public-smoke"
                               and op == "list_repository_metadata"
                               and scope == (ENTERPRISE, host, organization), limit=1)
    return {"host": host, "organization": organization, "visibleCount": len(page["repositories"]),
            "hasMore": page["nextCursor"] is not None, "completeness": page["completeness"]}


if __name__ == "__main__":
    if sys.argv[1:] == ["--metadata-smoke"]:
        report = metadata_smoke()
    else:
        name, checkout = sys.argv[1:]
        with tempfile.TemporaryDirectory() as required_directory:
            report = evaluate(name, Path(checkout), Path(required_directory).resolve())
    print(json.dumps(report, indent=2))
