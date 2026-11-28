"""Check AR02 against the existing, separately approved Online Boutique publication."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from validate_petclinic_rest import engine_identity, git


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")


def run(checkout, workspace, results):
    benchmark = Path(__file__).resolve().parent.parent / "ar01" / "online-boutique"
    historical = read(benchmark / "ar01-result.json")
    workflow = read(benchmark / "workflow.json")
    pin = historical["sourceCommit"]
    assert git(checkout, "rev-parse", "HEAD").decode().strip() == pin
    assert not git(checkout, "status", "--porcelain")
    repo = workflow["repositoryId"]
    module = historical["accepted"]["ownership"]["moduleId"]
    checkout_candidate = historical["deferred"]["id"]
    token = read(workspace / "local-principals.json")["operator"]
    events = []

    def invoke(*args):
        started = time.perf_counter()
        process = subprocess.run([sys.executable, "-B", "-m", "kge_v5", "--json", "--workspace",
                                  str(workspace / "knowledge"), "--host-config", str(workspace / "host.json"),
                                  *map(str, args)], capture_output=True, text=True, encoding="utf-8",
                                 env={**os.environ, "KGE_ACCESS_TOKEN": token}, timeout=300, check=True)
        result = json.loads(process.stdout)
        events.append({"command": list(map(str, args)), "elapsedSeconds": round(time.perf_counter() - started, 3),
                       "exit": process.returncode, "result": result})
        return result

    before = invoke("history")
    assert before[0]["revision"] == historical["publishedRevision"]
    requirements = [{"repositoryId": repo, "category": "structure"},
                    {"repositoryId": repo, "category": "api", "format": ".proto"},
                    {"repositoryId": repo, "category": "api", "scopeId": module, "format": ".java"},
                    {"repositoryId": repo, "category": "call", "scopeId": checkout_candidate, "format": ".go"},
                    {"repositoryId": repo, "category": "resolution", "scopeId": checkout_candidate, "format": ".go"},
                    {"repositoryId": repo, "category": "verification", "scopeId": module},
                    {"repositoryId": repo, "category": "runtime", "scopeId": module}]
    results.mkdir(parents=True, exist_ok=False)
    manifest = results / "intake.json"
    write(manifest, {"objective": "Identify what source evidence is needed to explain interfaces and service calls",
                     "mode": "deterministic", "sources": [{"location": workflow["initialInput"]["url"]}],
                     "knowledgeRequirements": requirements})
    session = invoke("guide", "start", "--manifest", manifest)["id"]
    no_scope = invoke("guide", "preflight", session)
    assert not no_scope["readyForGeneration"] and not no_scope["jobs"]
    plan = invoke("guide", "preflight", session, workflow["sourceApproval"])
    assert plan["readyForGeneration"] and plan["jobs"][0]["action"] == "REUSE", plan["checks"]
    assessed = {row["requirement"]["category"]: row["scopes"]
                for row in plan["jobs"][0]["acquisition"]["requirements"]
                if row["requirement"].get("format") != ".proto"}
    protocol, = [row["scopes"] for row in plan["jobs"][0]["acquisition"]["requirements"]
                 if row["requirement"].get("format") == ".proto"]
    assert any("protos/demo.proto" in row["samplePaths"] and row["status"] == "UNSUPPORTED_CAPABILITY"
               and not row["mechanisms"] for row in protocol)
    assert assessed["api"][0]["status"] == "READY_FOR_INSPECTION"
    assert assessed["api"][0]["scopeId"] == module
    assert assessed["call"][0]["status"] == assessed["resolution"][0]["status"] == "UNSUPPORTED_CAPABILITY"
    assert assessed["call"][0]["structureStatus"] == "DEFERRED"
    assert assessed["call"][0]["requestScopeId"] == repo
    states = Counter(row["structureStatus"] for row in assessed["structure"])
    assert states["APPROVED"] == states["REJECTED"] == states["DEFERRED"] == 1, states
    assert invoke("history") == before
    source_observations = {}
    for path, markers in {"protos/demo.proto": ("service AdService", "rpc GetAds", "service CheckoutService"),
                          "src/checkoutservice/main.go": ("NewProductCatalogServiceClient", "cl.GetProduct",
                                                         "NewPaymentServiceClient")}.items():
        text = git(checkout, "show", f"{pin}:{path}").decode("utf-8")
        matches = {marker: [line for line, content in enumerate(text.splitlines(), 1) if marker in content]
                   for marker in markers}
        assert all(matches.values()), matches
        source_observations[path] = matches
    write(results / "events.json", events)
    write(results / "result.json", {
        "sourcePin": pin, "publishedRevision": historical["publishedRevision"],
        "publishedConceptCounts": historical["conceptCounts"], "publishedRelationshipCounts": historical["relationshipCounts"],
        "structuralScopeStates": dict(states), "sourceObservations": source_observations,
        "planDigest": plan["planDigest"], "publicationHistoryUnchanged": True, "engine": engine_identity(),
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for argument in ("checkout", "workspace", "results"):
        parser.add_argument(argument, type=Path)
    run(**vars(parser.parse_args()))
