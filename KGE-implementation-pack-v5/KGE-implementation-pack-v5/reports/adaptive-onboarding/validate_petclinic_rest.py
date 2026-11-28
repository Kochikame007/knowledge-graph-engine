"""Validate pinned public PetClinic REST through the governed V5 CLI."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time


PIN = "3c1dadd3bcc6a1f2280382244d3681e6a23802a1"
URL = "https://github.com/spring-petclinic/spring-petclinic-rest.git"
REPO = "repo:public-petclinic-rest"
OPENAPI = "src/main/resources/openapi.yml"
OWNER = "src/main/java/org/springframework/samples/petclinic/rest/controller/v1/OwnerRestControllerV1.java"
OWNER_TEST = "src/test/java/org/springframework/samples/petclinic/rest/controller/OwnerRestControllerV1Tests.java"
GRANTS = {
    "operator": (
        "guide_ingestion", "use_guided_session", "propose_registry", "propose_source_scope",
        "bind_local_source", "resume_source_onboarding", "read_local_source", "review_change",
        "stage_change", "include_registry_revision", "read_publication_history", "refresh_source",
    ),
    "reviewer": ("approve_registry", "review_source_approval", "approve_source_scope", "approve_change"),
    "publisher": ("publish_change", "publish_source_revision"),
    "reader": (
        "request_scoped_context", "harness_concept", "harness_assertion", "harness_binding",
        "harness_evidence", "harness_coverage",
    ),
}


def git(source, *args):
    return subprocess.check_output(["git", "-C", str(source), *args], stderr=subprocess.DEVNULL)


def engine_identity():
    root = Path.cwd().resolve()
    head = git(root, "-c", f"safe.directory={root.as_posix()}", "rev-parse", "HEAD").decode().strip()
    files = {path.relative_to(root).as_posix(): hashlib.sha256(
        path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        for path in sorted((root / "kge_v5").rglob("*.py"))}
    assert files, "Run validation from the engine repository root"
    code_digest = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    return {"head": head, "pythonSourceDigest": code_digest}


def validation(source, directory):
    engine = engine_identity()
    assert git(source, "rev-parse", "HEAD").decode().strip() == PIN
    assert not git(source, "status", "--porcelain")
    sources = {}

    def lines(path):
        if path not in sources:
            sources[path] = git(source, "show", f"{PIN}:{path}").decode("utf-8").splitlines()
        return sources[path]

    def locator(path, exact):
        (line,) = (index for index, value in enumerate(lines(path), 1) if value.strip() == exact)
        return {"path": path, "line": line}

    expected = [
        ("route_list_owners", locator(OPENAPI, "/owners:"), "APIOperation", "GET", "/owners"),
        ("route_add_owner", locator(OPENAPI, "/owners:"), "APIOperation", "POST", "/owners"),
        ("route_get_owner", locator(OPENAPI, "/owners/{ownerId}:"), "APIOperation", "GET", "/owners/{ownerId}"),
        ("owners_controller", locator(OWNER, "public class OwnerRestControllerV1 implements OwnersApi {"),
         "EntryPointGroup", None, "OwnerRestControllerV1"),
        ("owners_handler", locator(OWNER, "public ResponseEntity<List<OwnerDto>> listOwners(String lastName) {"),
         "CodeSymbol", None, "listOwners"),
        ("owners_controller_tests", locator(OWNER_TEST, "class OwnerRestControllerV1Tests {"),
         "Test", None, "OwnerRestControllerV1Tests"),
        ("declared_maven_dependency", locator("pom.xml", "<artifactId>spring-boot-starter-data-jpa</artifactId>"),
         "DependencyPackage", None, "spring-boot-starter-data-jpa"),
        ("server_port", locator("src/main/resources/application.properties", "server.port=9966"),
         "engineering.config", None, "server.port"),
    ]
    assert "get:" in [line.strip() for line in lines(OPENAPI)[65:139]]
    assert "post:" in [line.strip() for line in lines(OPENAPI)[65:139]]
    assert "get:" in [line.strip() for line in lines(OPENAPI)[206:260]]
    assert any("Apache License" in line for line in lines("LICENSE.txt"))

    workspace, state = directory / "knowledge", directory / "state"
    tokens = {name: secrets.token_hex(32) for name in GRANTS}
    host = directory / "host.json"
    host.write_text(json.dumps({
        "enterpriseId": "enterprise:public-validation", "workspace": str(workspace), "stateDirectory": str(state),
        "principals": {name: {"tokenSha256": hashlib.sha256(tokens[name].encode()).hexdigest(),
                              "grants": dict.fromkeys(operations, True)}
                       for name, operations in GRANTS.items()}
    }), encoding="utf-8")
    manifest = directory / "manifest.json"
    manifest.write_text(json.dumps({"mode": "deterministic", "objective": "Find owner operations",
                                   "sources": [{"location": URL, "repositoryId": REPO, "commit": PIN}]}),
                        encoding="utf-8")
    timings = {}

    def cli(actor, *args, error=None):
        start = time.monotonic()
        result = subprocess.run([sys.executable, "-B", "-m", "kge_v5", "--json",
                                 "--host-config", str(host), "--workspace", str(workspace), *map(str, args)],
                                env={**os.environ, "KGE_ACCESS_TOKEN": tokens[actor]}, capture_output=True,
                                text=True, timeout=90)
        timings.setdefault(" ".join(args[:2]), []).append(round((time.monotonic() - start) * 1000, 2))
        if error:
            assert result.returncode and json.loads(result.stderr)["error"] == error, result.stderr
            return
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    session = cli("operator", "guide", "start", "--manifest", manifest)
    request = cli("operator", "guide", "registry", session["id"])
    cli("reviewer", "registry", "approve", request["id"], request["digest"])
    cli("operator", "scope", "bind", REPO, source, "--expected-origin", URL)
    request = cli("operator", "scope", "propose", REPO, PIN)
    approval = cli("reviewer", "scope", "approve", request["id"], request["digest"])["approvalId"]
    ready = cli("operator", "guide", "preflight", session["id"], approval)
    assert ready["readyForGeneration"], ready
    staged = cli("operator", "guide", "run", session["id"], ready["planDigest"])
    assert staged["state"] == "AWAITING_APPROVAL", staged
    proposal = staged["proposalId"]
    review = cli("operator", "knowledge", "review", proposal)
    cli("publisher", "knowledge", "publish", proposal, error="APPROVAL_REQUIRED")
    cli("reviewer", "knowledge", "approve", proposal, review["digest"])
    publication = cli("publisher", "knowledge", "publish", proposal)
    revision = publication["revision"]
    graph = json.loads((state / "publication" / "revisions" / f"{revision.split(':', 1)[1]}.json").read_text())
    scope = cli("reader", "context", "objective", REPO, "Affected operations and tests if owner data changes")
    no_match = cli("reader", "context", "objective", REPO, "inventedclinicfacility")
    assert no_match["outcome"] == "blocked"
    next_session = cli("operator", "guide", "start", "--manifest", manifest)
    reuse = cli("operator", "guide", "preflight", next_session["id"], approval)
    assert reuse["jobs"][0]["action"] == "REUSE"

    current_facts = list(graph["concepts"].values())
    score = []
    for key, location, kind, method, term in expected:
        possible = []
        for item in current_facts:
            props = item.get("properties", {})
            matches = ((props.get("method"), props.get("path")) == (method, term) if method
                       else term.casefold() in (item.get("name", "") + " " + str(props)).casefold())
            if item["kind"] == kind and matches:
                possible.append(item)
        engineering = []
        if kind == "engineering.config":
            engineering = [item for item in graph["engineering"][REPO] if item.get("name") == term
                           and item["kind"].startswith("config.")]
        citations = {evidence_id for item in possible for evidence_id in item.get("evidenceIds", [])}
        citations.update(key for item in engineering for key in item["evidenceIds"])
        if kind == "DependencyPackage":
            for edge in graph["assertions"].values():
                if edge["type"] == "DEPENDS_ON_LIBRARY" and edge["to"] in {item["id"] for item in possible}:
                    citations.update(edge["evidenceIds"])
        evidence = [graph["evidence"][key] for key in sorted(citations)
                    if graph["evidence"][key]["path"] == location["path"]]
        digest_checks = []
        for record in evidence:
            if record["startLine"] is None:
                segment = git(source, "show", f"{PIN}:{record['path']}").decode("utf-8")
                segment = segment.replace("\r\n", "\n").replace("\r", "\n")
            elif record["startLine"] <= location["line"] <= record["endLine"]:
                segment = "\n".join(lines(record["path"])[record["startLine"]-1:record["endLine"]
                ])
            else:
                continue
            digest_checks.append(hashlib.sha256(segment.encode()).hexdigest() == record["contentDigest"])
        score.append({"fact": key, "source": location, "found": bool(possible or engineering),
                      "matchingEvidence": any(digest_checks), "conceptIds": sorted(item["id"] for item in possible)})
    counts = {}
    for item in current_facts:
        counts[item["kind"]] = counts.get(item["kind"], 0) + 1
    coverage = graph["coverageReports"][REPO]
    fact_ids = {entry["fact"]: set(entry["conceptIds"]) for entry in score}
    expected_edge_paths = {"HANDLED_BY": {"pom.xml", OPENAPI, OWNER},
                           "COVERED_BY_TEST": {"pom.xml", OPENAPI, OWNER, OWNER_TEST}}
    relationship_score = {}
    for relation, target in (("HANDLED_BY", "owners_handler"), ("COVERED_BY_TEST", "owners_controller_tests")):
        relationship_score[relation] = any(
            edge["type"] == relation and edge["from"] in fact_ids["route_list_owners"]
            and edge["to"] in fact_ids[target] and edge["properties"]["claimClass"] == "declared"
            and {graph["evidence"][key]["path"] for key in edge["evidenceIds"]} == expected_edge_paths[relation]
            for edge in graph["assertions"].values())
    fabricated_routes = [item["id"] for item in current_facts if item["kind"] == "APIOperation"
                         and item["properties"].get("path") == "/inventedclinicfacility"]
    return {
        "source": URL, "sourceCommit": PIN, "license": "Apache-2.0",
        "engine": engine, "publishedGraphRevision": revision, "python": sys.version.split()[0],
        "preflightInventory": ready["jobs"][0]["inventory"], "coverageState": coverage["state"],
        "coverageTotals": coverage["totals"], "coverageReasons": coverage["reasons"],
        "adapterVersions": coverage["adapterVersions"], "conceptCounts": counts, "assertions": len(graph["assertions"]),
        "evidenceCount": len(graph["evidence"]), "score": score, "relationshipScore": relationship_score,
        "modelCalls": 0,
        "objectiveOutcome": scope["outcome"], "objectiveReasons": scope["reasons"],
        "objectiveEvidenceCount": len(scope["evidence"]),
        "objectiveRelationTypes": sorted({item["type"] for item in scope["assertions"]}),
        "objectiveChoices": scope.get("choices", []), "reuse": reuse["jobs"][0]["action"],
        "negativeChecks": {"publicationWithoutApproval": "APPROVAL_REQUIRED",
                           "inventedObjective": no_match["reasons"], "noAppCode": "AppCode" not in counts,
                           "fabricatedRouteIds": fabricated_routes},
        "elapsedMilliseconds": timings,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="kge-g07-evidence-") as temporary:
        metrics = validation(args.checkout.resolve(), Path(temporary).resolve())
    args.output.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
