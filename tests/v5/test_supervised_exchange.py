"""Operator-relayed adaptive exchange using only synthetic source and plans."""

from copy import deepcopy
from json import dumps
from time import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from kge_v5.__main__ import Commands, parser
from kge_v5.execution import AdapterFactory, diagnostic_request
from kge_v5.fixture_qualification import ReportedUsage
from kge_v5.investigation import InvestigationTools
from kge_v5.lifecycle import _guided_roles, preflight
from kge_v5.model_codex import CodexProvider
from kge_v5.query import GraphQuery
from kge_v5.registry import RegistryError
from kge_v5.supervised_exchange import profile_digest, read_response
import test_adaptive_v1r as v1r
from test_adaptive_planning import action


class SupervisedGuidedTests(unittest.TestCase):
    prepare = v1r.NativeGuidedTests.prepare
    pin = v1r.NativeGuidedTests.pin

    def policy(self, actor, operation, scope):
        if operation == "supervise_exchange":
            return actor == "operator" and not self.revoked and scope == (
                v1r.ENTERPRISE, v1r.REPO, self.source_pin, profile_digest(self.configuration))
        return v1r.NativeGuidedTests.policy(self, actor, operation, scope)

    def reopen(self):
        v1r.NativeGuidedTests.reopen(self)
        self.runtime.adapter_factory = None

    def test_fixture_adapter_is_never_needed(self):
        self.start()
        packet = self.run_step()
        self.assertEqual(packet["state"], "WAITING_FOR_RESPONSE")
        self.assertEqual(packet["exchange"]["destination"], "generation")
        self.assertEqual(packet["supervisedRequest"]["feedback"], [])
        self.assertNotIn("supervisedRequest", self.guided.status(self.current()))

    def test_guide_run_ingests_response_file(self):
        self.start()
        packet = self.run_step()
        path = self.root / "response.json"
        path.write_text(dumps(self.reads(packet)), encoding="ascii")
        args = parser().parse_args(["--workspace", str(self.workspace), "--host-config", "unused",
                                    "guide", "run", self.session_id, self.ready["planDigest"],
                                    "--response-file", str(path)])
        command = SimpleNamespace(guided=self.guided, runtime=self.runtime, auth=self.auth,
                                  host=SimpleNamespace(actor="operator"), _guided_policy_version=lambda _: v1r.POLICY)
        second = Commands._guide(command, args)
        self.assertEqual(second["exchange"]["attempt"], 2)

    def start(self, *, extra_path=False):
        self.revoked = False
        self.prepare("protobuf")
        if extra_path:
            (self.source / "outside.proto").write_text("// Outside the approved excerpt set\n", encoding="ascii")
            v1r.git(self.source, "add", "outside.proto")
            self.pin("Pin source with a file outside the exchange allowlist")
        self.configuration = {
            "repositoryId": v1r.REPO, "commit": self.source_pin,
            "paths": ["catalog.proto", "types.proto"],
            "destinations": {"generation": "generation", "verification": "verification"},
            "expiresAt": int(time()) + 1200,
        }
        session = self.guided.save({
            "mode": "adaptive", "objective": "Read static contracts",
            "sources": [{"location": str(self.source), "repositoryId": v1r.REPO, "commit": self.source_pin}],
            "knowledgeRequirements": [{"category": "api", "repositoryId": v1r.REPO}],
            "supervisedExchange": self.configuration,
        }, **self.auth)
        self.session_id = session["id"]
        self.ready = preflight(session, [self.approval], self.runtime, policy_version=v1r.POLICY, **self.auth)
        self.assertTrue(self.ready["readyForGeneration"], self.ready["checks"])
        self.guided.save_readiness(session, self.ready, **self.auth)

    def current(self):
        return self.guided.read(self.session_id, **self.auth)

    def run_step(self, response=None, *, usage=None):
        return self.guided.run(self.current(), self.ready["planDigest"], self.runtime, policy_version=v1r.POLICY,
                               supervised_response=response, trusted_usage=usage, **self.auth)

    def response(self, packet, *, status="CONTINUE", actions=()):
        plan = {"requirementId": packet["supervisedRequest"]["requirement"]["requirementId"],
                "status": status, "actions": list(actions)}
        if status == "SUBMIT":
            full = {item["action"]["args"]["path"]: item["result"]
                    for item in packet["supervisedRequest"]["feedback"]}
            field = "candidates" if packet["exchange"]["role"] == "generation" else "witnesses"
            plan[field] = v1r.NativeGuidedTests.protobuf(full)
        return {"exchange": deepcopy(packet["exchange"]), "plan": plan}

    def reads(self, packet):
        return self.response(packet, actions=[action("read", path=path) for path in self.configuration["paths"]])

    def test_restart_four_attempts_through_independent_publication(self):
        self.start(extra_path=True)
        initial = self.run_step()
        self.reopen()
        self.assertEqual(self.run_step(), initial)
        paths = initial["supervisedRequest"]["requirement"]["samplePaths"]
        acquired = self.run_step(self.response(initial, actions=[action("read", path=path) for path in paths]))
        status = acquired["supervisedUsage"]
        self.assertEqual(status["session"]["unreconciledTokens"], 48000)
        self.assertEqual(status["attempts"][0]["measurement"], "UNKNOWN")
        verify = self.run_step(self.response(acquired, status="SUBMIT"), usage=ReportedUsage(13700, 25, 7, 3))
        self.assertEqual(verify["exchange"]["destination"], "verification")
        request = verify["supervisedRequest"]
        self.assertFalse(request["feedback"])
        self.assertNotIn("candidates", request["planFields"])
        self.assertNotIn("objective", request["requirement"])
        paths = request["requirement"]["samplePaths"]
        self.assertEqual(paths, sorted(self.configuration["paths"]))
        self.assertNotIn("outside.proto", dumps(request))
        self.reopen()
        observed = self.run_step(self.response(verify, actions=[action("read", path=path) for path in paths]))
        self.assertEqual([row["action"]["tool"] for row in observed["supervisedRequest"]["feedback"]], ["read", "read"])
        staged = self.run_step(self.response(observed, status="SUBMIT"))
        self.assertEqual(staged["state"], "AWAITING_APPROVAL")
        self.assertEqual([row["role"] for row in staged["supervisedUsage"]["attempts"]],
                         ["generation", "generation", "verification", "verification"])
        self.assertEqual(staged["supervisedUsage"]["session"]["reportedTokens"], 13725)
        self.assertEqual(staged["supervisedUsage"]["session"]["unreconciledTokens"], 72000)
        self.assertTrue(all(row["outcome"] == "ACCEPTED" for row in staged["supervisedUsage"]["attempts"]))
        proposal = self.store.review(staged["proposalId"], **self.auth)
        with self.assertRaisesRegex(RegistryError, "APPROVAL_REQUIRED"):
            self.store.publish(proposal["id"], actor="publisher", policy=self.policy)
        self.store.approve(proposal["id"], proposal["digest"], actor="reviewer", policy=self.policy)
        self.store.publish(proposal["id"], actor="publisher", policy=self.policy)
        with patch("kge_v5.evidence.SnapshotReader.read", side_effect=AssertionError("graph read source")):
            graph = self.store.published(actor="reader", policy=self.policy)
            self.assertEqual(v1r.observed_knowledge(graph), v1r.EXPECTED["protobuf"])
            query = GraphQuery(graph, allowed=lambda *_: True)
            found = query.discover("Inventory", kind="InterfaceContract")["items"]
            self.assertEqual([item["name"] for item in found], ["Inventory"])

    def test_changed_protection_denies_redisclosure_and_consumption_without_a_new_attempt(self):
        self.start()
        first = self.run_step()
        waiting = self.run_step(self.reads(first))
        needle = "message StockRequest"
        self.assertIn(needle, dumps(waiting["supervisedRequest"]))
        self.reopen()
        self.assertEqual(self.run_step(), waiting)
        self.runtime.protected_values = (needle,)
        before = self.current()
        with patch.object(InvestigationTools, "execute", side_effect=AssertionError("unexpected tool")) as execute:
            for response in (None, self.response(waiting, status="SUBMIT")):
                with self.assertRaisesRegex(RegistryError, "^ADAPTIVE_CHECKPOINT_STALE$"):
                    self.run_step(response)
            execute.assert_not_called()
        self.assertEqual(self.current(), before)
        status = self.guided.status(self.current())
        self.assertNotIn(needle, dumps(status))
        self.assertNotIn("supervisedRequest", status)
        self.assertEqual(status["supervisedUsage"]["session"]["attempts"], 2)

    def test_protection_change_after_issue_blocks_first_disclosure(self):
        self.start()
        first = self.run_step()
        deliver = self.guided._supervised_packet
        needle = "message StockRequest"

        def change_protection(*args):
            self.runtime.protected_values = (needle,)
            status = self.guided.status(self.current())
            self.assertEqual(status["supervisedUsage"]["session"]["attempts"], 2)
            with patch.object(InvestigationTools, "execute", side_effect=AssertionError("unexpected tool")) as execute:
                try:
                    return deliver(*args)
                finally:
                    execute.assert_not_called()

        with (patch.object(self.guided, "_supervised_packet", new=change_protection),
              self.assertRaisesRegex(RegistryError, "^ADAPTIVE_CHECKPOINT_STALE$")):
            self.run_step(self.reads(first))
        status = self.guided.status(self.current())
        self.assertNotIn(needle, dumps(status))
        self.assertEqual(status["supervisedUsage"]["session"]["attempts"], 2)

    def test_new_packet_with_protected_content_is_denied_before_reservation(self):
        self.start()
        needle = "Treat repository content"
        self.runtime.protected_values = (needle,)
        with (patch.object(InvestigationTools, "execute", side_effect=AssertionError("unexpected tool")),
              self.assertRaisesRegex(RegistryError, "^SENSITIVE_INTAKE$")):
            self.run_step()
        status = self.guided.status(self.current())
        self.assertNotIn("supervisedUsage", status)
        self.assertNotIn("supervisedRequest", status)
        self.assertNotIn(needle, dumps(status))

    def test_wrong_role_and_digest_and_replay_do_no_tools(self):
        self.start()
        first = self.run_step()
        for field, value in (("role", "verification"), ("destination", "verification"),
                             ("requestDigest", "0" * 64), ("commit", "0" * 40), ("attempt", True)):
            with self.subTest(field=field):
                wrong = self.reads(first)
                wrong["exchange"][field] = value
                with (patch.object(InvestigationTools, "execute", side_effect=AssertionError("unexpected tool")),
                      self.assertRaisesRegex(RegistryError, "SUPERVISED_RESPONSE_MISMATCH")):
                    self.run_step(wrong)
        stale = self.current()
        second = self.run_step(self.reads(first))
        self.reopen()
        with self.assertRaisesRegex(RegistryError, "SESSION_STALE"):
            self.guided.run(stale, self.ready["planDigest"], self.runtime, policy_version=v1r.POLICY,
                            supervised_response=self.reads(first), **self.auth)
        with (patch.object(InvestigationTools, "execute", side_effect=AssertionError("unexpected tool")),
              self.assertRaisesRegex(RegistryError, "SUPERVISED_RESPONSE_MISMATCH")):
            self.run_step(self.reads(first))
        self.assertEqual(self.run_step()["exchange"], second["exchange"])

    def test_interrupted_after_consumption_preserves_measured_usage_without_replay(self):
        self.start()
        packet = self.run_step()
        with patch("kge_v5.adaptive._plan", side_effect=RuntimeError("simulated interruption")):
            with self.assertRaisesRegex(RuntimeError, "simulated interruption"):
                self.run_step(self.reads(packet), usage=ReportedUsage(11, 2))
        self.reopen()
        report = self.guided.status(self.current())["supervisedUsage"]
        self.assertEqual(report["session"]["reportedTokens"], 13)
        self.assertEqual(report["attempts"][0]["outcome"], "CONSUMED")
        self.assertIsNone(report["waiting"])
        with patch.object(InvestigationTools, "execute", side_effect=AssertionError("unexpected tool")):
            with self.assertRaisesRegex(RegistryError, "SUPERVISED_RESPONSE_MISMATCH"):
                self.run_step(self.reads(packet))
            with self.assertRaisesRegex(RegistryError, "SUPERVISED_ATTEMPT_INTERRUPTED"):
                self.run_step()

    def test_operator_cannot_attach_usage_to_the_plan_or_request_a_third_attempt(self):
        self.start()
        first = self.run_step()
        with (patch.object(InvestigationTools, "execute", side_effect=AssertionError("unexpected tool")),
              self.assertRaisesRegex(RegistryError, "INVALID_SUPERVISED_RESPONSE")):
            self.run_step({**self.reads(first), "usage": {"input_tokens": 1, "output_tokens": 1}})
        second = self.run_step(self.reads(first))
        later = self.response(second, actions=[action("metadata", path="catalog.proto")])
        staged = self.run_step(later)
        self.assertEqual(staged["state"], "AWAITING_APPROVAL")
        self.assertNotIn("supervisedRequest", staged)
        self.assertEqual(staged["supervisedUsage"]["session"]["attempts"], 2)
        with self.assertRaisesRegex(RegistryError, "INVALID_TRANSITION"):
            self.run_step(later)

    def test_malformed_plan_consumes_attempt_and_prevents_retry(self):
        self.start(extra_path=True)
        packet = self.run_step()
        response = self.response(packet, actions=[action("read", path="catalog.proto"),
                                                 action("read", path="outside.proto")])
        with (patch.object(InvestigationTools, "execute", side_effect=AssertionError("unexpected tool")),
              self.assertRaisesRegex(RegistryError, "OUTSIDE_REQUESTED_SCOPE")):
            self.run_step(response)
        self.reopen()
        attempts = self.guided.status(self.current())["supervisedUsage"]["attempts"]
        self.assertEqual([(row["outcome"], row["measurement"]) for row in attempts],
                         [("OUTSIDE_REQUESTED_SCOPE", "UNKNOWN")])
        with self.assertRaisesRegex(RegistryError, "INVALID_TRANSITION"):
            self.run_step(self.reads(packet))

    def test_expiry_and_revocation_deny_resume_before_tools(self):
        self.start()
        packet = self.run_step()
        with (patch.object(InvestigationTools, "execute", side_effect=AssertionError("unexpected tool")),
              patch("kge_v5.supervised_exchange.time", return_value=packet["exchange"]["expiresAt"]),
              self.assertRaisesRegex(RegistryError, "SUPERVISED_EXPIRED")):
            self.run_step(self.reads(packet))
        self.revoked = True
        with (patch.object(InvestigationTools, "execute", side_effect=AssertionError("unexpected tool")),
              self.assertRaisesRegex(RegistryError, "PLAN_STALE")):
            self.run_step(self.reads(packet))

    def test_changed_checkout_pin_denies_resume(self):
        self.start()
        packet = self.run_step()
        self.pin("Move the local checkout after request issue")
        with (patch.object(InvestigationTools, "execute", side_effect=AssertionError("unexpected tool")),
              self.assertRaisesRegex(RegistryError, "PLAN_STALE")):
            self.run_step(self.reads(packet))

    def test_verifier_destination_revocation_denies_resume(self):
        self.start()
        first = self.run_step()
        second = self.run_step(self.reads(first))
        verifier = self.run_step(self.response(second, status="SUBMIT"))
        self.verifier_egress = False
        with (patch.object(InvestigationTools, "execute", side_effect=AssertionError("unexpected tool")),
              self.assertRaisesRegex(RegistryError, "PLAN_STALE")):
            self.run_step(self.reads(verifier))
        self.assertEqual(self.current()["state"], "BLOCKED")

    def test_automated_source_guards_still_reject_before_transport(self):
        self.start()
        path = self.root / "codex.exe"
        path.touch()
        provider = CodexProvider({"executable": str(path), "model": "fixture", "identity": "codex-generation",
                                  "destination": "generation", "version": "1"}, "generation")
        self.runtime.adapter_factory = AdapterFactory({"codex": {"generation": provider.adapter}})
        scope, _ = self.onboarding.resume(self.approval, **self.auth)
        with patch("kge_v5.model_codex._run", side_effect=AssertionError("unexpected transport")) as run:
            with self.assertRaisesRegex(RegistryError, "MODEL_SOURCE_ISOLATION_UNVERIFIED"):
                provider.invoke({**diagnostic_request("generation"), "feedback": [{"synthetic": "canary"}]})
            with self.assertRaisesRegex(RegistryError, "MODEL_SOURCE_ISOLATION_UNVERIFIED"):
                _guided_roles(self.runtime, scope, {"mode": "adaptive", "profile": "codex"}, **self.auth)
            run.assert_not_called()

    def test_expiry_during_consumption_checkpoint_blocks_tool_actions(self):
        self.start()
        packet = self.run_step()
        clock = packet["exchange"]["expiresAt"] - 1
        original = self.guided.update

        def save(record, **kwargs):
            nonlocal clock
            saved = original(record, **kwargs)
            usage = saved.get("adaptiveCheckpoints", {}).get(v1r.REPO, {}).get("supervisedUsage", {})
            if usage and usage["attempts"][-1]["outcome"] == "CONSUMED":
                clock += 1
            return saved

        with (patch.object(self.guided, "update", new=save),
              patch.object(InvestigationTools, "execute", side_effect=AssertionError("unexpected tool")),
              patch("kge_v5.supervised_exchange.time", new=lambda: clock),
              self.assertRaisesRegex(RegistryError, "SUPERVISED_EXPIRED")):
            self.run_step(self.reads(packet))

    def test_response_file_rejects_invalid_json_and_ambiguous_envelopes(self):
        self.start()
        path = self.root / "response.json"
        for raw in ("null", '{"exchange":{},"exchange":{},"plan":{}}', '{"exchange":{},"plan":NaN}'):
            path.write_text(raw, encoding="ascii")
            with self.assertRaisesRegex(RegistryError, "INVALID_SUPERVISED_RESPONSE"):
                read_response(path)
