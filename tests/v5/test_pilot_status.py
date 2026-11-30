"""Disclosure controls for the local status projection."""

from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from kge_v5.orchestration.lifecycle import GuidedSessions
from kge_v5.orchestration.pilot_status import export_status
from kge_v5.sources.registry import RegistryError


class PilotStatusTests(unittest.TestCase):
    def render(self, session, *, check=None, policy_version="reviewed", protected_values=()):
        history = SimpleNamespace(history=lambda **_: iter(()))
        return export_status(session, GuidedSessions, history, {}, policy_version,
                             check or Mock(side_effect=AssertionError("unexpected plan probe")), protected_values)

    def test_truncated_or_policy_hidden_details_do_not_revalidate_or_render(self):
        session = {
            "id": "session:" + "a" * 64, "state": "PLAN_REVIEW",
            "intake": {"mode": "deterministic", "sources": [], "objective": "private reviewed objective"},
            "readiness": {"jobs": [{"repositoryId": "repo:private", "commit": "b" * 40}],
                          "checks": [], "policyVersion": "reviewed", "readyForGeneration": True,
                          "assessment": {"batchCount": 2}, "planDigest": "c" * 64},
        }
        for batches, version in ((2, "reviewed"), (1, "changed")):
            session["readiness"]["assessment"]["batchCount"] = batches
            with self.subTest(batches=batches, version=version):
                html = self.render(session, policy_version=version)
                self.assertIn("Ready for plan review", html)
                self.assertIn("No next command confirmed.", html)
                for hidden in ("private reviewed objective", "repo:private", "b" * 40, "c" * 64):
                    self.assertNotIn(hidden, html)

    def test_objective_is_escaped_and_current_protected_text_is_withheld(self):
        objective = 'Find <img src=x onerror=alert(1)>'
        session = {"state": "INTAKE_READY", "intake": {"objective": objective, "sources": []}}
        html = self.render(session)
        self.assertIn("Find &lt;img", html)
        self.assertNotIn("<img", html)
        self.assertNotIn("onerror", self.render(session, protected_values=("onerror",)))

    def test_denied_plan_probe_is_unavailable(self):
        session = {
            "id": "session:" + "d" * 64, "state": "PLAN_REVIEW",
            "intake": {"mode": "deterministic", "sources": [], "objective": "Reviewed private objective"},
            "readiness": {"jobs": [], "checks": [], "policyVersion": "reviewed", "readyForGeneration": True,
                          "baseRevision": None, "planDigest": "c" * 64},
        }
        check = Mock(return_value={"baseRevision": None, "checks": [{"reason": "ACCESS_DENIED"}]})
        html = self.render(session, check=check)
        check.assert_called_once_with()
        for hidden in ("Reviewed private objective", "c" * 64, "plan is stale", "ACCESS_DENIED", "guide preflight"):
            self.assertNotIn(hidden, html)
        self.assertIn("Unavailable", html)
        check.side_effect = RegistryError("ACCESS_DENIED")
        self.assertIn("Unavailable", self.render(session, check=check))
