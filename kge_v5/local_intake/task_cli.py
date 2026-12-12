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
    live = None
    if any(value is not None for value in live_options):
        if not all(live_options):
            raise RegistryError("TASK_OLLAMA_SCOPE_DENIED")
        from .task_ollama import Admission

        live = Admission(args)
    directory = attachment._output(args.output, args.base, args.document)
    if args.replay and directory.is_relative_to(args.replay.absolute()):
        raise RegistryError("OUTPUT_WITHIN_TASK_CAPTURE")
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
        if peer is not None:
            raw, audit = peer.receive(request)
        elif original is None:
            sys.stdout.write(request_bytes.decode("ascii"))
            sys.stdout.flush()
            raw = sys.stdin.buffer.readline(MAX_REPLY_BYTES + 1)
        else:
            if len(turns) >= len(original["turns"]) or request_bytes != _read(args.replay, request_name,
                                                                            MAX_REQUEST_BYTES + 1):
                raise RegistryError("TASK_CAPTURE_MISMATCH")
            raw = _read(args.replay, reply_name, MAX_REPLY_BYTES + 1)
        decision = session.receive(raw)
        if peer is not None:
            provider_audit.append(peer.record(audit, decision))
        decision_bytes = attachment._encode(decision)
        if original is not None and decision_bytes != _read(args.replay, decision_name, MAX_RESULT_BYTES + 2048):
            raise RegistryError("TASK_CAPTURE_MISMATCH")
        files.update({request_name: request_bytes, reply_name: raw, decision_name: decision_bytes})
        turns.append({"turn": session.turn, "requestSha256": _digest(request_bytes), "replySha256": _digest(raw),
                      "decisionSha256": _digest(decision_bytes), "replyComplete": len(raw) <= MAX_REPLY_BYTES})
    result = session.result
    capture = _metadata(session, turns, result)
    if original is not None and original != capture:
        raise RegistryError("TASK_CAPTURE_MISMATCH")
    result = {**result, "captureId": capture["captureId"]}
    if original is not None and attachment._encode(result) != _read(args.replay, "result.json", 8192):
        raise RegistryError("TASK_CAPTURE_MISMATCH")
    files.update({"capture.json": attachment._encode(capture), "result.json": attachment._encode(result)})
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
