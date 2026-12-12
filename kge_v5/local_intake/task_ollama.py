"""Explicit live step adapter for the exact approved standalone synthetic enrollment."""

from hashlib import sha256
import os
from time import monotonic

from kge_v5.execution import ModelProviderError
from kge_v5.local_go import reader_explanation as reader
from kge_v5.providers.model_ollama import OllamaProvider, _remaining
from kge_v5.sources.registry import RegistryError

from . import attachment, planning, task_ollama_wire
from .advice_protocol import parse
from .task_ollama_launch import Launch


ADMISSION_SHA = "53542499b3b981547f0c73817dc0b85efef25e2f30f7af6f0fceee9d8763bc74"
CASES = ("clear", "ambiguous", "absent")


def _record(path, digest, size):
    path = planning.local_path(path)
    raw = planning._read_file(path, size, "TASK_OLLAMA_RECORD_LIMIT")
    if sha256(raw).hexdigest() != digest:
        raise RegistryError("TASK_OLLAMA_RECORD_MISMATCH")
    return path, parse(raw, error="TASK_OLLAMA_RECORD_INVALID")


class Admission:
    def __init__(self, args):
        if args.objective is not None or args.replay is not None or args.ollama_case not in CASES:
            raise RegistryError("TASK_OLLAMA_SCOPE_DENIED")
        path, admission = _record(args.ollama_admission, ADMISSION_SHA, 4_835)
        self.objective = next(row["utf8Text"] for row in admission["objectives"] if row["id"] == args.ollama_case)
        self.case = args.ollama_case
        self.admission = admission
        graph, doc = admission["graph"], admission["document"]
        if args.revision != graph["revision"] or args.document.name != doc["fileName"]:
            raise RegistryError("TASK_OLLAMA_SCOPE_DENIED")
        self.path = path
        self.launch_path, launch = _record(args.ollama_launch, args.ollama_launch_sha256, 4096)
        self.launch = Launch(launch, admission["provider"], ADMISSION_SHA)
        self.launch_sha = args.ollama_launch_sha256
        self.claims = path.parent / "agent-task-live-claims"

    def recheck(self):
        _record(self.path, ADMISSION_SHA, 4_835)
        _record(self.launch_path, self.launch_sha, 4096)

    def peer(self, task, session_id):
        graph, doc = self.admission["graph"], self.admission["document"]
        snapshot = task.markdown["snapshot"]
        if (task.name != "markdown-attachment/1" or task.binding["graphRevision"] != graph["revision"]
                or task.binding["graphSha256"] != graph["sha256"] or task.binding["sourceSha256"] != doc["sha256"]
                or snapshot["bytes"] != doc["bytes"]):
            raise RegistryError("TASK_OLLAMA_SCOPE_DENIED")
        return LivePeer(self, session_id)


def _write(directory, name, raw):
    with (directory / name).open("xb") as file:
        file.write(raw)
        file.flush()
        os.fsync(file.fileno())


class LivePeer:
    admission_digest = ADMISSION_SHA

    def __init__(self, admission, session_id):
        self.admission = admission
        self.session_id = session_id
        self.provider = OllamaProvider({"url": admission.launch.address, "allowLoopbackHttp": True, "localOnly": True,
                                        "model": reader.MODEL, "modelDigest": reader.MODEL_DIGEST, "contextTokens": 8192,
                                        "timeoutSeconds": 120, "identity": "kge-agent-task", "version": "1.0",
                                        "destination": "ollama-local:agent-task"})
        if self.provider.host != "127.0.0.1":
            raise RegistryError("TASK_OLLAMA_SCOPE_DENIED")
        self.directory = None
        self.deadline = monotonic() + 120
        self.attempt = 0
        self.stopped = False

    def _reserve(self):
        root = planning.local_path(self.admission.claims, fresh=True)
        root.mkdir(exist_ok=True)
        claim = planning.local_path(root / self.admission.case, fresh=True)
        try:
            claim.mkdir()
        except FileExistsError:
            raise RegistryError("TASK_OLLAMA_CASE_ALREADY_CLAIMED") from None
        self.directory = claim
        _write(claim, "reservation.json", attachment._encode({"schemaVersion": "kge-agent-task-ollama-run/1",
               "admissionSha256": ADMISSION_SHA, "launchSha256": self.admission.launch_sha,
               "sessionId": self.session_id, "case": self.admission.case}))

    def _runtime(self, audit):
        launch, deadline = self.admission.launch, self.deadline
        launch.verify(deadline)
        reader._authorize_write()
        version = self.provider._request("/api/version", deadline)
        status = self.provider._request("/api/status", deadline)
        cloud = status.get("cloud")
        if version.get("version") != reader.DAEMON or type(cloud) is not dict or cloud.get("disabled") is not True:
            raise ModelProviderError("TASK_OLLAMA_RUNTIME_MISMATCH")
        self.provider._admit_model(deadline)
        reader._check_loaded(self.provider, deadline, audit)
        audit["runtime"] = {"version": reader.DAEMON, "cloudDisabled": True,
                            "model": reader.MODEL, "digest": reader.MODEL_DIGEST}

    def receive(self, request):
        if (self.stopped or request["sessionId"] != self.session_id or request["objective"] != self.admission.objective
                or request["turn"] != self.attempt + 1 or request["turn"] > 5):
            raise RegistryError("TASK_OLLAMA_SCOPE_DENIED")
        self.attempt += 1
        prefix = f"turn-{self.attempt:02}"
        audit = {"turn": self.attempt, "requestId": request["requestId"], "writeAuthorized": False}
        try:
            payload, wire, bound, token = task_ollama_wire.envelope(request)
            audit.update(wireSha256=sha256(wire).hexdigest(), wireBytes=len(wire), promptTokenUpperBound=bound)
            self._runtime(audit)
            if self.directory is None:
                self._reserve()
            _write(self.directory, prefix + ".wire.json", wire)

            def authorize():
                self.admission.recheck()
                self.admission.launch.verify(self.deadline)
                reader._authorize_write()
                _remaining(self.deadline)
                audit["writeAuthorized"] = True

            def capture(direction, raw, status):
                if direction == "request" and raw != wire:
                    raise ModelProviderError("TASK_OLLAMA_WIRE_MISMATCH")
                if direction == "response":
                    audit["httpStatus"] = status
                    audit["responseBytes"] = len(raw)
                    audit["responseSha256"] = sha256(raw).hexdigest()
                    audit["responseComplete"] = len(raw) <= reader.MAX_RESPONSE_BYTES
                    _write(self.directory, prefix + ".provider.bin", raw)

            response = self.provider._request("/api/generate", self.deadline, payload,
                                               live_response_limit=reader.MAX_RESPONSE_BYTES,
                                               authorize=authorize, capture=capture)
            usage = self.provider._live_usage(response)
            if usage is not None:
                audit["usage"] = {"inputTokens": usage.input_tokens, "outputTokens": usage.output_tokens}
            raw = response.get("response")
            if (response.get("done") is not True or response.get("done_reason") != "stop" or type(raw) is not str
                    or response.get("thinking") or response.get("tool_calls") or usage is None
                    or not 1 <= usage.input_tokens <= bound or not 1 <= usage.output_tokens <= reader.OPTIONS["num_predict"]):
                raise ModelProviderError("TASK_OLLAMA_REPLY_INVALID")
            self.admission.launch.verify(self.deadline)
            reader._check_loaded(self.provider, self.deadline, audit)
            translated = task_ollama_wire.step(raw.encode("utf-8"), request, token)
            audit["stepSha256"] = sha256(translated).hexdigest()
            audit["status"] = "STEP_BOUND"
        except (RegistryError, OSError, UnicodeError) as error:
            if isinstance(error, ModelProviderError) and error.usage is not None:
                audit["usage"] = {"inputTokens": error.usage.input_tokens, "outputTokens": error.usage.output_tokens}
            audit["status"] = error.code if isinstance(error, RegistryError) else "TASK_OLLAMA_EVIDENCE_UNAVAILABLE"
            translated = b""
            self.stopped = True
        return translated, audit

    def record(self, audit, decision):
        entry = {**audit, "hostDecisionSha256": sha256(attachment._encode(decision)).hexdigest()}
        if self.directory is not None:
            _write(self.directory, f'turn-{audit["turn"]:02}.audit.json', attachment._encode(entry))
        return entry
