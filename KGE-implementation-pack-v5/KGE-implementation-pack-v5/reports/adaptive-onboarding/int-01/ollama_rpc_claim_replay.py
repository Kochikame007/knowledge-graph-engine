"""Replay the four recorded fabricated plans through guided publication with transport blocked."""

import argparse
from collections import Counter
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

from kge_v5.acquisition.adaptive import AdaptiveReply
from kge_v5.graph.query import GraphQuery
from kge_v5.providers.model_ollama import OllamaProvider
from kge_v5.sources.evidence import SnapshotReader


def check_native_graph(graph, source):
    ranges = set()
    for record in graph["evidence"].values():
        content = subprocess.check_output(
            ["git", "-C", source, "show", f"HEAD:{record['path']}"], timeout=15,
        ).decode().replace("\r\n", "\n").replace("\r", "\n")
        if record["startLine"] is not None:
            content = "\n".join(content.split("\n")[record["startLine"] - 1:record["endLine"]])
            ranges.add(record["id"])
        assert sha256(content.encode()).hexdigest() == record["contentDigest"]
    assert len(ranges) == 4, ranges
    root, = [key for key, row in graph["concepts"].items() if row["kind"] == "Repository"]
    with (patch.object(SnapshotReader, "read", side_effect=AssertionError("graph read source")) as read,
          patch.object(SnapshotReader, "_read", side_effect=AssertionError("graph read blob")) as raw):
        allowed = GraphQuery(graph, allowed=lambda *_: True)
        targets = [row for row in graph["assertions"].values() if row["type"] in {"REQUEST_SCHEMA", "RESPONSE_SCHEMA"}]
        for edge in targets:
            assert allowed.paths(edge["from"], edge["to"], edge_types={edge["type"]})["paths"]
        for citation in ranges:
            denied = GraphQuery(graph, allowed=lambda kind, key: (kind, key) != ("evidence", citation))
            visible = {row["id"] for row in denied.traverse([root])["assertions"]}
            for edge in targets:
                if citation in edge["evidenceIds"]:
                    assert edge["id"] not in visible
        assert read.call_count == raw.call_count == 0
    return len(ranges)


def run(source, evidence_root, scratch, expect_derived=False):
    captured = evidence_root / "run"
    driver = runpy.run_path(str(evidence_root / "guided_fixture.py"))
    guided = driver["guided"]

    class CapturedLane:
        def __init__(self, port, logs, evidence, pinned_source):
            self.port = port
            self.count = Counter()
            self.calls = []

        def provider_role(self, role):
            adapter = OllamaProvider({
                "type": "ollama", "url": f"http://127.0.0.1:{self.port}", "allowLoopbackHttp": True,
                "localOnly": True, "version": "int01-fabricated-1", "model": driver["MODEL"],
                "modelDigest": driver["MODEL_DIGEST"], "contextTokens": 8192, "timeoutSeconds": 240,
                "adaptiveRoleCalls": 2, "think": False, "identity": "ollama-int01-" + role,
                "destination": driver["DEST"][role],
            }).adapter()

            def replay(request, deadline=None):
                self.count[role] += 1
                ordinal = self.count[role]
                assert ordinal <= 2 and request["role"] == (
                    "adaptive-planner" if role == "generation" else "adaptive-verifier")
                filename = captured / f"{role}-{ordinal}.result.json"
                recording = json.loads(filename.read_text(encoding="utf-8"))
                plan = recording["adapterPlan"]
                assert plan["requirementId"] == request["requirement"]["requirementId"]
                historical_request = json.loads(
                    (captured / f"{role}-{ordinal}.claim.json").read_text(encoding="utf-8"))["request"]
                assert request["feedback"] == historical_request["feedback"]
                self.calls.append({"role": role, "ordinal": ordinal})
                usage = recording["usage"]
                return AdaptiveReply(plan, usage["total"], usage["prompt"], usage["completion"])

            return replace(adapter, run=replay, run_until=replay)

    outputs = scratch / "evidence"
    outputs.mkdir()
    guided.__globals__["Lane"] = CapturedLane
    with patch("http.client.HTTPConnection", side_effect=AssertionError("offline replay called transport")) as network:
        result = guided(source, scratch, 51799 if expect_derived else 56681, None, outputs)
        network.assert_not_called()

    assert result["stage"] == "PUBLISHED", result["stage"]
    assert result["attemptedRoles"] == {"generation": 2, "verification": 2}
    assert result["graphSourceReads"] == 0
    graph = json.loads((outputs / "graph.json").read_text(encoding="utf-8"))
    counts = Counter(row["kind"] for row in graph["concepts"].values())
    assert counts["InterfaceContract"] == counts["DataContract"] == 2
    operations = [row for row in graph["concepts"].values() if row["kind"] == "InterfaceOperation"]
    links = [row for row in graph["assertions"].values() if row["type"] in {"REQUEST_SCHEMA", "RESPONSE_SCHEMA"}]
    rejections = [row for requirement in result["assessment"]["requirements"] for row in requirement["unverified"]]
    if expect_derived:
        assert {row["properties"]["operation"] for row in operations} == {"Lookup", "Check"}
        assert len(links) == 4
        witness_rejections = [row for item in result["assessment"]["requirements"]
                              for row in item["independentWitnesses"]["rejections"]]
        assert any(row["reason"] == "MISSING_TYPE_DEFINITION" for row in witness_rejections), witness_rejections
        assert len(result["verificationProvenance"]["nativeRpcDependencies"]) == 2
        exact = check_native_graph(graph, source)
    else:
        assert not operations and not links
        assert sum(row["reason"] == "NO_INDEPENDENT_WITNESS" for row in rejections) == 3, rejections
        exact = 0
    print(json.dumps({"interfaces": 2, "schemas": 2, "operations": len(operations), "schemaLinks": len(links),
                      "providerRequests": 0, "graphSourceReads": 0,
                      "distinctDeclarationCitations": exact,
                      "revision": graph["revision"]}, sort_keys=True))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("evidence_root", type=Path)
    cli.add_argument("--expect-derived", action="store_true")
    args = cli.parse_args()
    with TemporaryDirectory(prefix="kge-rpc-claim-replay-") as directory:
        run(args.source.resolve(), args.evidence_root.resolve(), Path(directory), args.expect_derived)
