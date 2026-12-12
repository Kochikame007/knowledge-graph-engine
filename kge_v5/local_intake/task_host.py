"""Bounded typed one-step task sessions shared by explicit task registrations."""

from dataclasses import dataclass
import re
from secrets import token_hex

from kge_v5.graph.compiler import canonical_json
from kge_v5.local_go.bundle import _id
from kge_v5.sources.registry import RegistryError

from .advice_protocol import parse


REQUEST_SCHEMA = "kge-agent-task-request/1"
STEP_SCHEMA = "kge-agent-task-step/1"
RESULT_SCHEMA = "kge-agent-task-result/1"
MAX_TURNS = 5
MAX_READS = 4
MAX_REPLY_BYTES = 2048
MAX_RESULT_BYTES = 1600
MAX_REQUEST_BYTES = 7600
_SESSION = re.compile(r"session:[0-9a-f]{32}")


@dataclass(frozen=True)
class Action:
    description: str
    required: dict
    optional: dict | None = None

    def describe(self):
        return {"description": self.description, "required": self.required, "optional": self.optional or {}}

    def check(self, arguments):
        optional = self.optional or {}
        if type(arguments) is not dict or not self.required.keys() <= arguments.keys() <= (
                self.required.keys() | optional.keys()):
            raise RegistryError("TASK_ARGUMENT_INVALID")
        for name, value in arguments.items():
            kind = self.required.get(name, optional.get(name))
            if isinstance(kind, tuple):
                valid = type(value) is str and value in kind
            elif kind == "handles":
                valid = (type(value) is list and 1 <= len(value) <= 8
                         and all(self._text(item, 32) for item in value) and len(set(value)) == len(value))
            else:
                valid = self._text(value, 32 if kind == "handle" else 96)
            if not valid:
                raise RegistryError("TASK_ARGUMENT_INVALID")

    @staticmethod
    def _text(value, width):
        return (type(value) is str and 0 < len(value) <= width and value == value.strip()
                and not any(ord(char) < 32 or ord(char) == 127 or 0xd800 <= ord(char) <= 0xdfff
                            for char in value))


class Session:
    """The peer handles one request at a time. Only the registered task can perform a read."""

    def __init__(self, task, objective=None, *, session_id=None):
        self.task = task
        self.session_id = session_id if session_id is not None else "session:" + token_hex(16)
        if not isinstance(self.session_id, str) or not _SESSION.fullmatch(self.session_id):
            raise RegistryError("INVALID_TASK_SESSION")
        if objective is not None and not Action._text(objective, 200):
            raise RegistryError("INVALID_TASK_OBJECTIVE")
        self.objective = objective
        self.history = []
        self.reads = 0
        self.turn = 0
        self.pending = None
        self.result = None

    def request(self):
        if self.result is not None or self.pending is not None or self.turn >= MAX_TURNS:
            raise RegistryError("TASK_SESSION_STOPPED")
        self.turn += 1
        tools = self.task.tools if self.turn < MAX_TURNS and self.reads < MAX_READS else {}
        packet = {"schemaVersion": REQUEST_SCHEMA, "task": self.task.name, "sessionId": self.session_id,
                  "turn": self.turn, "binding": self.task.binding, "objective": self.objective,
                  "open": self.task.instruction, "remainingReads": min(MAX_READS - self.reads, MAX_TURNS - self.turn),
                  "tools": {name: action.describe() for name, action in tools.items()},
                  "terminal": {name: action.describe() for name, action in self.task.terminal.items()},
                  "history": list(self.history)}
        packet["requestId"] = _id("task-request", packet)
        if len(canonical_json(packet).encode()) > MAX_REQUEST_BYTES:
            self.stop("TASK_REQUEST_BUDGET_EXCEEDED")
            return None
        self.pending = packet
        return packet

    def stop(self, reason, *, status="withheld"):
        self.result = {"schemaVersion": RESULT_SCHEMA, "task": self.task.name, "sessionId": self.session_id,
                       "binding": self.task.binding, "status": status, "reason": reason,
                       "turns": self.turn, "reads": self.reads, "applied": False}
        self.pending = None
        return self.result

    def receive(self, raw):
        if self.pending is None or self.result is not None:
            raise RegistryError("TASK_SESSION_STOPPED")
        if not raw:
            return self.stop("TASK_PEER_EOF", status="unavailable")
        if len(raw) > MAX_REPLY_BYTES:
            return self.stop("TASK_REPLY_BUDGET_EXCEEDED")
        try:
            reply = parse(raw, error="INVALID_TASK_STEP")
            packet = self.pending
            common = {"schemaVersion", "task", "sessionId", "requestId", "binding", "action", "arguments"}
            if (reply.keys() != common or reply["schemaVersion"] != STEP_SCHEMA
                    or type(reply["action"]) is not str):
                raise RegistryError("INVALID_TASK_STEP")
            if any(reply[key] != packet[key] for key in ("task", "sessionId", "requestId", "binding")):
                raise RegistryError("TASK_STEP_BINDING_MISMATCH")
            name, args = reply["action"], reply["arguments"]
            if name in self.task.tools:
                if name not in packet["tools"]:
                    raise RegistryError("TASK_READ_BUDGET_EXCEEDED")
                self.task.tools[name].check(args)
                self.reads += 1
                evidence = self.task.read(name, args, self.session_id)
                result = {"turn": self.turn, "action": name, "arguments": args, "result": evidence}
                if len(canonical_json(result).encode()) > MAX_RESULT_BYTES:
                    raise RegistryError("TASK_TOOL_RESULT_BUDGET_EXCEEDED")
                self.history.append(result)
                self.pending = None
                return result
            if name not in self.task.terminal:
                raise RegistryError("TASK_ACTION_NOT_OFFERED")
            self.task.terminal[name].check(args)
            outcome = self.task.finish(name, args, self.session_id)
            self.stop("TASK_TERMINAL_VALIDATED", status=name)
            self.result.update(outcome)
            return self.result
        except UnicodeError:
            return self.stop("INVALID_TASK_STEP")
        except RegistryError as error:
            return self.stop(error.code)
