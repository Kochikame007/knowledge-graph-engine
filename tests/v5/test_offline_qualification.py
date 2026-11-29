"""Focused bounds and authority checks for the opt-in offline exchange."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from kge_v5.acquisition.investigation import InvestigationTools
from kge_v5.orchestration.lifecycle import GuidedSessions
from kge_v5.orchestration.queue import IngestionQueue
from kge_v5.providers.supervised_exchange import (
    ExchangeWaiting, OFFLINE_VERSION, SupervisedExchange, check_offline_packet, check_offline_registry, profile_digest,
    roles_for, usage_report, validate_profile,
)
from kge_v5.sources.evidence import Locator
from kge_v5.sources.registry import RegistryError
from kge_v5.sources.source import snapshot_identity


class OfflineQualificationTests(unittest.TestCase):
    SESSION_ID = "session:" + "7" * 64

    def setUp(self):
        self.scope = SimpleNamespace(enterprise="enterprise:test", repository_id="repo:test",
                                     commit="1" * 40, registry_revision="2" * 64)
        self.scopes = ("repo:test", "module:" + "4" * 64, "module:" + "5" * 64)
        self.configuration = {
            "version": OFFLINE_VERSION, "enterpriseId": self.scope.enterprise, "repositoryId": "repo:test",
            "commit": self.scope.commit, "snapshotId": snapshot_identity(self.scope),
            "registryRevision": self.scope.registry_revision, "mappingApproval": "approval:" + "6" * 64,
            "destinations": {"generation": "offline:gen", "verification": "offline:verify"},
            "expiresAt": int(time()) + 1800,
            "paths": ["root.proto", "p/local.proto", "c/main.go"],
            "routes": [
                {"scope": scope, "scopeId": self.scopes[index], "category": category, "format": file_format,
                 "reads": [{"path": path, "contentDigest": sha256(b"ok").hexdigest(), "sourceBytes": 2}]}
                for index, (scope, category, file_format, path) in enumerate((
                    (".", "api", ".proto", "root.proto"), ("p", "api", None, "p/local.proto"),
                    ("c", "call", ".go", "c/main.go")))
            ],
        }
        self.configuration = validate_profile(self.configuration)
        self.routes = {route["scopeId"]: route for route in self.configuration["routes"]}

    def exchange(self, state, response=None, *, session_id=SESSION_ID):
        return SupervisedExchange(self.configuration, state, session_id, self.scope.enterprise,
                                  response, None, Mock(), ())

    def request(self, scope=None, feedback=None):
        route = self.routes[scope or self.scopes[0]]
        return {"requirement": {key: value for key, value in route.items() if key != "reads"},
                "tools": [], "feedback": [] if feedback is None else feedback}

    def issue(self, state, role, scope=None, feedback=None):
        with self.assertRaises(ExchangeWaiting):
            self.exchange(state).issue(role, "binding", self.request(scope, feedback), Mock())

    def accept(self, state):
        record = state["supervisedUsage"]
        waiting = record["waiting"]["exchange"]
        response = {"exchange": waiting, "plan": {"status": "SUBMIT", "actions": []}}
        exchange = self.exchange(state, response)
        exchange.consume(waiting["role"], "binding", Mock())
        exchange.finish(None)

    def test_profile_identity_normalizes_routes_and_binds_authority(self):
        reordered = deepcopy(self.configuration)
        reordered["paths"].reverse()
        reordered["routes"].reverse()
        self.assertEqual(profile_digest(validate_profile(reordered)), profile_digest(self.configuration))
        roles_for(self.configuration, self.scope, "operator", lambda *_: True)
        registry = {"providerMappings": [{"repositoryId": "repo:test",
                                          "approvalId": self.configuration["mappingApproval"]}]}
        check_offline_registry(self.configuration, registry)
        for field in ("enterprise", "repository_id", "commit", "registry_revision"):
            changed = SimpleNamespace(**{**vars(self.scope), field: "other"})
            with self.assertRaisesRegex(RegistryError, "SUPERVISED_SCOPE_MISMATCH"):
                roles_for(self.configuration, changed, "operator", lambda *_: True)
        with self.assertRaisesRegex(RegistryError, "SUPERVISED_SCOPE_MISMATCH"):
            check_offline_registry(self.configuration, {"providerMappings": []})
        for field, bad in (("version", "future"), ("destinations", {"generation": "relay", "verification": "offline:v"}),
                           ("routes", self.configuration["routes"][:2])):
            with self.subTest(field=field), self.assertRaisesRegex(RegistryError, "INVALID_SUPERVISED_PROFILE"):
                validate_profile({**self.configuration, field: bad})

    def test_route_and_role_limits_account_for_all_reservations(self):
        state = {}
        for role in ("generation", "verification"):
            for scope in self.scopes:
                for _ in range(2):
                    self.issue(state, role, scope)
                    self.accept(state)
                with self.assertRaisesRegex(RegistryError, "SUPERVISED_EXCHANGE_LIMIT"):
                    self.issue(state, role, scope)
        report = usage_report(state["supervisedUsage"])
        self.assertEqual(report["session"]["reservedTokens"], 288000)
        self.assertEqual(report["session"]["unreconciledTokens"], 288000)
        self.assertEqual(report["roles"]["generation"]["reservedTokens"], 144000)
        self.assertEqual(report["routes"][self.scopes[2]]["verification"]["attempts"], 2)

    def test_source_and_complete_request_limits_precede_reservation(self):
        state = {}
        with self.assertRaisesRegex(RegistryError, "SUPERVISED_EXCERPT_LIMIT"):
            self.issue(state, "generation", feedback=[{"kind": "UNTRUSTED_SOURCE", "text": "x" * 16792}])
        request = self.request()
        request["padding"] = "x" * 65300
        with self.assertRaisesRegex(RegistryError, "BUDGET_EXCEEDED"):
            self.exchange(state).issue("generation", "binding", request, Mock())
        self.assertFalse(state["supervisedUsage"]["attempts"])

    def test_role_cumulative_source_limit_precedes_reservation(self):
        state = {}
        for scope in self.scopes[:2]:
            self.issue(state, "generation", scope, [{"kind": "UNTRUSTED_SOURCE", "text": "x" * 16791}])
            self.accept(state)
        with self.assertRaisesRegex(RegistryError, "SUPERVISED_EXCERPT_LIMIT"):
            self.issue(state, "generation", self.scopes[2], [{"kind": "UNTRUSTED_SOURCE", "text": "x" * 478}])
        self.assertEqual(len(state["supervisedUsage"]["attempts"]), 2)

    def test_pending_packet_digest_binds_exact_request(self):
        state = {}
        self.issue(state, "generation")
        record = state["supervisedUsage"]
        check_offline_packet(self.configuration, record, session_id=self.SESSION_ID)
        record["waiting"]["request"]["feedback"] = [{"new": "content"}]
        with self.assertRaisesRegex(RegistryError, "ADAPTIVE_CHECKPOINT_STALE"):
            check_offline_packet(self.configuration, record, session_id=self.SESSION_ID)

    def pending_after_first_response(self):
        state = {}
        self.issue(state, "generation")
        self.accept(state)
        self.issue(state, "generation", feedback=[{"kind": "UNTRUSTED_SOURCE", "text": "ok"}])
        return state

    def test_pending_reservation_rejects_sequence_identity_and_counter_changes(self):
        state = self.pending_after_first_response()
        cases = {
            "missing": lambda rows: rows.pop(),
            "duplicate waiting": lambda rows: rows[0].update(outcome="WAITING"),
            "final already consumed": lambda rows: rows[-1].update(outcome="CONSUMED"),
            "reordered": lambda rows: rows.reverse(),
            "global ordinal": lambda rows: rows[0].update(attempt=2),
            "route ordinal": lambda rows: rows[0].update(routeAttempt=True),
            "older digest repeated": lambda rows: rows[0].update(requestDigest=rows[-1]["requestDigest"]),
            "older session inconsistent": lambda rows: rows[0].update(sessionId="session:" + "8" * 64),
            "envelope destination": lambda rows: rows[-1].update(destination="offline:verify"),
            "envelope digest": lambda rows: rows[-1].update(requestDigest="a" * 64),
            "reservation": lambda rows: rows[-1].update(reservedTokens=0),
            "excerpt bytes": lambda rows: rows[-1].update(sourceExcerptBytes=0),
            "payload bytes": lambda rows: rows[-1].update(payloadBytes=0),
            "wire bytes": lambda rows: rows[-1].update(requestBytes=0),
        }
        for label, mutate in cases.items():
            with self.subTest(label=label):
                saved = deepcopy(state)
                record = saved["supervisedUsage"]
                mutate(record["attempts"])
                before = deepcopy(saved)
                response = {"exchange": record["waiting"]["exchange"], "plan": {"status": "SUBMIT", "actions": []}}
                exchange = self.exchange(saved, response)
                save = Mock()
                with self.assertRaisesRegex(RegistryError, "ADAPTIVE_CHECKPOINT_STALE"):
                    check_offline_packet(self.configuration, record, session_id=self.SESSION_ID)
                with self.assertRaisesRegex(RegistryError, "ADAPTIVE_CHECKPOINT_STALE"):
                    exchange.consume("generation", "binding", save)
                self.assertEqual(saved, before)
                self.assertIs(exchange.response, response)
                save.assert_not_called()

    def test_guided_run_rejects_damaged_reservation_before_runtime_or_save(self):
        state = self.pending_after_first_response()
        record = state["supervisedUsage"]
        response = {"exchange": record["waiting"]["exchange"], "plan": {"status": "SUBMIT", "actions": []}}
        record["attempts"].pop()
        with TemporaryDirectory() as directory:
            path = Path(directory)
            queue = IngestionQueue(path / "queue", path, self.scope.enterprise, None)
            guided = GuidedSessions(path / "sessions", path, self.scope.enterprise, queue)
            current = guided._persist({
                "id": self.SESSION_ID, "enterpriseId": self.scope.enterprise, "actor": "operator",
                "state": "WAITING_FOR_RESPONSE", "intake": {"supervisedExchange": self.configuration},
                "readiness": {"readyForGeneration": True, "planDigest": "plan"},
                "adaptiveCheckpoints": {self.scope.repository_id: state},
            })
            auth = {"actor": "operator", "policy": lambda *_: True, "policy_version": "synthetic"}
            for posted in (None, response):
                runtime = Mock()
                with self.assertRaisesRegex(RegistryError, "ADAPTIVE_CHECKPOINT_STALE"):
                    guided.run(current, "plan", runtime, supervised_response=posted, **auth)
                self.assertEqual(runtime.mock_calls, [])
                self.assertEqual(guided.read(current["id"], actor="operator", policy=auth["policy"]), current)

    def test_exact_restart_consumes_validated_row_and_retains_interruption(self):
        state = self.pending_after_first_response()
        saved = json.loads(json.dumps(state))
        record = saved["supervisedUsage"]
        row = check_offline_packet(self.configuration, record, session_id=self.SESSION_ID)
        self.assertIs(row, record["attempts"][1])
        self.assertEqual(record["waiting"], state["supervisedUsage"]["waiting"])
        earlier = deepcopy(record["attempts"][0])
        response = {"exchange": record["waiting"]["exchange"], "plan": {"status": "SUBMIT", "actions": []}}
        save = Mock()
        self.exchange(saved, response).consume("generation", "binding", save)
        save.assert_called_once_with()
        self.assertEqual(row["outcome"], "CONSUMED")
        self.assertEqual(record["attempts"][0], earlier)
        with self.assertRaisesRegex(RegistryError, "SUPERVISED_ATTEMPT_INTERRUPTED"):
            self.exchange(saved)

    def test_copied_pending_checkpoint_is_rejected_by_guided_and_exchange_contexts(self):
        state = self.pending_after_first_response()
        recipient_id = "session:" + "8" * 64
        response = {"exchange": state["supervisedUsage"]["waiting"]["exchange"],
                    "plan": {"status": "SUBMIT", "actions": []}}
        transplanted = deepcopy(state)
        exchange = self.exchange(transplanted, response, session_id=recipient_id)
        save = Mock()
        with self.assertRaisesRegex(RegistryError, "ADAPTIVE_CHECKPOINT_STALE"):
            exchange.consume("generation", "binding", save)
        save.assert_not_called()
        self.assertIs(exchange.response, response)
        self.assertEqual(transplanted, state)

        with TemporaryDirectory() as directory:
            path = Path(directory)
            queue = IngestionQueue(path / "queue", path, self.scope.enterprise, None)
            guided = GuidedSessions(path / "sessions", path, self.scope.enterprise, queue)
            shared = {
                "enterpriseId": self.scope.enterprise, "actor": "operator", "state": "WAITING_FOR_RESPONSE",
                "intake": {"supervisedExchange": self.configuration},
                "readiness": {"readyForGeneration": True, "planDigest": "plan"},
                "adaptiveCheckpoints": {self.scope.repository_id: deepcopy(state)},
            }
            donor = guided._persist({**shared, "id": self.SESSION_ID})
            recipient = guided._persist({**shared, "id": recipient_id})
            auth = {"actor": "operator", "policy": lambda *_: True}
            for posted in (None, response):
                runtime = Mock()
                with self.assertRaisesRegex(RegistryError, "ADAPTIVE_CHECKPOINT_STALE"):
                    guided.run(recipient, "plan", runtime, policy_version="synthetic",
                               supervised_response=posted, **auth)
                self.assertEqual(runtime.mock_calls, [])
                self.assertEqual(guided.read(donor["id"], **auth), donor)
                self.assertEqual(guided.read(recipient["id"], **auth), recipient)

    def test_approved_extent_checked_before_read_and_digest_before_feedback(self):
        reader = Mock()
        reader.inventory = {"files": [{"path": "root.proto", "bytes": 2}]}
        reader._protected_values = ()
        reader.read.return_value = "no"
        tools = InvestigationTools(reader, allowed_tools={"read"}, allowed_paths={"root.proto"},
                                   approved_reads={Locator("root.proto"): (sha256(b"ok").hexdigest(), 2)})
        with self.assertRaisesRegex(RegistryError, "OUTSIDE_REQUESTED_SCOPE"):
            tools.execute("read", {"path": "root.proto", "startLine": 1, "endLine": 1})
        reader.read.assert_not_called()
        with self.assertRaisesRegex(RegistryError, "SUPERVISED_EVIDENCE_MISMATCH"):
            tools.execute("read", {"path": "root.proto"})
        reader.read.assert_called_once_with(Locator("root.proto"))
