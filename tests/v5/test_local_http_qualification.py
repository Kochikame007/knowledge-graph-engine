from copy import deepcopy
from hashlib import sha256
import json
from time import monotonic
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from kge_v5.acquisition.adaptive import AdaptiveReply
from kge_v5.execution import AdapterFactory, ModelProviderError
from kge_v5.agents import RoleAdapter
from kge_v5.cli_host import LocalHost
from kge_v5.providers.local_http_qualification import LocalHttpAttempts, LocalHttpQualification
from kge_v5.providers.local_http_prompt import MODEL_DIGEST, OUTPUT_LIMIT, prompt_bound
from kge_v5.providers.fixture_qualification import ReportedUsage
from kge_v5.providers.model_ollama import OllamaProvider, chat_envelope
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
        self.assertEqual(resumed.resume("generation", 1, 0, lambda: self.request(4)), AdaptiveReply({}, 2, 1, 1))
        resumed.finish("generation", None)
        self.assertIsNone(resumed.resume("generation", 1, 1, lambda: self.fail("applied reply retried")))

    def test_changed_reservation_or_request_blocks_resume(self):
        self.send("generation", 4)
        changed = deepcopy(self.state)
        changed["localHttpUsage"]["attempts"][0]["packetDigest"] = "0" * 64
        self.assert_code("LOCAL_HTTP_CHECKPOINT_STALE", lambda: self.open(changed))
        resumed = self.open(deepcopy(self.state))
        self.assert_code("LOCAL_HTTP_CHECKPOINT_STALE",
                         lambda: resumed.resume("generation", 1, 0, lambda: self.request(3)))

    def test_applied_reservation_identity_is_required_before_later_send(self):
        self.send("generation", 4)
        self.attempts.finish("generation", None)
        changed = deepcopy(self.state)
        changed["localHttpUsage"]["attempts"][0]["deadline"] += 1
        self.assert_code("LOCAL_HTTP_CHECKPOINT_STALE", lambda: self.open(changed))

    def test_measured_rejected_reply_is_durable_and_never_retried(self):
        def reject(_):
            raise ModelProviderError("MODEL_OUTPUT_LIMIT", usage=ReportedUsage(100, 12))

        self.assert_code("MODEL_OUTPUT_LIMIT", lambda: self.send("generation", 4, reject))
        reservation = self.saved[-1]["localHttpUsage"]["attempts"][0]
        self.assertEqual((reservation["reportedTokens"], reservation["promptTokens"], reservation["completionTokens"]),
                         (112, 100, 12))
        self.assert_code("MODEL_OUTPUT_LIMIT", lambda: self.open(self.saved[-1]))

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


class LiveLocalProviderTests(TestCase):
    def setUp(self):
        self.model = "qwen3.5-9b-8k:latest"
        self.provider = OllamaProvider({"url": "http://127.0.0.1:11434", "allowLoopbackHttp": True, "localOnly": True,
                                        "model": self.model, "modelDigest": MODEL_DIGEST, "contextTokens": 8192,
                                        "think": False, "timeoutSeconds": 180, "identity": "local-verify",
                                        "version": "v1", "destination": "ollama-local:verification"})
        packet = {"role": "adaptive-verifier", "requirement": {"requirementId": "sample"},
                  "tools": [], "semanticKinds": {"http-call": {}}}
        self.envelope = chat_envelope(packet, self.model, 8192, False)
        self.envelope["options"]["num_predict"] = OUTPUT_LIMIT
        self.admission = [{"version": "0.40.16"}, {"cloud": {"disabled": True}},
                          {"models": [{"name": self.model, "digest": MODEL_DIGEST}]}]

    def test_valid_and_rejected_plans_preserve_actual_usage(self):
        answer = {"requirementId": "sample", "status": "DEFER", "actions": [], "witnesses": []}
        complete = {"model": self.model, "done": True, "prompt_eval_count": 100, "eval_count": 12,
                    "message": {"role": "assistant", "content": json.dumps(answer)}}
        responses = [(complete, None), ({**complete, "done_reason": "length"}, "MODEL_OUTPUT_LIMIT"),
                     ({**complete, "message": {"role": "assistant", "content": "invalid"}}, "MODEL_RESPONSE_INVALID"),
                     ({**complete, "eval_count": OUTPUT_LIMIT + 1}, "LOCAL_HTTP_TOKEN_LIMIT")]
        for reply, denied in responses:
            with (self.subTest(denied=denied), patch.object(self.provider, "_request", side_effect=[*self.admission, reply]) as send):
                if denied:
                    with self.assertRaisesRegex(RegistryError, denied) as error:
                        self.provider.invoke_live_http(self.envelope, monotonic() + 5, authorize=lambda: None)
                    self.assertEqual(error.exception.usage.input_tokens, 100)
                    self.assertEqual(error.exception.usage.output_tokens, reply["eval_count"])
                else:
                    self.assertEqual(self.provider.invoke_live_http(self.envelope, monotonic() + 5, authorize=lambda: None),
                                     AdaptiveReply(answer, 112, 100, 12))
                self.assertEqual([call.args[0] for call in send.call_args_list],
                                 ["/api/version", "/api/status", "/api/tags", "/api/chat"])
                self.assertEqual(send.call_args.kwargs["live_response_limit"], 16 * 1024)

    def test_bound_and_cloud_mismatch_block_chat(self):
        self.assertLess(prompt_bound(self.envelope), 6656)
        larger = deepcopy(self.envelope)
        larger["messages"][1]["content"] = "x" * 6656
        with patch.object(self.provider, "_request") as send:
            with self.assertRaisesRegex(RegistryError, "MODEL_CONTEXT_LIMIT"):
                self.provider.invoke_live_http(larger, monotonic() + 5, authorize=lambda: None)
            send.assert_not_called()
        with patch.object(self.provider, "_request", side_effect=[self.admission[0], {"cloud": {"disabled": False}}]) as send:
            with self.assertRaisesRegex(RegistryError, "LOCAL_HTTP_DEPLOYMENT_MISMATCH"):
                self.provider.invoke_live_http(self.envelope, monotonic() + 5, authorize=lambda: None)
            self.assertEqual([call.args[0] for call in send.call_args_list], ["/api/version", "/api/status"])

    def test_host_opt_in_is_distinct_and_rejects_a_second_daemon(self):
        role = {"type": "ollama", "url": "http://127.0.0.1:11434", "allowLoopbackHttp": True, "localOnly": True,
                "model": self.model, "modelDigest": MODEL_DIGEST, "contextTokens": 8192, "think": False,
                "timeoutSeconds": 180, "identity": "local-plan", "version": "v1", "destination": "ollama-local:gen"}
        config = {"models": {"benchmark": {"generation": role,
                                           "verification": {**role, "identity": "local-verify",
                                                            "destination": "ollama-local:verify"}}},
                  "sockShopLocalHttp": {"benchmark": {"runId": "run", "sessionId": "session:one",
                                                     "runtimeDigest": "1" * 64, "deploymentDigest": "2" * 64,
                                                     "expires": 100}}}
        host = SimpleNamespace(enterprise="enterprise:sock-post-control", config=config)
        factory = LocalHost.adapter_factory(host)
        profile = factory.guided_http_profile("benchmark")
        self.assertEqual(sum(row[2] for row in profile.reads), 4852)
        self.assertEqual(factory.role("benchmark", "generation").run.__func__, OllamaProvider.invoke_live_http)
        config["models"]["benchmark"]["verification"]["url"] = "http://127.0.0.1:11435"
        with self.assertRaisesRegex(RegistryError, "INVALID_LOCAL_HTTP_PROFILE"):
            LocalHost.adapter_factory(host)
        config.pop("sockShopLocalHttp")
        self.assertIsNone(LocalHost.adapter_factory(host).guided_http_profile("benchmark"))

    def test_grant_revocation_after_metadata_admission_blocks_chat(self):
        def revoked():
            raise RegistryError("MODEL_EGRESS_DENIED")

        with patch.object(self.provider, "_request", side_effect=self.admission) as send:
            with self.assertRaisesRegex(RegistryError, "MODEL_EGRESS_DENIED"):
                self.provider.invoke_live_http(self.envelope, monotonic() + 5, authorize=revoked)
            self.assertEqual([call.args[0] for call in send.call_args_list],
                             ["/api/version", "/api/status", "/api/tags"])
