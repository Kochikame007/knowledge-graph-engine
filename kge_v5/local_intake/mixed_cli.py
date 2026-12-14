"""Prepare, validate and execute the exact selected mixed-repository plan."""

from collections import Counter
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path, PurePosixPath
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from kge_v5.graph.explorer import render_data
from kge_v5.local_go.build_service import build as build_go
from kge_v5.local_java.build_service import build as build_java
from kge_v5.sources.registry import RegistryError

from . import attachment, mixed_inventory, planning
from .mixed_admission import Admission, enrollment
from .mixed_task import DecisionWire, MixedTask, OBJECTIVE
from .task_host import MAX_REPLY_BYTES, Session


def _hash(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def _decode(path):
    return json.loads(path.read_bytes())


def _counts(ledger):
    return {"tracked": len(ledger), **{key: sum(row[key] for row in ledger.values())
            for key in ("detected", "adapterAdmitted", "represented")},
            "dispositions": dict(Counter(row["state"] for row in ledger.values()))}


def _account(intake, ledger, scopes):
    for name, row in ledger.items():
        if row["state"] != "detected":
            continue
        scope = scopes.get(name)
        if scope is None:
            parent = PurePosixPath(name)
            reason = next((intake.diagnostics[key] for part in parent.parents
                           for key in ((part / "go.mod").as_posix(), (part / "pom.xml").as_posix())
                           if key in intake.diagnostics), None)
            reason = reason or intake.diagnostics.get("inventory") or "OUTSIDE_QUALIFIED_SCOPE"
            row.update(state="incomplete" if "BUDGET" in reason else "unresolved", reason=reason)
            continue
        status, admitted, represented, reason = scope
        row.update(state=status, adapterAdmitted=admitted, represented=represented, reason=reason)


def _child(ready, intake, scope, index):
    directory = ready / f"scope-{index:02}"
    lane = scope["lane"]
    pinned = intake.scoped_pin(scope)
    args = SimpleNamespace(output=directory, commit=intake.binding["commit"], checkout=intake.pinned[0],
                           target=None, go_release=None, tag=[], include_tests=False, include_examples=False)
    if lane == "go":
        result = build_go(args, pinned=pinned, repository_name=intake.repository[1], module_hint=scope["label"])
        graph_name = "bundle.json"
    else:
        result = build_java(args, pinned=pinned, repository=intake.repository, reactor_root=PurePosixPath(scope["root"]))
        graph_name = "graph.json"
    summary = _decode(directory / "summary.json")
    document = _decode(directory / graph_name)
    coverage = summary["coverage"]["pathCoverage"]
    declarations = summary.get("declarations", {}).get("paths", {})
    accounted = {}
    for name, entry in coverage.items():
        manifest = declarations.get(name, {})
        admitted = entry.get("admitted", entry.get("attempted", False)) or manifest.get("parsed", False)
        represented = entry["represented"] or manifest.get("represented", False)
        reason = manifest.get("outcome", entry["outcome"])
        if represented:
            state = "represented"
        elif reason == "blob_budget" or reason in {"incomplete_module_inventory", "route_inventory_budget"}:
            state = "incomplete"
        elif reason in {"excluded_path", "nonregular_git_entry", "build_conditional", "build_context_excluded"}:
            state = "excluded"
        else:
            state = "unresolved"
        accounted[name] = state, admitted, represented, reason
    if lane == "go":
        relationship_counts = summary["coverage"]["edgeCounts"]
        gaps = summary["coverage"]["callOutcomes"]
        modules = []
    else:
        relationship_counts = summary["proof"]["edges"]
        gaps = {"ambiguousEndpoints": summary["proof"]["ambiguousEndpoints"],
                "unprovedModulePaths": len(summary["proof"]["unprovedModulePaths"])}
        modules = [{"id": item["id"], "label": item["label"], "path": item["key"][0], "citations": item["citations"]}
                   for item in document["nodes"].values() if item["kind"] == "MavenModule"]
    if not any(row[2] for name, row in accounted.items() if name.endswith(".go" if lane == "go" else ".java")):
        raise RegistryError("MIXED_SCOPE_NO_REPRESENTED_SOURCE")
    return {"scope": scope["id"], "lane": lane, "root": scope["root"], "label": scope["label"],
            "revision": result["revision"], "relationships": relationship_counts, "modules": modules, "proofOutcomes": gaps,
            "artifacts": {path.name: {"path": f"{directory.name}/{path.name}", "sha256": _hash(path)}
                          for path in sorted(directory.iterdir())}}, accounted


def _compose(ready, intake, selected, ledger):
    children, accounted = [], {}
    by_id = {scope["id"]: scope for scope in intake.scopes}
    for index, scope_id in enumerate(selected["orderedScopes"], 1):
        child, observed = _child(ready, intake, by_id[scope_id], index)
        if accounted.keys() & observed.keys():
            raise RegistryError("MIXED_SCOPE_OVERLAP")
        accounted.update(observed)
        children.append(child)
    planning.check_checkout(intake.pinned[0], intake.binding["commit"], ledger.values())
    _account(intake, ledger, accounted)
    return children


def _write(ready, files):
    for name, raw in files.items():
        (ready / name).write_bytes(raw)


def run(args):
    extra = (args.ollama_admission, args.ollama_admission_sha256, args.ollama_launch, args.ollama_launch_sha256)
    live = any(extra)
    if (live and not all(extra) or sum((live, args.decision_stdin, bool(args.replay))) > 1
            or bool(args.replay) != bool(args.capture_sha256)):
        raise RegistryError("INVALID_ARGUMENT")
    checkout = planning.local_path(args.checkout)
    output = planning.local_path(args.output, fresh=True)
    if output.is_relative_to(checkout) or live and any(path.absolute().is_relative_to(checkout) for path in
                                                      (args.ollama_admission, args.ollama_launch)):
        raise RegistryError("OUTPUT_WITHIN_SOURCE")
    if os.path.lexists(output):
        raise RegistryError("OUTPUT_NOT_EMPTY")
    if args.replay is not None and output.is_relative_to(args.replay.absolute()):
        raise RegistryError("OUTPUT_WITHIN_TASK_CAPTURE")
    intake = mixed_inventory.discover(checkout, args.commit)
    ledger = {name: dict(row) for name, row in intake.inventory.items()}
    files = {"scopes.json": attachment._encode({"binding": intake.binding, "scopes": intake.scopes,
                                               "diagnostics": intake.diagnostics})}
    decision, audit, actor = None, None, "host"
    raw = b""
    try:
        task = MixedTask(intake)
    except RegistryError as error:
        status, reason = "withheld", error.code
    else:
        status, reason, decision, actor, audit, raw = _decide(args, task, live, files)
    with TemporaryDirectory(prefix=".kge-mixed-", dir=output.parent) as temporary:
        ready = Path(temporary) / "ready"
        ready.mkdir()
        children = []
        if status == "select":
            try:
                checked = mixed_inventory.discover(checkout, args.commit)
                if checked.binding != intake.binding or checked.scopes != intake.scopes:
                    raise RegistryError("MIXED_PLAN_STALE")
                ready = ready / "execution"
                ready.mkdir()
                children = _compose(ready, checked, decision, ledger)
            except (OSError, RegistryError) as error:
                ready = Path(temporary) / "withheld"
                ready.mkdir()
                status = "withheld"
                reason = error.code if isinstance(error, RegistryError) else "MIXED_EXECUTION_UNAVAILABLE"
            else:
                status, reason = "completed", "MIXED_PLAN_EXECUTED"
        if not children:
            _account(intake, ledger, {})
        result = {"schemaVersion": "kge-mixed-repository/1", "status": status, "reason": reason,
                  "repository": intake.repository[1], "binding": intake.binding,
                  "decisionActor": f"replayed-{actor}" if args.replay else actor,
                  "decision": decision, "coverage": _counts(ledger), "children": children,
                  "executionMode": "replay" if args.replay else "live" if live else "offline",
                  "focusedScope": children[0]["scope"] if children else None, "runtime": "unknown"}
        files["inventory.json"] = attachment._encode(ledger)
        files["repository.json"] = attachment._encode(result)
        files["decision-reply.bin"] = raw
        if audit is not None:
            files["provider-audit.json"] = attachment._encode(audit)
        if children:
            overview = {**result, "categories": dict(Counter(row["category"] for row in ledger.values()
                                                            if not row["represented"])),
                        "memberships": [{"scope": scope["id"], "manifests": scope["manifests"],
                                         "defaultLayouts": scope["defaultLayouts"]} for scope in intake.scopes]}
            template = Path(__file__).with_name("mixed_view.html").read_text(encoding="utf-8")
            files["viewer.html"] = template.replace("__KGE_MIXED_VIEW__", render_data(overview), 1).encode()
        _write(ready, files)
        if os.path.lexists(output):
            raise RegistryError("OUTPUT_NOT_EMPTY")
        ready.rename(output)
    return result


def _replay(args, binding):
    directory = planning.local_path(args.replay)
    meta = planning._read_file(planning.local_path(directory / "capture.json"), 4096, "MIXED_CAPTURE_BUDGET")
    if sha256(meta).hexdigest() != args.capture_sha256:
        raise RegistryError("MIXED_CAPTURE_MISMATCH")
    capture = attachment._record(meta, "MIXED_CAPTURE_MISMATCH")
    if (capture.get("schemaVersion") != "kge-mixed-repository-capture/1" or capture.get("binding") != binding
            or capture.get("objective") != OBJECTIVE
            or capture.get("actor") not in {"scripted-peer", "model", "provider"}):
        raise RegistryError("MIXED_CAPTURE_MISMATCH")
    return directory, capture


def _decide(args, task, live, files):
    directory, original = _replay(args, task.binding) if args.replay else (None, None)
    session = Session(task, OBJECTIVE, session_id=original["sessionId"] if original else None)
    request = session.request()
    wire = DecisionWire(task)
    _, body, bound, token = wire.envelope(request)
    files.update({"offers.json": attachment._encode(task.offers), "decision-request.json": attachment._encode(request),
                  "decision-wire.json": body, "admission-template.json": attachment._encode(enrollment(task)),
                  "wire-limits.json": attachment._encode({"wireBytes": len(body), "promptTokenUpperBound": bound})})
    if not (live or original or args.decision_stdin):
        return "prepared", "MIXED_DECISION_REQUIRED", None, "host", None, b""
    audit = None
    if live:
        peer = Admission(args, task, wire, session.session_id).peer
        translated, evidence = peer.receive(request)
        actor = "model" if evidence.get("usage", {}).get("outputTokens", 0) else "provider"
        raw = translated
    elif original:
        raw = planning._read_file(planning.local_path(directory / "decision-reply.bin"), MAX_REPLY_BYTES + 1,
                                  "MIXED_CAPTURE_BUDGET")
        actor = original["actor"]
    else:
        sys.stdout.write(body.decode("ascii") + "\n")
        sys.stdout.flush()
        raw = sys.stdin.buffer.readline(MAX_REPLY_BYTES + 1)
        actor = "scripted-peer"
    try:
        translated = (raw if actor in {"model", "provider"} else wire.step(raw, request, token)) if raw else b""
        decision = session.receive(translated)
    except RegistryError as error:
        decision = session.stop(error.code)
    if live:
        audit = peer.record(evidence, decision)
    capture = {"schemaVersion": "kge-mixed-repository-capture/1", "sessionId": session.session_id,
               "binding": task.binding, "objective": OBJECTIVE, "actor": actor, "wireSha256": sha256(body).hexdigest(),
               "replySha256": sha256(raw).hexdigest(), "decisionSha256": sha256(attachment._encode(decision)).hexdigest()}
    if original is not None and capture != original:
        raise RegistryError("MIXED_CAPTURE_MISMATCH")
    files["capture.json"] = attachment._encode(capture)
    files["decision.json"] = attachment._encode(decision)
    return decision["status"], decision["reason"], decision, actor, audit, raw
