"""AR01 governed replay on the existing pinned Online Boutique checkout."""
import argparse
from collections import Counter
import hashlib
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace
import os
import json

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "online-boutique"))
from run_validation import git, load, main as benchmark, save


PIN = "c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712"


def run(args):
    checkout, root, out = (path.resolve() for path in (args.checkout, args.run, args.output))
    assert git(checkout, "rev-parse", "HEAD").decode().strip() == PIN
    benchmark(SimpleNamespace(phase="start", run=root, output=out))
    config = load(root / "host.json")
    config["principals"]["reviewer"]["grants"].update(read_local_source=True, resume_source_onboarding=True)
    save(root / "host.json", config)
    benchmark(SimpleNamespace(phase="approve", run=root, output=out, pin=PIN))
    record = load(out / "workflow.json")
    tokens = load(root / "local-principals.json")
    transcript = load(out / "transcript.json")

    def cli(actor, *parts):
        started = time.perf_counter()
        result = subprocess.run([sys.executable, "-B", "-m", "kge_v5", "--json",
                                 "--workspace", str(root / "knowledge"), "--host-config", str(root / "host.json"),
                                 *map(str, parts)], capture_output=True, text=True, timeout=300,
                                env={**os.environ, "KGE_ACCESS_TOKEN": tokens[actor]})
        elapsed = round(time.perf_counter() - started, 3)
        output = json.loads(result.stdout if result.returncode == 0 else result.stderr)
        transcript.append({"actor": actor, "command": list(map(str, parts)), "exit": result.returncode,
                           "elapsedSeconds": elapsed, "result": output})
        save(out / "transcript.json", transcript)
        if result.returncode:
            raise RuntimeError(output)
        return output

    session, repo, approval = (record[key] for key in ("session", "repositoryId", "sourceApproval"))
    assert record["approvedRegistry"]["repositories"][0]["name"] == "microservices-demo"
    cli("operator", "scope", "bind", repo, checkout, "--expected-origin", record["initialInput"]["url"])
    observed = cli("operator", "guide", "structure", session, approval)
    save(out / "structure-observed.json", observed)
    eligible = [item for item in observed["candidates"] if item["resolution"] == "NEW_PROPOSED"]
    first, second, third, *_ = eligible
    prior = cli("operator", "guide", "preflight", session, approval)
    proposal = cli("operator", "guide", "structure-propose", session, approval,
                   "--accept", first["id"], "--reject", second["id"], "--defer", third["id"])
    reviewed = cli("reviewer", "registry", "review", proposal["id"])
    registry = cli("reviewer", "registry", "approve", proposal["id"], reviewed["digest"])
    stale = cli("operator", "guide", "preflight", session, approval)
    assert not stale["readyForGeneration"]
    assert any(check.get("reason") == "REGISTRY_STALE_BASE" for check in stale["checks"])
    assert cli("operator", "history") == []
    request = cli("operator", "scope", "propose", repo, PIN)
    record["sourceApproval"] = cli("reviewer", "scope", "approve", request["id"], request["digest"])["approvalId"]
    repeat = cli("operator", "guide", "structure", session, record["sourceApproval"])
    current = next(item for item in repeat["candidates"] if item["id"] == first["id"])
    assert current["ownership"] == first["ownership"] and current["resolution"] == "EXISTING_MATCH"
    save(out / "workflow.json", record)
    benchmark(SimpleNamespace(phase="run", run=root, output=out, checkout=checkout))
    graph = load(out / "published-graph.json")
    binding = first["ownership"]
    proofs = {}
    for entity in (binding["applicationId"], binding["moduleId"]):
        node = graph["concepts"][entity]
        checks = []
        for evidence_id in node["evidenceIds"]:
            witness = graph["evidence"][evidence_id]
            raw = git(checkout, "show", f"{PIN}:{witness['path']}").decode().replace("\r\n", "\n").replace("\r", "\n")
            checks.append({"path": witness["path"], "matchingRawDigest": hashlib.sha256(raw.encode()).hexdigest()
                           == witness["contentDigest"]})
        assert checks and all(row["matchingRawDigest"] for row in checks)
        related = [item for item in graph["assertions"].values()
                   if item["to"] == entity and item["type"] == "CONTAINS" and item.get("evidenceIds")]
        assert related
        proofs[entity] = checks
    for excluded in (second, third):
        assert excluded["ownership"]["applicationId"] not in graph["concepts"]
        assert excluded["ownership"]["moduleId"] not in graph["concepts"]
    projection = load(out / "workflow.json")["projection"]
    assert {binding["applicationId"], binding["moduleId"]} <= {item["concept"]["id"] for item in projection["children"]}
    save(out / "ar01-result.json", {
        "sourceCommit": PIN, "publishedRevision": graph["revision"], "registryRevision": registry["revision"],
        "snapshot": observed["snapshotId"], "candidateCounts": dict(Counter(item["resolution"] for item in observed["candidates"])),
        "coverageGaps": observed["coverageGaps"], "accepted": first, "rejected": second, "deferred": third,
        "recognizedAfterApproval": current, "priorPlan": prior["planDigest"], "staleScopeChecks": stale["checks"],
        "conceptCounts": dict(Counter(item["kind"] for item in graph["concepts"].values())),
        "relationshipCounts": dict(Counter(item["type"] for item in graph["assertions"].values())),
        "independentProofChecks": proofs,
    })
    transcript = load(out / "transcript.json")
    repeated = cli("operator", "guide", "start", "--source", record["initialInput"]["url"],
                   "--mode", "deterministic", "--objective", "Refresh the same source")
    reused = cli("operator", "guide", "preflight", repeated["id"], record["sourceApproval"])
    assert reused["readyForGeneration"] and reused["jobs"][0]["action"] == "REUSE"
    save(out / "repeat-preflight.json", reused)
    stage = cli("operator", "guide", "run", repeated["id"], reused["planDigest"])
    operation = stage["completed"][repo]["operation"]
    proposal_hash = stage["proposalId"].split(":", 1)[1]
    staged = load(root / "state" / "publication" / "proposals" / f"{proposal_hash}.json")
    assert operation == "REUSE" and graph["revision"] == staged["graph"]["revision"]
    save(out / "repeat-result.json", {"state": stage["state"], "planDigest": reused["planDigest"],
                                     "operation": operation, "repeatedGraphRevision": staged["graph"]["revision"],
                                     "initialGraphRevision": graph["revision"], "priorCanonicalIdentitiesPreserved": True})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for field in ("checkout", "run", "output"):
        parser.add_argument(field, type=Path)
    run(parser.parse_args())
