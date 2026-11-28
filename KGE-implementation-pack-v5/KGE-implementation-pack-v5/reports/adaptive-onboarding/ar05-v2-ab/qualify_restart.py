"""Run the Anvil persistence qualification across two distinct Python processes."""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from test_declarative_acquisition import FIRST, SECOND, DeclarativeGuidedTests


def phase(location, scenario):
    fixture = DeclarativeGuidedTests()
    fixture.root = location
    fixture.workspace = location / "knowledge"
    fixture.paths, fixture.approvals = {}, {}
    fixture.auth = {"actor": "operator", "policy": fixture.policy}
    first_path = location / "first.json"
    if scenario == "first":
        fixture.workspace.mkdir()
        fixture.pins = {}
        fixture.reopen()
        installed, _ = fixture.install("anvil")
        fixture.source(FIRST, "anvil-first")
        first = fixture.publish(FIRST)
        record = {"processId": os.getpid(), "capabilityId": installed["id"],
                  "repo": FIRST, "result": first}
        first_path.write_text(json.dumps(record), encoding="utf-8")
        return
    first = json.loads(first_path.read_text(encoding="utf-8"))
    fixture.pins = {FIRST: first["result"]["sourcePin"]}
    fixture.reopen()
    fixture.source(SECOND, "anvil-second")
    second = fixture.publish(SECOND)
    assert os.getpid() != first["processId"]
    assert second["assessment"]["matchedCapabilities"] == first["result"]["assessment"]["matchedCapabilities"]
    assert second["assessment"]["matchedCapabilities"][0]["id"] == first["capabilityId"]
    assert fixture.store._graph(first["result"]["publishedRevision"])["revision"] == first["result"]["publishedRevision"]
    record = {"distinctProcesses": True, "capability": second["assessment"]["matchedCapabilities"][0],
              "repositoryA": {"repositoryId": FIRST, "pin": first["result"]["sourcePin"],
                              "revision": first["result"]["publishedRevision"],
                              "metrics": first["result"]["assessment"]["metrics"]},
              "repositoryB": {"repositoryId": SECOND, "pin": second["sourcePin"],
                              "revision": second["publishedRevision"], "metrics": second["assessment"]["metrics"]},
              "historicalRevisionReadable": True}
    (location / "result.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def run(output):
    with TemporaryDirectory() as folder:
        location = Path(folder).resolve()
        for scenario in ("first", "second"):
            subprocess.run([sys.executable, "-B", __file__, str(location), scenario], check=True)
        output.write_bytes((location / "result.json").read_bytes())


if __name__ == "__main__":
    if len(sys.argv) == 3:
        phase(Path(sys.argv[1]), sys.argv[2])
    else:
        run(Path(sys.argv[1]))
