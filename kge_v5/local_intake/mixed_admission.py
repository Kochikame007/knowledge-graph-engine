"""Separate reviewed exact-source authority for the mixed repository decision."""

from hashlib import sha256

from kge_v5.sources.registry import RegistryError
from kge_v5.local_go.reader_explanation import DAEMON, MODEL, MODEL_DIGEST

from .mixed_task import DecisionWire, OBJECTIVE, WIRE_PROFILE
from .task_ollama import LivePeer, _record
from .task_ollama_launch import Launch


PROVIDER_PIN = {"executableSha256": "38f6f442525d79d538e2902a2c879de299ca055c7d586d59eb5f8c26473de73e",
                "installedWrapperSha256": "a52a4a87c5affc63e344f4974f75bcc5b478b40e641df57d0f40941dfc406c94"}


def enrollment(task):
    _, normalized, _, _ = DecisionWire(task).render("0" * 24)
    return {"schemaVersion": "kge-mixed-repository-admission/1", "binding": task.binding, "objective": OBJECTIVE,
            "wireProfile": WIRE_PROFILE, "wireContractSha256": sha256(normalized).hexdigest(), "maxInferenceRequests": 1,
            "provider": {**PROVIDER_PIN, "version": DAEMON, "model": MODEL, "modelDigest": MODEL_DIGEST,
                         "contextTokens": 8192, "outputTokens": 384, "deadlineSeconds": 120}}


class Admission:
    def __init__(self, args, task, wire, session):
        self.digest = args.ollama_admission_sha256
        self.path, record = _record(args.ollama_admission, self.digest, 4096)
        if record != enrollment(task) or type(record["maxInferenceRequests"]) is not int:
            raise RegistryError("MIXED_ADMISSION_SCOPE_DENIED")
        self.launch_sha = args.ollama_launch_sha256
        self.launch_path, value = _record(args.ollama_launch, self.launch_sha, 4096)
        self.launch = Launch(value, PROVIDER_PIN, self.digest)
        self.claims = self.path.parent / "mixed-repository-live-claims"
        self.case = task.binding["inventoryId"].split(":", 1)[1]
        self.wire, self.objective = wire, OBJECTIVE
        self.peer = LivePeer(self, session, terminal_turn=1)

    def recheck(self):
        _record(self.path, self.digest, 4096)
        _record(self.launch_path, self.launch_sha, 4096)
