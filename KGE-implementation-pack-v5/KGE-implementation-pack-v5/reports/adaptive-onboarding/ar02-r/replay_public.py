"""Read-only assessment replay against the authorized AR01 Online Boutique workspace."""

import argparse
import json
import os
from pathlib import Path
import sys
from time import perf_counter
from unittest.mock import patch

from kge_v5.__main__ import Commands, parser
from kge_v5.cli_host import LocalHost
from kge_v5.evidence import SnapshotReader

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from validate_petclinic_rest import engine_identity


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def replay(workspace, output):
    engine = engine_identity()
    evidence_root = Path(__file__).resolve().parent.parent
    historical = evidence_root / "ar01" / "online-boutique"
    workflow = read(historical / "workflow.json")
    result = read(historical / "ar01-result.json")
    repo = workflow["repositoryId"]
    module = result["accepted"]["ownership"]["moduleId"]
    checkout = result["deferred"]["id"]
    host_path = workspace / "host.json"
    os.environ["KGE_ACCESS_TOKEN"] = read(workspace / "local-principals.json")["operator"]
    host = LocalHost(read(host_path), workspace / "knowledge")
    commands = Commands(host)

    def run(*args):
        return commands.run(parser().parse_args([
            "--json", "--workspace", str(workspace / "knowledge"), "--host-config", str(host_path), *args,
        ]))

    prior = run("history")
    assert prior[0]["revision"] == result["publishedRevision"]
    selected = [
        {"category": "structure", "scopeId": module},
        {"category": "build"},
        {"category": "api", "format": ".proto"},
        {"category": "call", "scopeId": checkout, "format": ".go"},
        {"category": "resolution", "scopeId": checkout, "format": ".go"},
    ]
    manifest = output.with_name("public-intake.json")
    manifest.write_text(json.dumps({
        "objective": "Explain the declared interfaces, call sites and build boundaries",
        "mode": "deterministic", "sources": [{"location": workflow["initialInput"]["url"]}],
        "knowledgeRequirements": [{"repositoryId": repo, **item} for item in selected],
    }, indent=2) + "\n", encoding="utf-8")
    session = run("guide", "start", "--manifest", str(manifest))
    blocked = run("guide", "preflight", session["id"])
    assert not blocked["readyForGeneration"] and not blocked["jobs"]

    timings, plans = [], []
    read_source = SnapshotReader.read
    for _ in range(2):
        paths = []

        def measure(reader, locator):
            paths.append(locator.path)
            return read_source(reader, locator)

        started = perf_counter()
        with patch.object(SnapshotReader, "read", measure):
            plan = run("guide", "preflight", session["id"], workflow["sourceApproval"])
        plans.append(plan)
        timings.append({"seconds": round(perf_counter() - started, 3), "sourceReads": len(paths),
                        "distinctPathsRead": len(set(paths))})
    assert plans[0] == plans[1]
    plan = plans[0]
    assert plan["readyForGeneration"] and plan["objectiveReadiness"]["status"] == "PARTIAL"
    rows = {item["requirement"]["category"]: item["scopes"]
            for item in plan["jobs"][0]["acquisition"]["requirements"]}
    assert rows["structure"][0]["scopeId"] == module and rows["structure"][0]["currentStructuralProof"]
    assert any(row["supportingUnits"] and row.get("recordedCoverage", {}).get("recognizedConstructs")
               for row in rows["build"])
    assert any("protos/demo.proto" in row["samplePaths"] and row["status"] == "UNSUPPORTED_CAPABILITY"
               for row in rows["api"])
    assert all(rows[category][0]["status"] == "UNSUPPORTED_CAPABILITY" for category in ("call", "resolution"))
    assert rows["call"][0]["structureStatus"] == "DEFERRED"
    assert run("history") == prior
    assert engine == engine_identity()
    with output.open("x", encoding="utf-8") as stream:
        json.dump({"engine": engine, "sourcePin": result["sourceCommit"],
                   "publicationRevision": result["publishedRevision"],
                   "publicationHistoryUnchanged": True, "authorizationDeniedWithoutApproval": blocked,
                   "repeatMeasurements": timings, "plan": plan}, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    arguments = argparse.ArgumentParser()
    arguments.add_argument("workspace", type=Path)
    arguments.add_argument("output", type=Path)
    args = arguments.parse_args()
    replay(args.workspace, args.output)
