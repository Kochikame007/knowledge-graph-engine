"""Run read-only controls against an existing BENCH-02 publication."""

from argparse import ArgumentParser
import hashlib
import json
import os
from pathlib import Path
import secrets
from unittest.mock import patch

from kge_v5.__main__ import Commands, parser
from kge_v5.cli_host import LocalHost

from run import GRANTS, OBJECTIVE, save


def consume(path, summary):
    workspace = path / "knowledge"
    token = secrets.token_hex(32)
    host = {"enterpriseId": "enterprise:benchmark", "workspace": str(workspace),
            "stateDirectory": str(path / "state"), "models": {},
            "principals": {"reader": {"tokenSha256": hashlib.sha256(token.encode()).hexdigest(),
                                       "grants": dict.fromkeys(GRANTS["reader"].split(), True)}}}
    records = []

    def command(*args):
        with patch.dict(os.environ, {"KGE_ACCESS_TOKEN": token}):
            result = Commands(LocalHost(host, workspace)).run(parser().parse_args(
                ["--json", "--workspace", str(workspace), "--host-config", "isolated", *args]))
        records.append({"command": list(args), "result": result})
        return result

    repo = summary["repo"]
    page = command("expand", repo, "--limit", "2")
    assert len(page["children"]) == 2 and page["nextCursor"]
    second = command("expand", repo, "--limit", "2", "--cursor", page["nextCursor"])
    assert {row["concept"]["id"] for row in page["children"]}.isdisjoint(
        row["concept"]["id"] for row in second["children"])
    checkout = command("search", "checkoutservice", "--kind", "Application")["items"][0]["id"]
    child = command("expand", checkout)["children"][0]["concept"]
    assert child["kind"] == "Module"
    for direction in ("incoming", "outgoing"):
        command("connections", child["id"], "--direction", direction)
    command("engineering", child["id"])
    command("context", "objective", repo, "checkoutservice")
    command("context", "objective", repo, OBJECTIVE, "--seed", checkout)
    return records


if __name__ == "__main__":
    arguments = ArgumentParser()
    arguments.add_argument("scratch", type=Path)
    arguments.add_argument("output", type=Path)
    args = arguments.parse_args()
    modes = ("deterministic", "declarative")
    save(args.output / "query-controls.json", {mode: consume(args.scratch / mode, json.loads(
        (args.output / mode / "result.json").read_bytes())) for mode in modes})
