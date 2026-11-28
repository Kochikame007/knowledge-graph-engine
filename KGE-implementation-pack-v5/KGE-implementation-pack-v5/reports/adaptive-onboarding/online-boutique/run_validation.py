"""Reproduce the untouched guided CLI benchmark on an isolated checkout."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from validate_petclinic_rest import GRANTS, engine_identity, git

URL = "https://github.com/GoogleCloudPlatform/microservices-demo"
OBJECTIVE = "Generate application knowledge"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")


def main(args):
    out, root = args.output.resolve(), args.run.resolve()
    out.mkdir(parents=True, exist_ok=True)
    workspace, state = root / "knowledge", root / "state"
    host = root / "host.json"
    transcript = out / "transcript.json"
    events = load(transcript) if transcript.exists() else []
    results_file = out / "workflow.json"
    if args.phase == "start":
        assert not root.exists() and not results_file.exists()
        root.mkdir(parents=True)
        grants = {key: list(value) for key, value in GRANTS.items()}
        grants["reader"] += ["query_knowledge", "query_concept", "query_assertion", "query_binding",
                             "query_evidence", "query_coverage", "query_engineering", "export_explorer",
                             "explorer_concept", "explorer_assertion", "explorer_binding",
                             "explorer_evidence", "explorer_coverage", "explorer_engineering"]
        grants["reviewer"] += ["review_registry", "review_source_scope", "review_change"]
        tokens = {name: secrets.token_hex(32) for name in grants}
        save(root / "local-principals.json", tokens)
        save(host, {"enterpriseId": "enterprise:benchmark", "workspace": str(workspace),
                    "stateDirectory": str(state),
                    "principals": {actor: {"tokenSha256": hashlib.sha256(tokens[actor].encode()).hexdigest(),
                                           "grants": dict.fromkeys(ops, True)} for actor, ops in grants.items()}})
        record = {"engine": engine_identity(), "python": sys.version.split()[0],
                  "initialWorkspaceExisted": workspace.exists(), "initialInput": {"url": URL, "objective": OBJECTIVE}}
    else:
        record = load(results_file)
        assert record["engine"] == engine_identity()
        tokens = load(root / "local-principals.json")

    def cli(actor, *parts, expect=None):
        start = time.perf_counter()
        p = subprocess.run([sys.executable, "-B", "-m", "kge_v5", "--json", "--workspace", str(workspace),
                            "--host-config", str(host), *map(str, parts)],
                           env={**os.environ, "KGE_ACCESS_TOKEN": tokens[actor]},
                           capture_output=True, encoding="utf-8", errors="replace", timeout=240)
        entry = {"command": list(map(str, parts)), "actor": actor, "exit": p.returncode,
                 "elapsedSeconds": round(time.perf_counter() - start, 3)}
        try:
            entry["result"] = json.loads(p.stdout if p.returncode == 0 else p.stderr)
        except ValueError:
            entry["result"] = (p.stdout + p.stderr).strip()
        events.append(entry)
        save(transcript, events)
        if expect:
            assert p.returncode and entry["result"]["error"] == expect, entry
        else:
            assert p.returncode == 0, entry
        return entry["result"]

    if args.phase == "start":
        draft = cli("operator", "guide", "start", "--source", URL, "--objective", OBJECTIVE)
        record["draft"] = draft
        record["session"] = draft["id"]
        record["repositoryId"] = draft["intake"]["sources"][0]["repositoryId"]
        record["preflightBeforeMode"] = cli("operator", "guide", "preflight", draft["id"])
        record["answeredMode"] = cli("operator", "guide", "resume", draft["id"], "--mode", "deterministic")
        record["preflightBeforeSource"] = cli("operator", "guide", "preflight", draft["id"])
        request = cli("operator", "guide", "registry", draft["id"])
        record["registration"] = cli("reviewer", "registry", "review", request["id"])
        record["approvedRegistry"] = cli("reviewer", "registry", "approve", request["id"], request["digest"])
    elif args.phase == "approve":
        record["pin"] = args.pin
        request = cli("operator", "scope", "propose", record["repositoryId"], args.pin)
        cli("reviewer", "scope", "review", request["id"])
        record["sourceApproval"] = cli("reviewer", "scope", "approve", request["id"], request["digest"])["approvalId"]
        record["preflightBeforeBinding"] = cli("operator", "guide", "preflight", record["session"], record["sourceApproval"])
    elif args.phase == "context":
        repo = record["repositoryId"]
        question = "What dependencies and build definitions are declared?"
        selected = record["contexts"][question]["choices"][0]
        record["contextFollowups"] = {
            "clarification": {"selected": selected, "result": cli(
                "reader", "context", "objective", repo, question, "--seed", selected["id"])},
            "library": cli("reader", "context", "objective", repo, "Show the declaration of @grpc/grpc-js"),
        }
    else:
        checkout, repo, session = args.checkout.resolve(), record["repositoryId"], record["session"]
        assert git(checkout, "rev-parse", "HEAD").decode().strip() == record["pin"]
        cli("operator", "scope", "bind", repo, checkout, "--expected-origin", URL)
        plan = cli("operator", "guide", "preflight", session, record["sourceApproval"])
        record["ready"] = plan
        save(results_file, record)
        if not plan["readyForGeneration"]:
            return
        checkpoint = cli("operator", "guide", "run", session, plan["planDigest"])
        record["checkpoint"] = checkpoint
        proposal = checkpoint["proposalId"]
        cli("operator", "knowledge", "review", proposal)
        cli("publisher", "knowledge", "publish", proposal, expect="APPROVAL_REQUIRED")
        reviewed = cli("reviewer", "knowledge", "review", proposal)
        cli("reviewer", "knowledge", "approve", proposal, reviewed["digest"])
        publication = cli("publisher", "knowledge", "publish", proposal)
        record["publication"] = publication
        record["finalSession"] = cli("operator", "guide", "status", session)
        record["projection"] = cli("reader", "expand", repo)
        cli("reader", "explore", repo, "--output", out / "explorer.html")
        record["contexts"] = {objective: cli("reader", "context", "objective", repo, objective)
                              for objective in (OBJECTIVE, "How does checkout invoke payment and shipping?",
                                                "What dependencies and build definitions are declared?",
                                                "What services and deployment workloads are present?")}
        marker = publication["revision"].split(":")[1]
        graph = load(state / "publication" / "revisions" / f"{marker}.json")
        save(out / "published-graph.json", graph)
        staged = load(state / "publication" / "proposals" / (proposal.split(":")[1] + ".json"))
        contribution = staged["contributions"][repo]
        record["knowledge"] = {"concepts": dict(Counter(x["kind"] for x in graph["concepts"].values())),
                               "assertions": dict(Counter(x["type"] for x in graph["assertions"].values())),
                               "bindings": len(graph["bindings"]), "evidenceCount": len(graph["evidence"]),
                               "engineering": dict(Counter(x["kind"] for x in graph["engineering"][repo])),
                               "coverage": graph["coverageReports"][repo],
                               "unresolvedReferences": graph["unresolvedReferences"],
                               "verificationAuditCount": len(contribution["verificationAudit"]),
                               "extractionReceipts": contribution["extractionReceipts"],
                               "modelCalls": 0, "inputTokens": 0, "outputTokens": 0}
    save(results_file, record)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("start", "approve", "run", "context"))
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--pin")
    parser.add_argument("--checkout", type=Path)
    main(parser.parse_args())
