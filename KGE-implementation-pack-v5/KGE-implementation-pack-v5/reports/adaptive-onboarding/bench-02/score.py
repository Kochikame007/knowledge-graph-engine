"""Score completed publications against the separately produced source inventory."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import subprocess


def load(path):
    return json.loads(path.read_bytes())


def counts(graph):
    return {"ontology": graph["ontologyVersion"], "revision": graph["revision"],
            "concepts": len(graph["concepts"]), "assertions": len(graph["assertions"]),
            "evidence": len(graph["evidence"]), "engineering": sum(map(len, graph["engineering"].values())),
            "bindings": len(graph["bindings"]), "unresolvedReferences": len(graph["unresolvedReferences"]),
            "conceptKinds": dict(Counter(row["kind"] for row in graph["concepts"].values())),
            "assertionTypes": dict(Counter(row["type"] for row in graph["assertions"].values()))}


def resource_usage(trace):
    phases, calls = Counter(), Counter()
    for item in trace:
        phases.update(item["metrics"]["phasesSeconds"])
        calls.update(item["metrics"]["phaseCalls"])
    run = next((item["metrics"] for item in trace if item["command"][:2] == ["guide", "run"]), None)
    return {key: sum(item["metrics"][key] for item in trace) for key in ("readerCalls", "sourceBytes", "gitBlobBytes")} | {
        "distinctReadPaths": len({path for item in trace for path in item["metrics"]["sourcePaths"]}),
        "peakPythonTracedBytes": max(item["metrics"]["pythonPeakBytes"] for item in trace),
        "assessmentCommandSeconds": sum(item["metrics"]["elapsedSeconds"] for item in trace
                                        if item["command"][:2] in (["guide", "preflight"], ["guide", "assess"])),
        "phasesSeconds": dict(phases), "phaseCalls": dict(calls), "generationCommand": run}


def score(graph, result, contribution, reference, blob):
    expected = {row["id"]: row for row in reference["assertions"]}
    observed = {}
    evidence, nodes, edges = graph["evidence"], graph["concepts"], graph["assertions"]
    repo = result["repo"]

    def record(kind, subject, target, supports):
        key = "|".join((kind, subject, target))
        observed[key] = {"evidence": supports, "kind": kind}

    record("repository", "Online Boutique", reference["origin"], [result["publication"]["source"]])
    for unit in result["ready"]["jobs"][0]["moduleCandidates"]:
        component = unit["path"].split("/")[1]
        for row in unit["manifests"]:
            record("technology", component, row["technology"], [row["path"]])
    engine_structure = {row["name"]: row for row in result["structuralReview"]["candidates"]
                        if row["id"] in result["acceptedEngineCandidateIds"]}
    bad_ownership, owner_proof = [], []
    for name, row in engine_structure.items():
        app = nodes.get(row["ownership"].get("applicationId"), {})
        module = nodes.get(row["ownership"].get("moduleId"), {})
        expected_joins = [(repo, app.get("id")), (repo, module.get("id")), (app.get("id"), module.get("id"))]
        joins = [next((edge for edge in edges.values() if edge["type"] == "CONTAINS"
                       and (edge["from"], edge["to"]) == pair), None) for pair in expected_joins]
        if not all(join and join.get("evidenceIds") for join in joins):
            bad_ownership.append(name)
            continue
        valid_source = [evidence[key]["path"] for key in module["evidenceIds"]]
        if not any(path.startswith(row["path"] + "/") for path in valid_source):
            bad_ownership.append(name)
            continue
        own = {key for join in joins for key in join["evidenceIds"]}
        owner_proof.append({"component": name, "scopePath": row["path"], "joins": [join["id"] for join in joins],
                            "evidence": sorted(own)})
        home = "/".join(row["path"].split("/")[:2])
        record("component", name, home, sorted(own))
        record("application", name, home, app["evidenceIds"])
        record("module", name, row["path"], module["evidenceIds"])

    for edge in edges.values():
        if edge["type"] != "DEPENDS_ON_LIBRARY" or nodes[edge["to"]]["properties"]["ecosystem"] != "npm":
            continue
        for use in edge["properties"]["uses"]:
            path = evidence[edge["evidenceIds"][0]]["path"]
            record("npmDependency", path, f"{nodes[edge['to']]['name']}@{use['range']} [{use['scope']}]", edge["evidenceIds"])
    for row in graph["engineering"][repo]:
        if row["kind"] == "pipeline.workflow.declared":
            record("ciWorkflow", evidence[row["evidenceIds"][0]]["path"], row["name"], row["evidenceIds"])

    integrity = []
    for key, row in evidence.items():
        text = blob(row["path"])
        if row["startLine"] is not None:
            text = "\n".join(text.splitlines()[row["startLine"] - 1:row["endLine"]])
        expected_digest = hashlib.sha256(text.encode()).hexdigest()
        outcome = "exact" if expected_digest == row["contentDigest"] else "unexplained_mismatch"
        if outcome != "exact":
            # Independent check of the previously documented workflow permission false positive.
            after = re.sub(r"(?im)(id-token\s*:\s*)[\w-]+", r"\1[REDACTED]", text)
            if hashlib.sha256(after.encode()).hexdigest() == row["contentDigest"]:
                outcome = "matches_id_token_redaction"
        integrity.append({"id": key, "path": row["path"], "outcome": outcome})
    normalized = Counter((node["kind"], node.get("ownerId"), node["name"]) for node in nodes.values()
                         if node["kind"] in {"Application", "Module", "InterfaceContract", "InterfaceOperation", "DataContract"})
    totals = {}
    for layer in ("L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8"):
        target = {key for key, val in expected.items() if val["layer"] == layer}
        produced = {key for key in observed if observed[key]["kind"] in {expected[key]["kind"] for key in target}}
        hit = sorted(target & produced)
        totals[layer] = {"expected": len(target), "correct": len(hit), "missing": len(target - produced),
                         "incorrect": len(produced - target), "recall": len(hit) / len(target) if target else None,
                         "precision": len(hit) / len(produced) if produced else None,
                         "establishedIds": hit, "missingIds": sorted(target - produced),
                         "incorrectIds": sorted(produced - target)}
    hit = sum(row["correct"] for row in totals.values())
    false = sum(row["incorrect"] for row in totals.values())
    # A sparse result has valid precision in this comparable subset and low recall over reference coverage.
    assert not set(nodes).intersection(edges)
    return {"graph": counts(graph), "layers": totals, "positiveMatches": {key: val for key, val in observed.items() if key in expected},
            "precision": hit / (hit + false) if hit + false else None, "recall": hit / len(expected),
            "evidenceIntegrity": dict(Counter(row["outcome"] for row in integrity)), "evidenceDetails": integrity,
            "ownership": owner_proof, "incorrectOwnership": bad_ownership,
            "duplicateComparableIdentities": [list(key) for key, n in normalized.items() if n > 1],
            "unsupportedGraphKinds": sorted({"InterfaceContract", "InterfaceOperation", "DataContract", "Invocation", "CodeSymbol"}
                                            - {node["kind"] for node in nodes.values()}),
            "missingRelationshipEvidence": [key for key, edge in edges.items() if not edge.get("evidenceIds")
                                            or any(proof not in evidence for proof in edge["evidenceIds"])],
            "serviceTopologyDisconnected": sorted(engine_structure) if not graph["bindings"] and not any(
                edge["type"] in {"CALLS", "INVOKES"} for edge in edges.values()) else [],
            "verificationAuditCount": len(contribution["verificationAudit"]),
            "semanticReview": bool(contribution.get("semanticReview")),
            "extractionReceiptCount": len(contribution["extractionReceipts"]),
            "sourceObservationCounts": dict(Counter(row["kind"] for row in
                                                   contribution["acquisitionObservations"]["records"].values())),
            "engineeringCandidates": len(contribution["engineeringCandidates"]),
            "coverage": graph["coverageReports"][repo]["totals"],
            "objectiveReassessment": result["assessment"]["requirementStatuses"]}


def main(root, output):
    ref = load(output / "reference-graph.json")

    @lru_cache(maxsize=None)
    def blob(path):
        return subprocess.check_output(["git", "-c", f"safe.directory={root.as_posix()}", "-C", str(root),
                                        "show", f"{ref['sourcePin']}:{path}"]).decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")

    results = {}
    for mode in ("deterministic", "combined", "adaptive", "declarative"):
        path = output / mode
        result = load(path / "result.json")
        fields = {"status": result["status"], "elapsedSeconds": result["elapsedSeconds"],
                  "resourceUsage": resource_usage(load(path / "transcript.json")), "modelCalls": result["modelCalls"]}
        if result["status"] == "PUBLISHED":
            fields.update(score(load(path / "published-graph.json"), result, load(path / "contribution.json"), ref, blob))
        else:
            fields["blockers"] = result["blockers"]
            fields["scoring"] = "not executed"
        results[mode] = fields
    previous = output.parent / "online-boutique"
    historic = counts(load(previous / "published-graph.json"))
    historical_job = load(previous / "workflow.json")["ready"]["jobs"][0]
    historic["eligibleFiles"] = historical_job["inventory"]["files"]
    historic["structuralCandidates"] = len(historical_job["moduleCandidates"])
    newer = output.parent / "ar01" / "online-boutique" / "published-graph.json"
    payload = {"historicalOriginal": historic, "historicalAR01": counts(load(newer)), "modes": results}
    (output / "scores.json").write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("checkout", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    main(args.checkout.resolve(), args.output.resolve())
