"""Offline fixture-envelope and durable attempt controls with scripted transports."""

from copy import deepcopy
from dataclasses import replace
from threading import Thread
import unittest
from unittest.mock import patch

from kge_v5.acquisition.adaptive import AdaptiveBudget, AdaptiveReply
from kge_v5.acquisition.adaptive_execution import _fixture_invoke
from kge_v5.agents import RoleAdapter
from kge_v5.execution import AdapterFactory, ModelProviderError
from kge_v5.providers.fixture_qualification import FixtureAttempts, FixtureLimits, FixtureQualification, ReportedUsage, fixture_usage_report
from kge_v5.sources.registry import RegistryError
import test_adaptive_v1r as v1r
from test_adaptive_planning import action


ROLES = (("fixture-acquirer", "1", "generation"), ("fixture-verifier", "1", "verification"))
LIMITS = FixtureLimits(24000, 48000, 96000, 2, 25, 120, 16 * 1024, 64 * 1024, 4, 4, 8)
REQUEST = {"feedback": [{"result": {"kind": "UNTRUSTED_SOURCE", "text": "évidence"}}]}


def profile(pin="a" * 40, limits=LIMITS):
    return FixtureQualification("1" * 40, "2" * 64, "scripted", "fixture-account", "fixture-model",
                                v1r.ENTERPRISE, v1r.REPO, pin, ("catalog.proto", "types.proto"), ROLES, limits)


class FixtureAttemptTests(unittest.TestCase):
    def setUp(self):
        self.saved = []
        self.state = {}
        self.attempts = self.open(self.state)

    def open(self, state, qualification=None):
        return FixtureAttempts(qualification or profile(), state,
                               lambda value: self.saved.append(deepcopy(value)), 120)

    def dispatch(self, usage=ReportedUsage(13700, 25), role="generation", request=REQUEST):
        self.attempts.invoke(role, request, lambda timeout, data: usage, lambda result: result)
        self.attempts.finish_plan(None)
        self.attempts.checkpoint(self.attempts.state)

    def test_session_and_role_capacity_survives_resume(self):
        self.dispatch()
        reservation, reconciled, accepted = [item["fixtureUsage"]["attempts"][0] for item in self.saved]
        self.assertEqual((reservation["outcome"], reservation["reservedTokens"]), ("RESERVED", 24000))
        self.assertEqual(reconciled["reportedTokens"], 13725)
        self.assertEqual(accepted["outcome"], "ACCEPTED")
        original_deadline = self.attempts.record["deadline"]
        self.attempts = self.open(deepcopy(self.saved[-1]))
        self.assertEqual(self.attempts.record["deadline"], original_deadline)
        self.dispatch()
        with self.assertRaisesRegex(RegistryError, "FIXTURE_ROLE_LIMIT"):
            self.dispatch()
        self.dispatch(role="verification")
        self.dispatch(role="verification")
        report = fixture_usage_report(self.attempts.record)
        self.assertEqual(report["session"]["reportedTokens"], 54900)
        self.assertEqual(report["roles"]["generation"]["reportedTokens"], 27450)
        self.assertEqual(report["roles"]["verification"]["reportedTokens"], 27450)
        self.assertEqual(report["session"]["sourceExcerptBytes"], 4 * len("évidence".encode()))
        self.assertGreater(report["session"]["payloadBytes"], report["session"]["sourceExcerptBytes"])
        with self.assertRaisesRegex(RegistryError, "ADAPTIVE_CHECKPOINT_STALE"):
            self.open(deepcopy(self.saved[-1]), profile(limits=replace(LIMITS, role_calls=1)))

    def test_unknown_invalid_and_over_limit_usage_hold_all_roles(self):
        for usage, error, measured in ((None, "MODEL_USAGE_UNAVAILABLE", 0),
                                       (ReportedUsage(2, True), "INVALID_TRANSPORT_USAGE", 0),
                                       (ReportedUsage(2, 1, 3), "INVALID_TRANSPORT_USAGE", 0),
                                       (ReportedUsage(24000, 1, 7, 1), "FIXTURE_REPORTED_TOKEN_LIMIT", 24001)):
            with self.subTest(error=error, usage=usage):
                self.attempts = self.open({})
                with self.assertRaisesRegex(RegistryError, error):
                    self.dispatch(usage)
                expected_reservation = 0 if measured else 24000
                report = fixture_usage_report(self.saved[-1]["fixtureUsage"])
                self.assertEqual(report["session"]["reportedTokens"], measured)
                self.assertEqual(report["session"]["unreconciledTokens"], expected_reservation)
                self.attempts = self.open(deepcopy(self.saved[-1]))
                with self.assertRaisesRegex(RegistryError, error):
                    self.dispatch(role="verification")
                self.assertEqual(fixture_usage_report(self.attempts.record)["session"]["attempts"], 1)

    def test_rejected_provider_response_preserves_trusted_usage(self):
        def reject(*_):
            raise ModelProviderError("MODEL_RESPONSE_INVALID", usage=ReportedUsage(11, 5, 7, 2))

        with self.assertRaisesRegex(RegistryError, "MODEL_RESPONSE_INVALID"):
            self.attempts.invoke("generation", REQUEST, reject, self.fail)
        attempt, = self.saved[-1]["fixtureUsage"]["attempts"]
        self.assertEqual((attempt["input_tokens"], attempt["output_tokens"], attempt["reportedTokens"]), (11, 5, 16))
        self.assertEqual((attempt["cached_input_tokens"], attempt["reasoning_output_tokens"]), (7, 2))
        self.assertEqual(attempt["outcome"], "MODEL_RESPONSE_INVALID")
        with self.assertRaisesRegex(RegistryError, "MODEL_RESPONSE_INVALID"):
            self.dispatch(role="verification")

    def test_interrupted_attempt_stays_reserved_after_restart(self):
        def interrupted(*_):
            raise OSError("simulated process interruption")

        with self.assertRaises(OSError):
            self.attempts.invoke("generation", REQUEST, interrupted, self.fail)
        self.attempts = self.open(deepcopy(self.saved[-1]))
        with self.assertRaisesRegex(RegistryError, "FIXTURE_ATTEMPT_INTERRUPTED"):
            self.dispatch()
        report = fixture_usage_report(self.attempts.record)
        self.assertEqual((report["session"]["unreconciledTokens"], report["session"]["attempts"]), (24000, 1))

    def test_interrupted_plan_validation_preserves_measurement_and_blocks_restart(self):
        self.attempts.invoke("generation", REQUEST, lambda *_: ReportedUsage(9, 1), lambda usage: usage)
        self.attempts = self.open(deepcopy(self.saved[-1]))
        with self.assertRaisesRegex(RegistryError, "FIXTURE_ATTEMPT_INTERRUPTED"):
            self.dispatch(role="verification")
        report = fixture_usage_report(self.attempts.record)
        self.assertEqual((report["session"]["reportedTokens"], report["session"]["attempts"]), (10, 1))

    def test_admission_holds_without_dispatch_when_reservation_or_excerpt_does_not_fit(self):
        for limits, accepted in ((replace(LIMITS, session_tokens=48000), 2),
                                 (replace(LIMITS, request_source_bytes=1), 0),
                                 (replace(LIMITS, session_source_bytes=10, request_source_bytes=10), 1)):
            with self.subTest(limits=limits, accepted=accepted):
                self.attempts = self.open({}, profile(limits=limits))
                for _ in range(accepted):
                    self.dispatch(ReportedUsage(24000, 0))
                with self.assertRaisesRegex(RegistryError, "FIXTURE_SESSION_LIMIT"):
                    self.attempts.invoke("verification", REQUEST, self.fail, self.fail)
                self.assertEqual(self.attempts.record["hold"], "FIXTURE_SESSION_LIMIT")
                self.assertEqual(len(self.attempts.record["attempts"]), accepted)

    def test_deadlines_and_explicit_profile_admission(self):
        with self.assertRaisesRegex(RegistryError, "INVALID_FIXTURE_PROFILE"):
            replace(LIMITS, role_calls=3)
        with self.assertRaisesRegex(RegistryError, "INVALID_FIXTURE_PROFILE"):
            replace(profile(), roles=(ROLES[0], ROLES[0]))
        self.assertEqual(AdaptiveBudget().reported_tokens, 16000)
        regular = RoleAdapter(ROLES[0][0], ROLES[0][2], self.fail)
        factory = AdapterFactory({"regular": {"generation": lambda: regular}})
        self.assertIsNone(factory.fixture_profile("regular"))
        self.assertIs(factory.role("regular", "generation"), regular)
        invalid = AdapterFactory({"fixture": {"generation": lambda: regular, "verification": lambda: regular}},
                                 fixture_profiles={"fixture": profile()})
        with self.assertRaisesRegex(RegistryError, "INVALID_FIXTURE_PROFILE"):
            invalid.role("fixture", "generation")
        with patch("kge_v5.providers.fixture_qualification.time", return_value=self.attempts.record["deadline"] + 1):
            with self.assertRaisesRegex(RegistryError, "FIXTURE_SESSION_TIMEOUT"):
                self.attempts.invoke("generation", REQUEST, self.fail, self.fail)
        self.assertEqual(self.attempts.record["attempts"], [])


class FixtureDispatchDeadlineTests(unittest.TestCase):
    def dispatch_with_pause(self, role, earlier_limit, boundary, pause):
        clock = 100
        limits = replace(LIMITS, launch_seconds=3) if earlier_limit == "launch_seconds" else LIMITS
        timeout = 3 if earlier_limit == "session_seconds" else 120
        qualification = profile(limits=limits)
        callbacks = []

        def callback(request, deadline):
            callbacks.append((request, deadline))
            return AdaptiveReply({}, 7, 5, 2, 1, 1)

        def advance():
            nonlocal clock
            clock += pause

        def constructor(declaration):
            identity, version, destination = declaration
            return RoleAdapter(identity, destination, self.fail, version, adaptive_only=True,
                               run_until=callback, fixture_only=True)

        roles = {name: (lambda declaration=declaration: constructor(declaration))
                 for name, declaration in zip(("generation", "verification"), ROLES)}
        factory = AdapterFactory({"fixture": roles},
                                 fixture_profiles={"fixture": qualification})
        invocation = factory.invocation

        def construct_invoker(*args, **kwargs):
            if boundary == "factory":
                advance()
            return invocation(*args, **kwargs)

        def construct_worker(*args, **kwargs):
            if boundary == "worker":
                advance()
            return Thread(*args, **kwargs)

        def save(state):
            if boundary == "checkpoint" and state["fixtureUsage"]["attempts"][-1]["outcome"] == "RESERVED":
                advance()

        with (patch("kge_v5.providers.fixture_qualification.monotonic", new=lambda: clock),
              patch("kge_v5.providers.fixture_qualification.time", new=lambda: 1000 + clock),
              patch("kge_v5.execution.monotonic", new=lambda: clock),
              patch("kge_v5.execution.Thread", new=construct_worker),
              patch.object(factory, "invocation", new=construct_invoker)):
            fixture = FixtureAttempts(qualification, {}, save, timeout)
            selected = factory.role("fixture", role)
            if pause < 3:
                _fixture_invoke(fixture, factory, role, selected, REQUEST)
                fixture.finish_plan(None)
                self.assertEqual(callbacks, [(REQUEST, 103)])
                self.assertEqual(fixture.record["attempts"][0]["reportedTokens"], 7)
            else:
                reason = ("FIXTURE_SESSION_TIMEOUT" if boundary == "checkpoint"
                          and earlier_limit == "session_seconds" else "MODEL_TIMEOUT")
                with self.assertRaisesRegex(RegistryError, f"^{reason}$"):
                    _fixture_invoke(fixture, factory, role, selected, REQUEST)
                other_role = "verification" if role == "generation" else "generation"
                with self.assertRaisesRegex(RegistryError, f"^{reason}$"):
                    fixture.invoke(other_role, REQUEST, self.fail, self.fail)
                self.assertEqual(callbacks, [])
                report = fixture_usage_report(fixture.record)
                self.assertEqual(report["session"]["attempts"], 1)
                self.assertEqual(report["session"]["unreconciledTokens"], LIMITS.launch_tokens)
                self.assertEqual(report["attempts"][0]["measurement"], "UNKNOWN")

    def test_pause_before_deadline_preserves_original_bound_for_both_roles(self):
        self.check_pauses((2,))

    def test_expiry_blocks_both_roles_at_every_dispatch_boundary(self):
        self.check_pauses((3, 4))

    def check_pauses(self, pauses):
        for role in ("generation", "verification"):
            for earlier_limit in ("session_seconds", "launch_seconds"):
                for boundary in ("checkpoint", "factory", "worker"):
                    for pause in pauses:
                        with self.subTest(role=role, earlier_limit=earlier_limit, boundary=boundary, pause=pause):
                            self.dispatch_with_pause(role, earlier_limit, boundary, pause)


class FixtureGuidedTests(unittest.TestCase):
    prepare = v1r.NativeGuidedTests.prepare
    policy = v1r.NativeGuidedTests.policy
    reopen = v1r.NativeGuidedTests.reopen
    pin = v1r.NativeGuidedTests.pin
    preflight = v1r.NativeGuidedTests.preflight
    run_step = v1r.NativeGuidedTests.run_step

    def setUp(self):
        self.prepare("protobuf")
        self.launches = []
        self.invalid = False
        self.usage_override = None
        self.install()

    def install(self, limits=LIMITS, paths=("catalog.proto", "types.proto")):
        roles = {
            name: (lambda declaration=declaration, callback=callback: RoleAdapter(
                declaration[0], declaration[2], callback, declaration[1], adaptive_only=True,
                run_until=callback, fixture_only=True))
            for name, declaration, callback in (("generation", ROLES[0], self.generate),
                                                ("verification", ROLES[1], self.verify))
        }
        qualification = replace(profile(self.source_pin, limits), paths=paths)
        self.runtime.adapter_factory = AdapterFactory({"fixture": roles}, fixture_profiles={"fixture": qualification})

    def generate(self, request, deadline):
        return self.respond(request, deadline, "candidates")

    def verify(self, request, deadline):
        return self.respond(request, deadline, "witnesses")

    def respond(self, request, deadline, field):
        self.launches.append((request["role"], deadline))
        response = {"requirementId": request["requirement"]["requirementId"], "status": "CONTINUE", "actions": []}
        if self.invalid:
            response["unexpected"] = True
        elif request["feedback"]:
            files = {item["action"]["args"]["path"]: item["result"] for item in request["feedback"]}
            response.update(status="SUBMIT", **{field: v1r.NativeGuidedTests.protobuf(files)})
        else:
            response["actions"] = [action("read", path=name) for name in ("catalog.proto", "types.proto")]
        if self.usage_override is not None:
            return AdaptiveReply(response, *self.usage_override)
        return AdaptiveReply(response, 13725, 13700, 25, 7, 3)

    def test_one_guided_job_uses_two_separate_roles_and_shared_usage(self):
        session, ready = self.preflight()
        self.assertEqual(ready["jobs"][0]["fixtureQualification"],
                         self.runtime.adapter_factory.fixture_profile("fixture").digest)
        result = self.run_step(session, ready)
        self.assertEqual(result["state"], "AWAITING_APPROVAL")
        self.assertEqual([role for role, _ in self.launches],
                         ["adaptive-planner"] * 2 + ["adaptive-verifier"] * 2)
        report = result["fixtureUsage"]
        self.assertEqual(report["session"]["reportedTokens"], 54900)
        self.assertEqual([item["cached_input_tokens"] for item in report["attempts"]], [7] * 4)
        self.assertEqual(report["attempts"][0]["sourceExcerptBytes"], 0)
        self.assertGreater(report["attempts"][1]["sourceExcerptBytes"], 0)
        self.assertEqual(report["roles"]["verification"]["attempts"], 2)
        self.assertTrue(all(item["outcome"] == "ACCEPTED" for item in report["attempts"]))

    def test_plan_rejection_keeps_usage_and_blocks_retry_and_changed_profile(self):
        self.invalid = True
        session, ready = self.preflight()
        with self.assertRaisesRegex(RegistryError, "INVALID_INVESTIGATION_PLAN"):
            self.run_step(session, ready)
        saved = self.guided._read(session["id"], **self.auth)
        self.assertEqual(self.guided.status(saved)["fixtureUsage"]["session"]["reportedTokens"], 13725)
        self.reopen()
        self.install()
        with self.assertRaisesRegex(RegistryError, "INVALID_INVESTIGATION_PLAN"):
            self.run_step(saved, ready)
        saved = self.guided._read(session["id"], **self.auth)
        self.install(replace(LIMITS, role_calls=1))
        with self.assertRaisesRegex(RegistryError, "PLAN_STALE"):
            self.run_step(saved, ready)
        self.assertEqual(len(self.launches), 1)

    def test_no_dispatch_after_unmeasured_or_invalid_reply(self):
        for usage, error, measurement in (((13725,), "MODEL_USAGE_UNAVAILABLE", "UNKNOWN"),
                                          ((13726, 13700, 25), "INVALID_TRANSPORT_USAGE", "INVALID")):
            with self.subTest(error=error):
                self.launches.clear()
                self.usage_override = usage
                session, ready = self.preflight()
                with self.assertRaisesRegex(RegistryError, error):
                    self.run_step(session, ready)
                saved = self.guided._read(session["id"], **self.auth)
                report = self.guided.status(saved)["fixtureUsage"]
                self.assertEqual(report["attempts"][0]["measurement"], measurement)
                self.assertEqual(report["session"]["unreconciledTokens"], 24000)
                self.assertEqual(len(self.launches), 1)

    def test_path_allowlist_stops_disallowed_tool_before_any_read(self):
        self.install(paths=("catalog.proto",))
        session, ready = self.preflight()
        with self.assertRaisesRegex(RegistryError, "OUTSIDE_REQUESTED_SCOPE"):
            self.run_step(session, ready)
        saved = self.guided._read(session["id"], **self.auth)
        state = saved["adaptiveCheckpoints"][v1r.REPO]
        self.assertEqual(len(self.launches), 1)
        self.assertTrue(all(not scope["metrics"]["sourceReads"] for scope in state["scopes"].values()))
