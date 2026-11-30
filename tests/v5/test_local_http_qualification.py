from copy import deepcopy
from hashlib import sha256
from unittest import TestCase
from unittest.mock import patch

from kge_v5.acquisition.adaptive import AdaptiveReply
from kge_v5.execution import AdapterFactory
from kge_v5.agents import RoleAdapter
from kge_v5.providers.local_http_qualification import LocalHttpAttempts, LocalHttpQualification
from kge_v5.sources.evidence import Locator
from kge_v5.sources.registry import RegistryError


class LocalHttpQualificationTests(TestCase):
    def setUp(self):
        modules = ("main.js", "package.json", "cart.js", "endpoint.js")
        roles = (("planner", "1", "ollama-local:planner"), ("reviewer", "1", "ollama-local:reviewer"))
        reads = tuple((Locator(path, 1, 1), sha256(b"x").hexdigest(), 1) for path in modules)
        self.profile = LocalHttpQualification("enterprise", ("caller", "1" * 40), ("provider", "2" * 40),
                                              roles, modules, reads, "run", "session", "3" * 64, "4" * 64, 2000)
        self.state = {"binding": "job"}
        self.saved = []
        self.now, self.wall = 10, 1000
        started_clock = patch("kge_v5.providers.local_http_qualification.monotonic", side_effect=lambda: self.now)
        wall_clock = patch("kge_v5.providers.local_http_qualification.time", side_effect=lambda: self.wall)
        self.addCleanup(started_clock.stop)
        self.addCleanup(wall_clock.stop)
        started_clock.start()
        wall_clock.start()
        self.attempts = self.open()

    def open(self, state=None):
        return LocalHttpAttempts(self.profile, self.state if state is None else state,
                                 lambda record: self.saved.append(deepcopy(record)), "session", 600,
                                 lambda _: None, ())

    def request(self, remaining):
        return {"requirement": {"readExtents": self.profile.extents()}, "remaining": {"modelCalls": remaining},
                "feedback": []}

    def send(self, role, remaining, transport=lambda _: AdaptiveReply({}, 2, 1, 1), envelope=None):
        request = self.request(remaining)
        return self.attempts.invoke(role, request, transport, request if envelope is None else envelope)

    def assert_code(self, code, function):
        with self.assertRaises(RegistryError) as failure:
            function()
        self.assertEqual(failure.exception.code, code)

    def test_eight_attempts_serial_and_no_ninth(self):
        for role in ("generation", "verification"):
            for remaining in range(4, 0, -1):
                self.send(role, remaining)
                self.attempts.finish(role, None)
                self.attempts.save(self.state)
        self.assert_code("LOCAL_HTTP_CALL_LIMIT", lambda: self.send("generation", 1))
        self.assertEqual(len(self.attempts.report()["attempts"]), 8)

    def test_saved_reply_resumes_and_ambiguous_claim_withholds(self):
        self.send("generation", 4)
        reserved = next(record for record in self.saved if record["localHttpUsage"]["attempts"] and
                        record["localHttpUsage"]["attempts"][0]["outcome"] == "RESERVED")
        self.assert_code("LOCAL_HTTP_ATTEMPT_INTERRUPTED", lambda: self.open(reserved))
        resumed = self.open(self.saved[-2])
        self.assertEqual(resumed.resume("generation", 1), AdaptiveReply({}, 2, 1, 1))
        resumed.finish("generation", None)
        self.assertIsNone(resumed.resume("generation", 1))

    def test_packet_limits_and_rejected_reply_usage(self):
        self.assert_code("LOCAL_HTTP_BYTE_LIMIT", lambda: self.send("generation", 4, envelope={"tooBig": "a" * 16384}))
        self.assertEqual(self.attempts.report()["attempts"], [])
        self.assert_code("LOCAL_HTTP_BYTE_LIMIT", lambda: self.send(
            "generation", 4, lambda _: AdaptiveReply({"tooBig": "a" * 16384}, 10, 5, 5)))
        self.assertEqual(self.attempts.report()["attempts"][0]["reportedTokens"], 10)

    def test_expiry_during_durable_claim_prevents_transport(self):
        def slow_save(record):
            self.saved.append(deepcopy(record))
            self.now += 181
            self.wall += 181

        self.attempts.save = slow_save
        self.assert_code("MODEL_TIMEOUT", lambda: self.send("generation", 4, lambda _: self.fail("transport ran")))
        self.assertEqual(self.attempts.report()["attempts"][0]["outcome"], "RESERVED")

    def test_ordinary_adapter_cannot_enter_dummy_only_enrollment(self):
        roles = {name: lambda spec=spec: RoleAdapter(spec[0], spec[2], lambda _: self.fail("transport ran"), spec[1])
                 for name, spec in zip(("generation", "verification"), self.profile.roles, strict=True)}
        factory = AdapterFactory({"benchmark": roles}, local_http_profiles={"benchmark": self.profile})
        self.assert_code("LOCAL_HTTP_LIVE_DISABLED", lambda: factory.role("benchmark", "generation"))
