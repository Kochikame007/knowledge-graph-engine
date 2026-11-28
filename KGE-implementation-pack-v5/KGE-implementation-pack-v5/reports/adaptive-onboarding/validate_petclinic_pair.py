"""Compare two pinned public repositories through the same guided CLI in either order."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

from validate_petclinic_rest import GRANTS, OPENAPI, PIN, REPO, URL, engine_identity, git


FRONTEND_PIN = "9b5c39c0ec4f04b2ceee40611ccf4a39af46e4fe"
FRONTEND_URL = "https://github.com/spring-petclinic/spring-petclinic-angular.git"
FRONTEND_REPO = "repo:public-petclinic-angular"
SERVICE = "src/app/owners/owner.service.ts"


def ground_truth(checkouts):
    frontend = checkouts[FRONTEND_REPO]["checkout"]
    backend = checkouts[REPO]["checkout"]
    service = git(frontend, "show", f"{FRONTEND_PIN}:{SERVICE}").decode().splitlines()
    environment = git(frontend, "show", f"{FRONTEND_PIN}:src/environments/environment.ts").decode()
    specification = git(backend, "show", f"{PIN}:{OPENAPI}").decode().splitlines()
    assert "http://localhost:9966/petclinic/api/" in environment
    assert "  - url: http://localhost:9966/petclinic/api" in specification
    expectations = [
        ("GET", "/owners", ".get<Owner[]>(this.entityUrl)"),
        ("GET", "/owners/{ownerId}", ".get<Owner>(this.entityUrl + '/' + ownerId)"),
        ("POST", "/owners", ".post<Owner>(this.entityUrl, owner)"),
        ("PUT", "/owners/{ownerId}", ".put<Owner>(this.entityUrl + '/' + ownerId, owner)"),
        ("DELETE", "/owners/{ownerId}", ".delete<Owner>(this.entityUrl + '/' + ownerId)"),
    ]
    cases = []
    for method, route, literal in expectations:
        (line,) = (i for i, text in enumerate(service, 1) if literal in text)
        path_index = specification.index(f"  {route}:")
        end = next((i for i in range(path_index + 1, len(specification))
                    if specification[i].startswith("  /")), len(specification))
        assert f"    {method.lower()}:" in specification[path_index + 1:end]
        cases.append({"method": method, "path": route, "frontendLine": line, "backendLine": path_index + 1})
    return cases


def publish_order(directory, order, sources, cases, *, approve_mapping, registry=None, evaluate=None):
    workspace, state = directory / "knowledge", directory / "state"
    host, manifest = directory / "host.json", directory / "manifest.json"
    tokens = {actor: secrets.token_hex(32) for actor in GRANTS}
    host.write_text(json.dumps({
        "enterpriseId": "enterprise:public-validation", "workspace": str(workspace), "stateDirectory": str(state),
        "principals": {actor: {"tokenSha256": hashlib.sha256(tokens[actor].encode()).hexdigest(),
                               "grants": dict.fromkeys(operations, True)}
                       for actor, operations in GRANTS.items()}
    }), encoding="utf-8")

    def cli(actor, *args):
        process = subprocess.run([sys.executable, "-B", "-m", "kge_v5", "--json", "--workspace", str(workspace),
                                  "--host-config", str(host), *map(str, args)],
                                 env={**os.environ, "KGE_ACCESS_TOKEN": tokens[actor]},
                                 capture_output=True, text=True, timeout=180, check=False)
        if process.returncode:
            raise RuntimeError((*args[:2], process.stderr))
        return json.loads(process.stdout)

    def start(repositories):
        manifest.write_text(json.dumps({"mode": "deterministic", "registry": registry or {}, "sources": [
            {"repositoryId": repo, "location": sources[repo]["url"], "commit": sources[repo]["commit"]}
            for repo in repositories
        ]}), encoding="utf-8")
        return cli("operator", "guide", "start", "--manifest", manifest)["id"]

    intake = start(sources)
    request = cli("operator", "guide", "registry", intake)
    cli("reviewer", "registry", "approve", request["id"], request["digest"])
    approval = {}
    for repo, source in sources.items():
        cli("operator", "scope", "bind", repo, source["checkout"], "--expected-origin", source["url"])
        request = cli("operator", "scope", "propose", repo, source["commit"])
        approval[repo] = cli("reviewer", "scope", "approve", request["id"], request["digest"])["approvalId"]
    stage = []
    for repo in order:
        intake = start([repo])
        report = cli("operator", "guide", "preflight", intake, approval[repo])
        assert report["readyForGeneration"], report
        proposal = cli("operator", "guide", "run", intake, report["planDigest"])["proposalId"]
        review = cli("operator", "knowledge", "review", proposal)
        cli("reviewer", "knowledge", "approve", proposal, review["digest"])
        publication = cli("publisher", "knowledge", "publish", proposal)
        stage.append({"repositoryId": repo, "revision": publication["revision"], "inventory": report["jobs"][0]["inventory"]})
    def read_graph(publication):
        revision = publication["revision"].split(":", 1)[1]
        return json.loads((state / "publication" / "revisions" / f"{revision}.json").read_text(encoding="utf-8"))

    unbound = read_graph(publication)
    assert not unbound["bindings"]
    if evaluate is not None:
        return evaluate(unbound, stage)
    reuse = []
    if approve_mapping:
        service_key = "http-" + hashlib.sha256(b"http://localhost:9966/petclinic/api/").hexdigest()
        manifest.write_text(json.dumps({
            "appCodes": [{"id": "appcode:sample", "code": "SAMPLE"}],
            "discoveries": [{"id": "discovery:sample", "name": "Validation", "appCodeRefs": ["appcode:sample"]}],
            "journeys": [{"id": "journey:sample", "name": "Validation", "discoveryRefs": ["discovery:sample"]}],
            "associations": [{"id": repo, "field": "appCodeId", "value": "appcode:sample"} for repo in order],
            "providerMappings": [{"serviceKey": service_key, "repositoryId": REPO}],
        }), encoding="utf-8")
        delta = cli("operator", "setup", "--manifest", manifest)
        cli("reviewer", "registry", "approve", delta["id"], delta["digest"])
        for repo, source in sources.items():
            request = cli("operator", "scope", "propose", repo, source["commit"])
            approval[repo] = cli("reviewer", "scope", "approve", request["id"], request["digest"])["approvalId"]
        intake = start(sources)
        report = cli("operator", "guide", "preflight", intake, *approval.values())
        assert report["readyForGeneration"], report
        reuse = [job["action"] for job in report["jobs"]]
        assert reuse == ["RECONCILE_ONLY", "RECONCILE_ONLY"], reuse
        for _ in sources:
            stage_result = cli("operator", "guide", "run", intake, report["planDigest"])
        proposal = stage_result["proposalId"]
        review = cli("operator", "knowledge", "review", proposal)
        cli("reviewer", "knowledge", "approve", proposal, review["digest"])
        publication = cli("publisher", "knowledge", "publish", proposal)
    graph = read_graph(publication)
    technical_kinds = {"APIOperation", "ExternalReference", "CodeSymbol", "Test", "EntryPointGroup"}
    technical = [{key: graph["concepts"][key] for key in graph["concepts"]
                  if graph["concepts"][key]["kind"] in technical_kinds} for graph in (unbound, graph)]
    refs = [node for node in graph["concepts"].values() if node["kind"] == "ExternalReference"
            and node.get("contributionId") == FRONTEND_REPO]
    matching = []
    for case in cases:
        def witness(node):
            return any(graph["evidence"][key]["path"] == SERVICE
                       and (graph["evidence"][key]["startLine"] is None
                            or graph["evidence"][key]["startLine"] <= case["frontendLine"]
                            <= graph["evidence"][key]["endLine"]) for key in node.get("evidenceIds", []))

        match = [node["id"] for node in refs if (node["properties"]["method"], node["properties"]["path"])
                 == (case["method"], case["path"]) and witness(node)]
        binding = [edge["id"] for edge in graph["bindings"].values() if edge["referenceId"] in match
                   and graph["concepts"][edge["apiId"]]["ownerId"] == REPO]
        matching.append({**case, "references": match, "bindings": binding})
    coverages = {repo: {"state": graph["coverageReports"][repo]["state"],
                        "reasons": graph["coverageReports"][repo]["reasons"],
                        "totals": graph["coverageReports"][repo]["totals"]} for repo in sources}
    return {"order": stage, "unboundRevision": unbound["revision"], "finalRevision": graph["revision"],
            "preApprovalBindings": len(unbound["bindings"]), "membershipPlan": reuse,
            "technicalRecordsStable": technical[0] == technical[1], "angularReferences": len(refs),
            "coverage": coverages, "sample": matching}


def main(args):
    sources = {REPO: {"checkout": args.backend.resolve(), "url": URL, "commit": PIN},
               FRONTEND_REPO: {"checkout": args.frontend.resolve(), "url": FRONTEND_URL, "commit": FRONTEND_PIN}}
    for source in sources.values():
        assert git(source["checkout"], "rev-parse", "HEAD").decode().strip() == source["commit"]
        assert not git(source["checkout"], "status", "--porcelain")
    expected = ground_truth(sources)
    with tempfile.TemporaryDirectory(prefix="kge-g07-pair-") as temp, ThreadPoolExecutor(max_workers=2) as executor:
        tasks = []
        for index, order in enumerate((tuple(sources), tuple(reversed(sources)))):
            directory = Path(temp).resolve() / str(index)
            directory.mkdir()
            tasks.append(executor.submit(publish_order, directory, order, sources, expected,
                                         approve_mapping=args.approve_mapping))
        orders = [task.result() for task in tasks]
    result = {"engine": engine_identity(), "source": {key: {field: value for field, value in record.items()
                                                             if field != "checkout"}
                                                     for key, record in sources.items()},
              "declaredAngularLicenses": {"package": "MIT", "sampleSourceHeader": "Apache-2.0",
                                          "repositoryWide": "unverified"},
              "modelCalls": 0, "providerMapping": "reviewed" if args.approve_mapping else "not supplied",
              "equalFinalRevisions": orders[0]["finalRevision"] == orders[1]["finalRevision"], "runs": orders}
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("backend", type=Path)
    parser.add_argument("frontend", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--approve-mapping", action="store_true")
    main(parser.parse_args())
