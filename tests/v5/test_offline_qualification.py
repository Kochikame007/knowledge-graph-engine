"""Focused bounds and authority checks for the opt-in offline exchange."""

from copy import deepcopy
from hashlib import sha256
from time import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from kge_v5.acquisition.investigation import InvestigationTools
from kge_v5.providers.supervised_exchange import (
    ExchangeWaiting, OFFLINE_VERSION, SupervisedExchange, check_offline_packet, check_offline_registry, profile_digest,
    roles_for, usage_report, validate_profile,
)
from kge_v5.sources.evidence import Locator
from kge_v5.sources.registry import RegistryError
from kge_v5.sources.source import snapshot_identity


class OfflineQualificationTests(unittest.TestCase):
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

    def exchange(self, state, response=None):
        return SupervisedExchange(self.configuration, state, "session:test", self.scope.enterprise,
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
        check_offline_packet(self.configuration, record)
        record["waiting"]["request"]["feedback"] = [{"new": "content"}]
        with self.assertRaisesRegex(RegistryError, "ADAPTIVE_CHECKPOINT_STALE"):
            check_offline_packet(self.configuration, record)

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
