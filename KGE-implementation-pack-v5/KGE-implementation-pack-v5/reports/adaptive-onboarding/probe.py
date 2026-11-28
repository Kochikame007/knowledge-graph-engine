"""Reproduce Phase 1 probes using only isolated synthetic data."""

import argparse
from dataclasses import fields
import json
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

ROOT = next(folder for folder in Path(__file__).resolve().parents if (folder / "kge_v5").is_dir())
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "v5"))

from kge_v5.agents import RoleAdapter, propose_context
from kge_v5.context import ContextRequest
from kge_v5.explorer import explorer_payload, render_explorer
from kge_v5.knowledge_layout import KnowledgeLayout
from kge_v5.registry import RegistryError, approve_registry, setup
from test_end_to_end import ENTERPRISE, FIXTURE, _policy, evaluate_fixture
from test_unfamiliar_benchmark import run_warehouse


def inspect_registry(workspace):
    def propose(**form):
        return setup(workspace, {"enterpriseId": ENTERPRISE, **form}, actor="operator", policy=_policy)

    probes = {}
    try:
        propose(repositories=[{"id": "repo:standalone", "name": "Standalone"}])
    except RegistryError as error:
        probes["standalone"] = {"code": error.code, "fields": list(error.fields),
                                "registryWritten": (workspace / "config" / "scope.json").exists()}
    try:
        propose_context(workspace, "# Initial context", RoleAdapter("capture", "local-fixture", lambda _: None),
                        actor="operator", policy=_policy, approved_context_egress=lambda *_: True)
    except RegistryError as error:
        probes["markdownContext"] = {"code": error.code, "fields": list(error.fields)}
    calls = []
    probe_marker = "SYNTHETIC_PROBE_VALUE"

    def capture(payload):
        calls.append(probe_marker in json.dumps(payload))
        return {"enterpriseId": ENTERPRISE, "appCodes": [{"id": "appcode:alpha", "code": "001"}]}

    propose_context(workspace, {"enterpriseId": ENTERPRISE, "applications": [
        {"id": "app:sample", "name": f"password={probe_marker}", "appCodeId": "appcode:alpha"},
    ]}, RoleAdapter("capture", "local-fixture", capture), actor="operator", policy=_policy,
                    approved_context_egress=lambda *_: True)
    probes["contextEgress"] = {"fakeAdapterCalls": len(calls), "syntheticMarkerReachedInProcessAdapter": calls == [True]}
    initial = propose(appCodes=[{"id": "appcode:alpha", "code": "001"}, {"id": "appcode:beta", "code": "002"}],
                      repositories=[{"id": f"repo:{part}", "name": "Same display",
                                     "appCodeId": "appcode:alpha"} for part in ("first", "second")],
                      discoveries=[{"id": "discovery:alpha", "name": "Alpha", "appCodeRefs": ["appcode:alpha"]}])
    approved = approve_registry(workspace, initial, initial["digest"], actor="reviewer", policy=_policy)
    removal = propose(discoveries=[{"id": "discovery:alpha", "appCodeRefs": []}])
    probes["registryUpdate"] = {"sameDisplayNameRepoCount": len(approved["repositories"]),
                                "emptyMembershipListProducesNoDelta": not removal["changes"]}
    try:
        propose(repositories=[{"id": "repo:first", "appCodeId": "appcode:beta"}])
    except RegistryError as error:
        probes["registryUpdate"]["appCodeReassignment"] = error.code
    probes["contextRequestFields"] = [field.name for field in fields(ContextRequest)]
    return probes


def run(root):
    probes = root / "registration-probes"
    probes.mkdir()
    result = inspect_registry(probes)
    fixtures = root / "synthetic"
    fixtures.mkdir()

    def export(store, proposal, graph, consumer_only, scopes):
        layout = KnowledgeLayout(fixtures / "knowledge", ENTERPRISE)
        actor = "fixture-export"
        def policy(principal, operation, scope):
            return principal == actor and (operation == "read_revision" and scope == ENTERPRISE
                                           or operation in {"export_knowledge_layout", "read_knowledge_layout"}
                                           and scope == (ENTERPRISE, fixtures / "knowledge"))
        layout.export(store, actor=actor, policy=policy)
        assert layout.read(actor=actor, policy=policy) == graph

    fixture = evaluate_fixture(fixtures, verify_publication=export)
    graph = fixture.pop("graph")
    context = fixture.pop("context")
    (fixtures / "context.json").write_text(json.dumps(context, indent=2) + "\n", encoding="utf-8")
    payload = explorer_payload(graph, ["journey:switch"], allowed=lambda *_: True,
                               trace_kind="synthetic", trace=context["paths"][0]["assertionIds"])
    (fixtures / "explorer.html").write_text(render_explorer(payload), encoding="utf-8")
    (fixtures / "source-manifest.json").write_text(json.dumps({
        "dataset": "V5 synthetic consumer and provider", "commits": fixture["commits"],
        "verificationMode": "combined with in-process fixture roles", "expected": "existing fixtures/expected.json",
    }, indent=2) + "\n", encoding="utf-8")
    (fixtures / "ground-truth.json").write_bytes((FIXTURE / "expected.json").read_bytes())
    warehouse = root / "warehouse"
    warehouse.mkdir()
    commit = subprocess.check_output(["git", "-c", f"safe.directory={ROOT.as_posix()}",
                                      "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    return {"engineCommit": commit, "system": platform.system(), "machine": platform.machine(),
            "python": platform.python_version(), "targetedProbes": result,
            "governedSynthetic": {**fixture, "concepts": len(graph["concepts"]),
                                  "assertions": len(graph["assertions"]), "explorerViews": len(payload["views"])},
            "warehouse": run_warehouse(warehouse)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", type=Path, help="Create and keep a new isolated validation workspace")
    options = parser.parse_args()
    if options.workspace:
        destination = options.workspace.resolve()
        destination.mkdir()
        output = run(destination)
        (destination / "results.json").write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    else:
        with tempfile.TemporaryDirectory() as directory:
            output = run(Path(directory).resolve())
    print(json.dumps(output, indent=2))
