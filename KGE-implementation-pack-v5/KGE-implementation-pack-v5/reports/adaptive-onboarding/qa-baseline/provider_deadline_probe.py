"""Observe whether an expired caller can still reach the mocked chat boundary."""

import json
from threading import Event
from unittest.mock import patch

from kge_v5.execution import AdapterFactory
from kge_v5.model_ollama import OllamaProvider
from kge_v5.registry import RegistryError


def run():
    tag = "diagnostic:local"
    digest = "a" * 64
    provider = OllamaProvider({"url": "http://127.0.0.1:11434", "allowLoopbackHttp": True,
                              "localOnly": True, "model": tag, "modelDigest": digest,
                              "identity": "diagnostic", "version": "1", "destination": "local:diagnostic",
                              "timeoutSeconds": 5})
    admission_started, release_admission, chat_called = Event(), Event(), Event()
    plan = {"requirementId": "diagnostic:no-source", "status": "DEFER", "actions": [], "candidates": []}

    def request(path, _deadline, _payload=None):
        if path == "/api/tags":
            admission_started.set()
            if not release_admission.wait(3):
                raise AssertionError("QA synchronization timed out")
            return {"models": [{"model": tag, "digest": digest}]}
        if path != "/api/chat":
            raise AssertionError(f"Unexpected mocked endpoint {path}")
        chat_called.set()
        return {"done": True, "model": tag, "message": {"role": "assistant", "content": json.dumps(plan)}}

    with patch.object(provider, "_request", side_effect=request):
        invoke = AdapterFactory({}).invocation(1, 1)
        try:
            invoke(provider.adapter(), {"role": "adaptive-planner", "requirement": plan,
                                        "tools": [], "semanticKinds": []})
        except RegistryError as error:
            disposition = str(error)
        else:
            raise AssertionError("The caller should have expired while admission was blocked")
        finally:
            release_admission.set()
        if disposition != "MODEL_TIMEOUT" or not admission_started.is_set():
            raise AssertionError(f"Probe did not exercise the intended deadline, got {disposition}")
        return {"callerDisposition": disposition, "mockChatReachedAfterTimeout": chat_called.wait(1),
                "realNetworkRequests": 0, "sourceBytes": 0}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
