"""Plan, build and publish a standalone graph for the CLI or browser."""

from argparse import Namespace
from pathlib import Path
from tempfile import TemporaryDirectory

from kge_v5.graph.compiler import canonical_json
from kge_v5.local.artifacts import require_empty_output as _output_ready, write_json_record as _save
from kge_v5.local.source_identity import repository_identity
from kge_v5.sources.registry import RegistryError

from . import document, planning


def _dispatch(output, discovered):
    plan = discovered.plan
    lane = plan["adapter"]["id"]
    if lane == "markdown":
        return document.write(output, plan["source"], discovered.document)
    root, commit, _, _ = discovered.pinned
    if lane == "java":
        from kge_v5.local_java.build_service import build as build_java

        return build_java(Namespace(checkout=root, commit=commit, output=output),
                          pinned=discovered.pinned, repository=discovered.repository)
    from kge_v5.local_go.build_service import build as build_go

    args = Namespace(checkout=root, github_url=None, commit=commit, output=output, target=None, go_release=None,
                     tag=[], include_tests=False, include_examples=False)
    return build_go(args, pinned=discovered.pinned, repository_name=discovered.repository[1])


def _coverage(result, output):
    if "coverage" in result and "representedEntries" in result["coverage"]:
        return result["coverage"]
    from json import loads

    ledger = loads((output / "summary.json").read_bytes())["coverage"]
    records = ledger["pathCoverage"].values()
    return {"trackedEntries": ledger["trackedEntries"],
            "admittedEntries": sum(item.get("admitted", item.get("attempted", False)) for item in records),
            "representedEntries": sum(item["represented"] for item in records)}


def _write(output, plan, status, reason, *, discovered=None, onboarding_receipt=None, existing_graph_context=None):
    encoded = (canonical_json(plan) + "\n").encode()
    if len(encoded) > planning.MAX_PLAN_BYTES:
        raise RegistryError("LOCAL_PLAN_BUDGET_EXCEEDED")
    result = {"schemaVersion": planning.SCHEMA, "status": status, "reason": reason,
              "planId": plan["planId"], "source": plan["source"], "adapter": plan["adapter"],
              "discovery": plan["discovery"], "artifacts": {"plan": "plan.json", "status": "status.json"},
              "coverage": {"trackedEntries": len(plan["inventory"]), "admittedEntries": 0, "representedEntries": 0}}
    with TemporaryDirectory(prefix=".kge-local-intake-", dir=output.parent) as staging:
        temporary = Path(staging) / "result"
        if discovered is None:
            temporary.mkdir()
        else:
            built = _dispatch(temporary, discovered)
            # The existing builders consume the same already-pinned tree. Before
            # publishing, also recheck working-tree cleanliness and repo identity.
            if discovered.pinned is not None:
                root, commit, tree, _ = discovered.pinned
                returned_tree = built.get("tree", built["snapshot"].get("tree"))
                planning.check_checkout(root, commit, plan["inventory"])
                if (returned_tree != tree or built["snapshot"]["commit"] != commit
                        or repository_identity(root) != discovered.repository):
                    raise RegistryError("LOCAL_INPUT_CHANGED")
            result["revision"] = built["revision"]
            result["coverage"] = _coverage(built, temporary)
            result["artifacts"].update({key: str(path).replace("\\", "/").rsplit("/", 1)[-1]
                                        for key, path in built["artifacts"].items()})
        (temporary / "plan.json").write_bytes(encoded)
        if onboarding_receipt is not None:
            _save(temporary, "onboarding-receipt.json", onboarding_receipt)
            result["artifacts"]["onboardingReceipt"] = "onboarding-receipt.json"
        if existing_graph_context is not None:
            _save(temporary, "existing-graph-context.json", existing_graph_context)
            result["artifacts"]["existingGraphContext"] = "existing-graph-context.json"
        _save(temporary, "status.json", result)
        _output_ready(output)
        if output.exists():
            output.rmdir()
        temporary.rename(output)
    return result


_STALE = {"SOURCE_NOT_FOUND", "UNSAFE_PATH", "DIRTY_CHECKOUT", "REVISION_UNAVAILABLE", "SOURCE_IDENTITY_MISMATCH",
          "GIT_BLOB_UNAVAILABLE", "GIT_BLOB_CHANGED", "LOCAL_INPUT_CHANGED", "UNSUPPORTED_CHECKOUT_CONFIG",
          "UNSUPPORTED_CHECKOUT_INDEX"}


def build(args):
    if (args.language or args.commit or bool(args.plan) != bool(args.plan_id)
            or args.plan and (args.plan_only or args.objective is not None)):
        raise RegistryError("INVALID_ARGUMENT")
    output = planning.local_path(args.output, fresh=True)
    _output_ready(output)
    saved = None
    active = None
    if args.plan:
        # Compare the explicit lexical input binding before any source access.
        input_path = args.input.absolute()
        saved = planning.read_plan(args.plan, args.plan_id, input_path)
    try:
        path = planning.local_path(args.input)
        if output == path or path.is_dir() and output.is_relative_to(path):
            raise RegistryError("OUTPUT_WITHIN_SOURCE")
        if saved and saved["source"]["kind"] == "git" and output.is_relative_to(path):
            raise RegistryError("OUTPUT_WITHIN_SOURCE")
        discovered = planning.discover(path, saved["objective"] if saved else args.objective, expected=saved)
        plan = discovered.plan
        active = plan
        if saved and plan != saved:
            return _write(output, saved, "stale", "SOURCE_OR_DISCOVERY_CHANGED")
        if args.plan_only or plan["status"] != "plan-ready":
            return _write(output, plan, plan["status"], plan["reason"])
        return _write(output, plan, "completed", "LOCAL_PLAN_EXECUTED", discovered=discovered)
    except RegistryError as error:
        if (saved or active) and error.code in _STALE:
            if output.is_relative_to(args.input.absolute()):
                raise RegistryError("OUTPUT_WITHIN_SOURCE") from None
            return _write(output, saved or active, "stale", error.code)
        raise
