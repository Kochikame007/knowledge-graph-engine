"""Emit or compare deterministic evidence for the V5 native release gate."""

import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from kge_v5.graph.compiler import canonical_json
from kge_v5.sources.evidence import SnapshotReader
from kge_v5.acquisition.extraction import extract_snapshot
from kge_v5.sources.registry import _digest, approve_registry, setup
from kge_v5.sources.source import LocalBinding, approve_source_scope, propose_source_scope
from test_end_to_end import ENTERPRISE, _fixture_git, _policy, evaluate_fixture
from test_unfamiliar_benchmark import run_warehouse


def _portable_digests(workspace):
    names = ("polyglot", "library", "infrastructure", "unsupported")
    proposal = setup(workspace, {
        "enterpriseId": ENTERPRISE,
        "appCodes": [{"id": "appcode:fixture", "code": "001"}],
        "repositories": [{"id": f"repo:{name}", "name": name, "appCodeId": "appcode:fixture"}
                         for name in names],
    }, actor="operator", policy=_policy)
    approve_registry(workspace, proposal, proposal["digest"], actor="reviewer", policy=_policy)
    output = {}
    for name in names:
        root = workspace / name
        commit = _fixture_git(root, f"portability/{name}")
        repo = f"repo:{name}"
        planned = propose_source_scope(workspace, ENTERPRISE, repo, commit, actor="operator", policy=_policy)
        scope = approve_source_scope(workspace, planned, planned["digest"], actor="reviewer", policy=_policy)
        reader = SnapshotReader(workspace, scope, LocalBinding(repo, root), actor="operator", policy=_policy)
        output[name] = {"commit": commit, "digest": _digest(extract_snapshot(reader))}
    return output


def record(destination):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        (root / "engineering").mkdir()
        (root / "portability").mkdir()
        (root / "warehouse").mkdir()
        fixture = evaluate_fixture(root / "engineering")
        portability = _portable_digests(root / "portability")
        warehouse = run_warehouse(root / "warehouse")
    engine_commit = subprocess.check_output(
        ["git", "-c", f"safe.directory={ROOT.as_posix()}", "-C", str(ROOT), "rev-parse", "HEAD"],
        text=True,
    ).strip()
    if expected := os.environ.get("GITHUB_SHA"):
        assert engine_commit == expected, (engine_commit, expected)
    artifact = {
        "system": platform.system(), "machine": platform.machine(),
        "python": platform.python_version(),
        "engineCommit": engine_commit,
        "git": subprocess.check_output(["git", "--version"], text=True).strip(),
        "fixture": {
            "graph": fixture["revision"], "commits": fixture["commits"],
            "traversal": _digest(fixture["context"]), "portability": portability,
            "warehouse": {key: warehouse[key] for key in ("revision", "commits", "adapterVersions")},
        },
    }
    destination.write_text(canonical_json(artifact) + "\n", encoding="utf-8")
    print(canonical_json(artifact))


def compare(directory):
    reports = [json.loads(path.read_text(encoding="utf-8"))
               for path in sorted(directory.rglob("release-evidence.json"))]
    expected = {("Windows", "amd64"), ("Linux", "x86_64"), ("Darwin", "arm64"), ("Darwin", "x86_64")}
    observed = {(item["system"], item["machine"].lower()) for item in reports}
    assert len(reports) == 4 and expected == observed, (expected, observed)
    assert {item["python"] for item in reports} == {"3.12.10"}, reports
    assert len({item["engineCommit"] for item in reports}) == 1, reports
    assert all(item["fixture"] == reports[0]["fixture"] for item in reports), reports
    print(canonical_json(reports))


if __name__ == "__main__":
    operation, destination = sys.argv[1:]
    if operation == "record":
        record(Path(destination))
    elif operation == "compare":
        compare(Path(destination))
    else:
        raise SystemExit("Expected record or compare")
