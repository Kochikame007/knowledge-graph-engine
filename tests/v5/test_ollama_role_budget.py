"""Two-call Ollama packet and checkpoint regression with a local HTTP double."""

from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from kge_v5.execution import AdapterFactory
from kge_v5.orchestration.lifecycle import GuidedSessions
from kge_v5.providers.model_ollama import OllamaProvider
from kge_v5.sources.registry import RegistryError
from kge_v5.orchestration.runtime import IngestionRuntime
from kge_v5.semantic import _attributes
from kge_v5.sources.evidence import SnapshotReader
import test_adaptive_v1r as native
from test_adaptive_planning import action
from test_model_provider import DIGEST, MODEL, SETTINGS, response


class Interrupted(RuntimeError):
    pass


class OllamaRoleBudgetTests(unittest.TestCase):
    prepare = native.NativeGuidedTests.prepare
    pin = native.NativeGuidedTests.pin
    preflight = native.NativeGuidedTests.preflight
    run_step = native.NativeGuidedTests.run_step
    policy = native.NativeGuidedTests.policy
    protobuf = staticmethod(native.NativeGuidedTests.protobuf)

    def reopen(self):
        native.NativeGuidedTests.reopen(self, model=False)
        def adapter(role):
            config = {**SETTINGS, "identity": "ollama-" + role, "destination": role,
                      "adaptiveRoleCalls": 2, "timeoutSeconds": 120}
            return OllamaProvider({**config, **getattr(self, "thinking", {}).get(role, {})}).adapter()

        roles = {role: (lambda role=role: adapter(role)) for role in ("generation", "verification")}
        self.runtime = IngestionRuntime(self.onboarding, self.queue, self.store,
                                        adapter_factory=AdapterFactory({"fixture": roles}))

    def test_opt_in_is_bounded_and_changes_adapter_identity(self):
        ordinary = OllamaProvider(SETTINGS).adapter()
        bounded = OllamaProvider({**SETTINGS, "adaptiveRoleCalls": 2}).adapter()
        self.assertIsNone(ordinary.adaptive_model_calls)
        self.assertEqual(bounded.adaptive_model_calls, 2)
        self.assertNotEqual(ordinary.version, bounded.version)
        for value in (None, True, 1, 3, "2"):
            with self.subTest(value=value), self.assertRaisesRegex(RegistryError, "INVALID_HOST_CONFIG"):
                OllamaProvider({**SETTINGS, "adaptiveRoleCalls": value})

    def reply(self, provider, path, deadline, payload=None):
        self.assertEqual(provider.adaptive_calls, 2)
        if path == "/api/tags":
            return {"models": [{"model": MODEL, "digest": DIGEST}]}
        self.assertEqual(path, "/api/chat")
        packet = json.loads(payload["messages"][1]["content"])
        role = provider.destination
        field = "candidates" if role == "generation" else "witnesses"
        self.assertEqual(packet["role"], "adaptive-planner" if role == "generation" else "adaptive-verifier")
        self.assertIn(field, packet["planFields"])
        self.assertNotIn("witnesses" if field == "candidates" else "candidates", packet["planFields"])
        if role == "verification":
            self.assertNotIn("objective", packet["requirement"])
            self.assertTrue({"observation", "verified"}.isdisjoint(item["id"] for item in packet["tools"]))
        self.calls.append(deepcopy(packet))
        self.assertEqual(packet["requirement"]["samplePaths"], ["catalog.proto", "types.proto"])
        self.assertEqual(packet["remaining"]["modelCalls"], 1 if packet["feedback"] else 2)
        if not packet["feedback"]:
            self.assertNotIn("enclosing interface name", packet["instructions"])
            self.assertIn("already offered paths in requirement.samplePaths", packet["instructions"])
            self.assertIn("Skip inventory and search", packet["instructions"])
            plan = {"status": "CONTINUE", "actions": [action("read", path=file)
                    for file in packet["requirement"]["samplePaths"]], field: []}
            if getattr(self, "outside_read", False):
                plan["actions"] = [action("read", path="../outside.proto")]
        else:
            self.assertIn("This is the final model call", packet["instructions"])
            self.assertIn("name is the enclosing interface name and operation is the method name",
                          packet["instructions"])
            example = packet["instructions"].split("interface: ", 1)[1]
            attributes, _ = json.JSONDecoder().raw_decode(example)
            self.assertEqual(_attributes("operation", attributes), attributes)
            self.assertEqual((attributes["name"], attributes["operation"]), ("Control", "Inspect"))
            self.assertEqual(set(attributes["request"]), {"name", "version"})
            self.assertEqual(set(attributes["response"]), {"name", "version"})
            self.assertEqual("Independently enumerate operations" in packet["instructions"], role == "verification")
            results = {item["action"]["args"]["path"]: item["result"] for item in packet["feedback"]}
            self.assertEqual(set(results), {"catalog.proto", "types.proto"})
            plan = {"status": "SUBMIT", "actions": [], field: self.protobuf(results)}
            if role == getattr(self, "skip_submit", None):
                plan = {"status": "CONTINUE", "actions": [action("list")], field: []}
        plan["requirementId"] = packet["requirement"]["requirementId"]
        return response(plan)

    def test_both_roles_resume_with_one_call_left_and_publish_independent_proof(self):
        self.prepare("protobuf")
        session, ready = self.preflight()
        self.assertTrue(ready["readyForGeneration"])
        original_update = GuidedSessions.update
        pauses = []

        def update(guided, current, **kwargs):
            saved = original_update(guided, current, **kwargs)
            checkpoint = saved.get("adaptiveCheckpoints", {}).get(native.REPO, {})
            for key in ("scopes", "verificationScopes"):
                if key not in pauses and any(row.get("pending") for row in checkpoint.get(key, {}).values()):
                    pauses.append(key)
                    raise Interrupted(key)
            return saved

        with (patch.object(GuidedSessions, "update", new=update),
              patch.object(OllamaProvider, "_request", autospec=True, side_effect=self.reply),
              patch("http.client.HTTPConnection", side_effect=AssertionError("unexpected network"))):
            for key in ("scopes", "verificationScopes"):
                with self.assertRaisesRegex(Interrupted, key):
                    self.run_step(session, ready)
                self.reopen()
                session = self.guided.read(session["id"], **self.auth)
            staged = self.run_step(session, ready)
        self.assertEqual(pauses, ["scopes", "verificationScopes"])
        self.assertEqual([(item["role"], item["remaining"]["modelCalls"]) for item in self.calls],
                         [("adaptive-planner", 2), ("adaptive-planner", 1),
                          ("adaptive-verifier", 2), ("adaptive-verifier", 1)])
        self.assertEqual(staged["state"], "AWAITING_APPROVAL")
        proposal = self.store.review(staged["proposalId"], **self.auth)
        with self.assertRaisesRegex(RegistryError, "APPROVAL_REQUIRED"):
            self.store.publish(proposal["id"], actor="publisher", policy=self.policy)
        self.store.approve(proposal["id"], proposal["digest"], actor="reviewer", policy=self.policy)
        self.store.publish(proposal["id"], actor="publisher", policy=self.policy)
        with (patch.object(SnapshotReader, "read", side_effect=AssertionError("unexpected source read")),
              patch.object(SnapshotReader, "_read", side_effect=AssertionError("unexpected blob read"))):
            graph = self.store.published(actor="reader", policy=self.policy)
            self.assertEqual(native.observed_knowledge(graph), native.EXPECTED["protobuf"])

    def test_non_submission_has_no_third_dispatch_or_verification(self):
        self.prepare("protobuf")
        self.skip_submit = "generation"
        session, ready = self.preflight()
        with (patch.object(OllamaProvider, "_request", autospec=True, side_effect=self.reply),
              patch("http.client.HTTPConnection", side_effect=AssertionError("unexpected network"))):
            staged = self.run_step(session, ready)
        self.assertEqual([(p["role"], p["remaining"]["modelCalls"]) for p in self.calls],
                         [("adaptive-planner", 2), ("adaptive-planner", 1)])
        contribution = self.store.review(staged["proposalId"], **self.auth)["contributions"][native.REPO]
        requirement, = contribution["adaptiveAssessment"]["requirements"]
        self.assertEqual((requirement["reason"], requirement["metrics"]["modelCalls"]), ("MODEL_LIMIT", 2))
        self.assertFalse(contribution.get("semanticReview"))

    def test_saved_checkpoint_rejects_a_changed_thinking_profile_before_dispatch(self):
        for role, changed in (("generation", {"think": True}), ("verification", {})):
            with self.subTest(role=role, changed=changed):
                self.thinking = {name: {"think": False} for name in ("generation", "verification")}
                self.prepare("protobuf")
                session, ready = self.preflight()
                self.assertTrue(ready["readyForGeneration"])
                original_update = GuidedSessions.update

                def interrupt(guided, current, **kwargs):
                    saved = original_update(guided, current, **kwargs)
                    checkpoint = saved.get("adaptiveCheckpoints", {}).get(native.REPO, {})
                    if any(scope.get("pending") for scope in checkpoint.get("scopes", {}).values()):
                        raise Interrupted("saved")
                    return saved

                with (patch.object(GuidedSessions, "update", new=interrupt),
                      patch.object(OllamaProvider, "_request", autospec=True, side_effect=self.reply),
                      patch("http.client.HTTPConnection", side_effect=AssertionError("unexpected network")),
                      self.assertRaisesRegex(Interrupted, "saved")):
                    self.run_step(session, ready)
                self.assertEqual(len(self.calls), 1)
                self.thinking[role] = changed
                self.reopen()
                saved = self.guided.read(session["id"], **self.auth)
                with (patch.object(OllamaProvider, "_request") as transport,
                      self.assertRaisesRegex(RegistryError, "PLAN_STALE")):
                    self.run_step(saved, ready)
                transport.assert_not_called()

    def test_opt_in_rejects_outside_read_before_tool_access(self):
        self.prepare("protobuf")
        self.outside_read = True
        session, ready = self.preflight()
        with (patch.object(OllamaProvider, "_request", autospec=True, side_effect=self.reply),
              patch("http.client.HTTPConnection", side_effect=AssertionError("unexpected network"))):
            staged = self.run_step(session, ready)
        self.assertEqual(len(self.calls), 1)
        contribution = self.store.review(staged["proposalId"], **self.auth)["contributions"][native.REPO]
        requirement, = contribution["adaptiveAssessment"]["requirements"]
        self.assertEqual(requirement["reason"], "UNSAFE_PATH")
        self.assertEqual(requirement["metrics"]["sourceReads"], 0)
