"""Measure the current per-job gate with an isolated, synthetic two-repository batch."""

import json
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

ROOT = next(folder for folder in Path(__file__).resolve().parents if (folder / "kge_v5").is_dir())
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests/v5"))

from kge_v5.publication import RevisionStore
from kge_v5.queue import IngestionQueue
from kge_v5.runtime import IngestionRuntime
from test_end_to_end import ENTERPRISE, _adapter_factory, _fake_generate, _fake_verify, _policy, evaluate_fixture


def record(workspace):
    result = {}

    def verify_execution(fixture, approvals, _):
        store = RevisionStore(workspace / "batch-store", ENTERPRISE)
        queue = IngestionQueue(workspace / "batch-queue", fixture.onboarding.workspace, ENTERPRISE, store)
        calls = []

        def spy(role, implementation):
            def observed(request):
                calls.append({"role": role, "repositoryId": request["repositoryId"]})
                return implementation(request)
            return observed

        def policy(actor, operation, scope):
            return _policy(actor, operation, scope) and not (
                operation == "model_egress" and scope[1] == "repo:provider" and scope[-1] == "fake-verify"
            )

        factory = _adapter_factory(spy("generation", _fake_generate), spy("verification", _fake_verify))
        runtime = IngestionRuntime(fixture.onboarding, queue, store, adapter_factory=factory)
        execution = {"actor": "operator", "policy": policy}
        plan = runtime.create(approvals, mode="combined", profile="fixture", **execution)
        states = lambda data: [job["state"] for job in data["jobs"]]
        result["initialJobStates"] = states(plan)
        first = runtime.run_next(plan["id"], approvals, **execution)
        result["firstRunStates"] = states(first)
        result["modelCallsAfterFirstRun"] = list(calls)
        result["activeBeforePublication"] = store.published(actor="reader", policy=policy)
        pending = first["jobs"][0]["proposalId"]
        proposal = store.review(pending, **execution)
        store.approve(pending, proposal["digest"], actor="reviewer", policy=policy)
        accepted = store.publish(pending, actor="publisher", policy=policy)["revision"]
        next_run = runtime.run_next(plan["id"], approvals, **execution)
        result["secondRunStates"] = states(next_run)
        result["secondJobDiagnostic"] = next_run["jobs"][1]["diagnostic"]
        result["modelCallsDuringDeniedJob"] = len(calls) - len(result["modelCallsAfterFirstRun"])
        result["activeUnchangedAfterDeniedJob"] = store.published(actor="reader", policy=policy)["revision"] == accepted
        result["transport"] = "in-process synthetic role adapters"

    evaluate_fixture(workspace, verify_execution=verify_execution)
    return result


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        evidence = record(Path(directory).resolve())
    commit = subprocess.check_output(["git", "-c", f"safe.directory={ROOT.as_posix()}",
                                      "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    print(json.dumps({"commit": commit, "system": platform.system(), "machine": platform.machine(),
                      "python": platform.python_version(), **evidence}, indent=2))
