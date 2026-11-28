"""Capture GATE-01 from the authorized reader and an archived publication."""

from argparse import ArgumentParser
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import secrets
from unittest.mock import patch

from kge_v5.__main__ import Commands, parser
from kge_v5.cli_host import LocalHost


QUESTION = ("If the PaymentService.Charge operation or its ChargeRequest schema changes, which implementations, "
            "consumers, application modules and deployment components could be affected, and what evidence "
            "supports each conclusion?")
GRANTS = ("query_knowledge query_concept query_assertion query_binding query_evidence query_coverage "
          "query_engineering query_reference_state request_scoped_context harness_concept harness_assertion "
          "harness_binding harness_evidence harness_coverage harness_engineering")


def run(root, archive):
    workspace = root / "knowledge"
    token = secrets.token_hex(32)
    host = {"enterpriseId": "enterprise:benchmark", "workspace": str(workspace),
            "stateDirectory": str(root / "state"), "models": {},
            "principals": {"reader": {"tokenSha256": hashlib.sha256(token.encode()).hexdigest(),
                                       "grants": dict.fromkeys(GRANTS.split(), True)}}}
    trace = []

    def query(*args):
        with patch.dict(os.environ, {"KGE_ACCESS_TOKEN": token}):
            result = Commands(LocalHost(host, workspace)).run(parser().parse_args(
                ["--json", "--workspace", str(workspace), "--host-config", "isolated", *args]))
        trace.append({"command": list(args), "result": result})
        return result

    archived = json.loads(archive.read_bytes())
    app = query("search", "paymentservice", "--kind", "Application")["items"][0]
    module = query("expand", app["id"])["children"][0]["concept"]
    checkout = query("search", "checkoutservice", "--kind", "Application")["items"][0]
    for name, kind in (("PaymentService", "InterfaceContract"), ("Charge", "InterfaceOperation"),
                       ("ChargeRequest", "DataContract")):
        query("search", name, "--kind", kind)
    for node in (app, module):
        for direction in ("incoming", "outgoing"):
            query("connections", node["id"], "--direction", direction)
        impact = query("impact", node["id"])
        assert impact["revision"] == archived["revision"]
        for relation in ("INVOKES", "CALLS", "CONTAINS"):
            query("traverse", node["id"], "--target", checkout["id"], "--direction", "both",
                  "--depth", "2", "--type", relation)
    repo = next(row["id"] for row in archived["concepts"].values() if row["kind"] == "Repository")
    query("context", "objective", repo, QUESTION)
    seeded = query("context", "objective", repo, QUESTION, "--seed", app["id"])
    assert seeded["revision"] == archived["revision"]
    return {"revision": archived["revision"], "question": QUESTION, "input": "published knowledge only",
            "conceptKinds": Counter(row["kind"] for row in archived["concepts"].values()),
            "relationshipTypes": Counter(row["type"] for row in archived["assertions"].values()),
            "bindings": len(archived["bindings"]),
            "applicationEvidence": [archived["evidence"][key] for key in app["evidenceIds"]],
            "trace": trace}


if __name__ == "__main__":
    cli = ArgumentParser()
    cli.add_argument("reader_workspace", type=Path, help="Existing deterministic run directory with knowledge and state")
    cli.add_argument("published_graph", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    result = run(args.reader_workspace.resolve(), args.published_graph)
    with args.output.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write("\n")
