"""Replay the four recorded fabricated plans through guided publication with transport blocked."""

import argparse
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from unittest.mock import patch

from kge_v5.acquisition.adaptive import AdaptiveReply
from kge_v5.providers.model_ollama import OllamaProvider


def run(source, evidence_root, scratch):
    captured = evidence_root / "run"
    driver = runpy.run_path(str(evidence_root / "guided_fixture.py"))
    guided = driver["guided"]

    class CapturedLane:
        def __init__(self, port, logs, evidence, pinned_source):
            self.count = Counter()
            self.calls = []

        def provider_role(self, role):
            adapter = OllamaProvider({
                "type": "ollama", "url": "http://127.0.0.1:56681", "allowLoopbackHttp": True,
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
        result = guided(source, scratch, 56681, None, outputs)
        network.assert_not_called()

    assert result["stage"] == "PUBLISHED", result["stage"]
    assert result["attemptedRoles"] == {"generation": 2, "verification": 2}
    assert result["graphSourceReads"] == 0
    graph = json.loads((outputs / "graph.json").read_text(encoding="utf-8"))
    counts = Counter(row["kind"] for row in graph["concepts"].values())
    assert counts["InterfaceContract"] == counts["DataContract"] == 2
    assert counts["InterfaceOperation"] == 0
    assert not any(row["type"] in {"REQUEST_SCHEMA", "RESPONSE_SCHEMA"} for row in graph["assertions"].values())
    rejections = [row for requirement in result["assessment"]["requirements"] for row in requirement["unverified"]]
    assert sum(row["reason"] == "NO_INDEPENDENT_WITNESS" for row in rejections) == 3, rejections
    print(json.dumps({"interfaces": 2, "schemas": 2, "operations": 0, "schemaLinks": 0,
                      "malformedOperationsWithheld": 3, "providerRequests": 0, "graphSourceReads": 0,
                      "revision": graph["revision"]}, sort_keys=True))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("evidence_root", type=Path)
    args = cli.parse_args()
    with TemporaryDirectory(prefix="kge-rpc-claim-replay-") as directory:
        run(args.source.resolve(), args.evidence_root.resolve(), Path(directory))
