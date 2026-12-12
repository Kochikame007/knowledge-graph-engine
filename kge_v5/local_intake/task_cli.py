"""Ordinary scripted JSONL and exact offline replay for registered local tasks."""

from hashlib import sha256
import sys

from kge_v5.local_go.bundle import _id
from kge_v5.sources.registry import RegistryError

from . import attachment, planning
from .attachment_task import AttachmentTask
from .task_host import MAX_REPLY_BYTES, MAX_REQUEST_BYTES, MAX_RESULT_BYTES, MAX_TURNS, Session


_CAPTURE_SCHEMA = "kge-agent-task-capture/1"
_CAPTURE_LIMIT = 16 * 1024
_CAPTURE_FIELDS = {"schemaVersion", "task", "sessionId", "binding", "objective", "turns", "resultSha256",
                   "inspectionPlanId", "captureId"}
_TASKS = {AttachmentTask.name: AttachmentTask}


def _read(directory, name, maximum):
    path = planning.local_path(directory / name)
    return planning._read_file(path, maximum, "TASK_CAPTURE_BUDGET_EXCEEDED")


def _digest(data):
    return sha256(data).hexdigest()


def _metadata(session, turns, result):
    payload = {"schemaVersion": _CAPTURE_SCHEMA, "task": session.task.name, "sessionId": session.session_id,
               "binding": session.task.binding, "objective": session.objective, "turns": turns,
               "resultSha256": _digest(attachment._encode(result)),
               "inspectionPlanId": result.get("inspectionPlanId")}
    return {**payload, "captureId": _id("task-capture", payload)}


def _capture(directory, expected, args, task):
    raw = _read(directory, "capture.json", _CAPTURE_LIMIT)
    capture = attachment._record(raw, "INVALID_TASK_CAPTURE")
    fields = {key: value for key, value in capture.items() if key != "captureId"}
    if (capture.keys() != _CAPTURE_FIELDS or capture.get("schemaVersion") != _CAPTURE_SCHEMA
            or capture.get("captureId") != expected
            or _id("task-capture", fields) != expected or capture.get("binding") != task.binding
            or capture.get("task") != task.name or capture.get("objective") != args.objective
            or type(capture.get("turns")) is not list or len(capture["turns"]) > MAX_TURNS):
        raise RegistryError("TASK_CAPTURE_MISMATCH")
    return capture


def run(args):
    if bool(args.replay) != bool(args.capture_id):
        raise RegistryError("INVALID_ARGUMENT")
    if args.task not in _TASKS:
        raise RegistryError("TASK_NOT_REGISTERED")
    live_options = (args.ollama_admission, args.ollama_case, args.ollama_launch, args.ollama_launch_sha256)
    host_run = args.treatment == "host-run"
    checkpoint = (args.host_admission, args.host_admission_sha256)
    if (args.decision_stdin and (not host_run or args.replay or any(live_options))
            or any(checkpoint) and (not host_run or not all(live_options))
            or host_run and any(live_options) and not all(checkpoint)):
        raise RegistryError("INVALID_ARGUMENT")
    live = None
    if any(value is not None for value in live_options):
        if not all(live_options):
            raise RegistryError("TASK_OLLAMA_SCOPE_DENIED")
        from .task_ollama import Admission

        live = Admission(args, host_run=host_run)
    directory = attachment._output(args.output, args.base, args.document)
    if args.replay and directory.is_relative_to(args.replay.absolute()):
        raise RegistryError("OUTPUT_WITHIN_TASK_CAPTURE")
    if host_run:
        from .host_attachment import HostAttachmentTask

        task = HostAttachmentTask(args.base, args.revision, args.document)
    else:
        task = _TASKS[args.task](args.base, args.revision, args.document)
    original = _capture(args.replay, args.capture_id, args, task) if args.replay else None
    session = Session(task, live.objective if live is not None else args.objective,
                      session_id=original["sessionId"] if original is not None else None)
    peer = live.peer(task, session.session_id) if live is not None else None
    turns, files, provider_audit = [], {}, []
    while session.result is None:
        request = session.request()
        if request is None:
            break
        prefix = f"turn-{session.turn:02}"
        request_name, reply_name, decision_name = (prefix + suffix for suffix in
                                                  (".request.json", ".reply.bin", ".decision.json"))
        request_bytes = attachment._encode(request)
        captured = None
        if original is not None:
            if len(turns) >= len(original["turns"]) or request_bytes != _read(args.replay, request_name,
                                                                            MAX_REQUEST_BYTES + 1):
                raise RegistryError("TASK_CAPTURE_MISMATCH")
            captured = _read(args.replay, reply_name, MAX_REPLY_BYTES + 1)
        actor = None
        if host_run:
            row = original["turns"][len(turns)] if original is not None else None
            raw, decision, actor, phase = _host_exchange(args, session, request, files, peer, row,
                                                          captured, provider_audit)
            if captured is not None and raw != captured:
                raise RegistryError("TASK_CAPTURE_MISMATCH")
        elif peer is not None:
            raw, audit = peer.receive(request)
            decision = session.receive(raw)
            provider_audit.append(peer.record(audit, decision))
        elif original is None:
            sys.stdout.write(request_bytes.decode("ascii"))
            sys.stdout.flush()
            raw = sys.stdin.buffer.readline(MAX_REPLY_BYTES + 1)
            decision = session.receive(raw)
        else:
            raw = captured
            decision = session.receive(raw)
        decision_bytes = attachment._encode(decision)
        if original is not None and decision_bytes != _read(args.replay, decision_name, MAX_RESULT_BYTES + 2048):
            raise RegistryError("TASK_CAPTURE_MISMATCH")
        files.update({request_name: request_bytes, reply_name: raw, decision_name: decision_bytes})
        turns.append({"turn": session.turn, "requestSha256": _digest(request_bytes), "replySha256": _digest(raw),
                      "decisionSha256": _digest(decision_bytes), "replyComplete": len(raw) <= MAX_REPLY_BYTES})
        if host_run:
            turns[-1].update(actor=actor, phase=phase)
            if phase == "scripted":
                turns[-1]["rawDecisionSha256"] = _digest(files["decision-reply.bin"])
    result = session.result
    capture = _metadata(session, turns, result)
    if original is not None and original != capture:
        raise RegistryError("TASK_CAPTURE_MISMATCH")
    result = {**result, "captureId": capture["captureId"]}
    if original is not None and attachment._encode(result) != _read(args.replay, "result.json", 8192):
        raise RegistryError("TASK_CAPTURE_MISMATCH")
    files.update({"capture.json": attachment._encode(capture), "result.json": attachment._encode(result)})
    if host_run:
        trace = {"schemaVersion": "kge-host-run-attachment-trace/1", "captureId": capture["captureId"],
                 "binding": task.binding, "objective": session.objective, "selection": task.scope,
                 "turns": turns, "decisionActor": turns[-1]["actor"] if turns else "host", "status": result["status"],
                 "reads": session.reads, "confirmation": "pending" if task.inspection_plan is not None else "unapplied"}
        files["host-trace.json"] = attachment._encode(trace)
        if original is not None and files["host-trace.json"] != _read(args.replay, "host-trace.json", 16 * 1024):
            raise RegistryError("TASK_CAPTURE_MISMATCH")
    if peer is not None:
        files["provider-audit.json"] = attachment._encode({"admissionSha256": peer.admission_digest,
                                                          "launchSha256": live.launch_sha,
                                                          "case": live.case, "sessionId": session.session_id,
                                                          "turns": provider_audit})
    if task.inspection_plan is not None:
        plan_bytes = attachment._encode(task.inspection_plan)
        if original is not None and plan_bytes != _read(args.replay, "inspection-plan.json",
                                                         planning.MAX_DOCUMENT_GRAPH_BYTES):
            raise RegistryError("TASK_CAPTURE_MISMATCH")
        files["inspection-plan.json"] = plan_bytes
    attachment._publish(directory, files)
    return result


def _host_exchange(args, session, request, files, peer, replay, captured, provider_audit):
    from . import host_attachment_decision as terminal
    from .host_attachment import host_step

    action = session.task.action(request)
    if action is not None:
        raw = host_step(request, *action)
        return raw, session.receive(raw), "host", "retrieval"

    try:
        _, wire, _, token = terminal.envelope(request)
    except RegistryError as error:
        return b"", session.stop(error.code), "host", "prepared"
    files["decision-wire.json"] = wire
    if replay is not None and wire != _read(args.replay, "decision-wire.json", 10_000):
        raise RegistryError("TASK_CAPTURE_MISMATCH")
    if peer is not None:
        raw, audit = peer.receive(request)
        decision = session.receive(raw)
        provider_audit.append(peer.record(audit, decision))
        actor = "model" if "usage" in audit and audit["usage"]["outputTokens"] > 0 else "host"
        return raw, decision, actor, "provider"
    phase = replay.get("phase") if type(replay) is dict else None
    if phase == "provider":
        actor = replay.get("actor")
        if actor not in {"model", "host"}:
            raise RegistryError("TASK_CAPTURE_MISMATCH")
        return captured, session.receive(captured), actor, phase
    if args.decision_stdin or phase == "scripted":
        if args.decision_stdin:
            sys.stdout.write(wire.decode("ascii") + "\n")
            sys.stdout.flush()
            received = sys.stdin.buffer.readline(MAX_REPLY_BYTES + 1)
        else:
            received = _read(args.replay, "decision-reply.bin", MAX_REPLY_BYTES + 1)
        files["decision-reply.bin"] = received
        try:
            raw = terminal.step(received, request, token) if received else b""
        except RegistryError as error:
            return b"", session.stop(error.code), "scripted-peer", "scripted"
        return raw, session.receive(raw), "scripted-peer", "scripted"
    return b"", session.stop("TASK_HOST_DECISION_PENDING", status="prepared"), "host", "prepared"
