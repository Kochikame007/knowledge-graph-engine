"""Exercise the trusted transport with controlled responses and normal role admission."""

import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from kge_v5.__main__ import Commands, parser
from kge_v5.acquisition.adaptive import AdaptiveReply
from kge_v5.cli_host import LocalHost
from kge_v5.execution import AdapterFactory, diagnostic_request
from kge_v5.orchestration.lifecycle import _guided_roles
from kge_v5.providers.model_ollama import OllamaProvider
from kge_v5.sources.registry import RegistryError


MODEL = "sample:local"
DIGEST = "a" * 64
TOKEN = "test-credential" * 4
SETTINGS = {"type": "ollama", "url": "http://127.0.0.1:11434", "allowLoopbackHttp": True, "localOnly": True,
            "identity": "planner", "version": "1", "destination": "local:planner", "model": MODEL,
            "modelDigest": DIGEST, "contextTokens": 8192, "timeoutSeconds": 9}


def plan(claims="candidates", requirement="test:one"):
    return {"requirementId": requirement, "status": "DEFER", "actions": [], claims: []}


def response(result, *, usage=True, **changes):
    envelope = {"done": True, "done_reason": "stop", "model": MODEL,
                "message": {"role": "assistant", "content": json.dumps(result)}}
    if usage:
        envelope.update(prompt_eval_count=11, eval_count=7)
    return {**envelope, **changes}


def http_response(status, body):
    result = Mock(status=status)
    result.read.return_value = body if isinstance(body, bytes) else json.dumps(body).encode()
    result.__enter__ = Mock(return_value=result)
    result.__exit__ = Mock(return_value=False)
    return result


class ModelProviderTests(TestCase):
    def setUp(self):
        self.provider = OllamaProvider(SETTINGS)
        self.payload = {"role": "adaptive-planner", "requirement": {"requirementId": "test:one"},
                        "tools": [{"id": "list"}, {"id": "read"}], "semanticKinds": ["interface"], "feedback": []}
        self.listing = {"models": [{"model": MODEL, "digest": DIGEST}]}

    def test_loopback_is_literal_and_opted_in(self):
        for entry in (
                {"url": "http://localhost:11434"}, {"url": "http://127.0.0.1:11434/api/chat"},
                {"url": "http://127.0.0.1:11434?x=1"}, {"url": "http://user@127.0.0.1:11434"},
                {"url": "http://127.0.0.1:11434@192.0.2.1"}, {"url": "http://192.0.2.1:11434"},
                {"url": "http://[::ffff:127.0.0.1]:11434"}, {"allowLoopbackHttp": False},
                {"localOnly": False}, {"model": "sample:cloud"}, {"modelDigest": "not-a-pin"}):
            with self.subTest(entry=entry), self.assertRaisesRegex(RegistryError, "INVALID_HOST_CONFIG"):
                OllamaProvider({**SETTINGS, **entry})
        self.assertEqual(OllamaProvider({**SETTINGS, "url": "http://[::1]:11434"}).host, "::1")
        self.assertNotEqual(OllamaProvider({**SETTINGS, "modelDigest": "b" * 64}).version, self.provider.version)

    def test_adaptive_translation_and_token_counts(self):
        with patch.object(self.provider, "_request", side_effect=[self.listing, response(plan())]) as send:
            result = self.provider.invoke(self.payload)
        self.assertEqual(result, AdaptiveReply(plan(), 18, 11, 7))
        path, deadline, chat = send.call_args.args
        self.assertEqual((path, chat["model"], chat["stream"]), ("/api/chat", MODEL, False))
        self.assertEqual(send.call_args_list[0].args, ("/api/tags", deadline))
        self.assertEqual(chat["options"]["num_ctx"], 8192)
        self.assertFalse(chat["truncate"] or chat["shift"])
        self.assertEqual(json.loads(chat["messages"][1]["content"]), self.payload)
        self.assertEqual(set(chat["format"]["required"]), {"requirementId", "status", "actions", "candidates"})
        self.assertNotIn("tools", chat)
        with patch.object(self.provider, "_request", side_effect=[self.listing, response(plan("witnesses"), usage=False)]):
            unmeasured = self.provider.invoke({**self.payload, "role": "adaptive-verifier"})
        self.assertEqual(unmeasured, plan("witnesses"))

    def test_explicit_thinking_changes_only_the_chat_top_level_field(self):
        for role, field in (("adaptive-planner", "candidates"), ("adaptive-verifier", "witnesses")):
            request = {**self.payload, "role": role}
            bodies = []
            for setting in ({}, {"think": False}, {"think": True}):
                with (self.subTest(role=role, setting=setting),
                      patch("kge_v5.providers.model_ollama.http.client.HTTPConnection") as http):
                    transport = http.return_value
                    transport.getresponse.side_effect = [http_response(200, self.listing),
                                                         http_response(200, response(plan(field)))]
                    provider = OllamaProvider({**SETTINGS, **setting})
                    self.assertEqual(provider.invoke(request), AdaptiveReply(plan(field), 18, 11, 7))
                    admission, dispatch = transport.request.call_args_list
                    self.assertEqual(admission.args, ("GET", "/api/tags"))
                    self.assertEqual(dispatch.args[:2], ("POST", "/api/chat"))
                    bodies.append(json.loads(dispatch.args[2]))
            legacy, disabled, enabled = bodies
            self.assertNotIn("think", legacy)
            self.assertEqual(disabled, {**legacy, "think": False})
            self.assertIs(disabled["think"], False)
            self.assertEqual(enabled, {**legacy, "think": True})
            self.assertIs(enabled["think"], True)

    def test_thinking_boolean_validation_and_legacy_versions(self):
        legacy = ("1", "127.0.0.1", 11434, MODEL, DIGEST, 8192, 9)
        for budget in ({}, {"adaptiveRoleCalls": 2}):
            settings = {**SETTINGS, **budget}
            fingerprint = (*legacy, budget) if budget else legacy
            expected = hashlib.sha256(json.dumps(fingerprint, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            self.assertEqual(OllamaProvider(settings).version, "ollama:" + expected)
            self.assertEqual(len({OllamaProvider({**settings, **setting}).version
                                  for setting in ({}, {"think": False}, {"think": True})}), 3)
        for value in (None, 0, 1, "false", "low", [], {}):
            with self.subTest(value=value), self.assertRaisesRegex(RegistryError, "INVALID_HOST_CONFIG"):
                OllamaProvider({**SETTINGS, "think": value})

    def test_role_deadline_reaches_http_dispatch_boundary(self):
        for role in ("generation", "verification"):
            for boundary, expected in (
                    ("intact", [("GET", "/api/tags"), ("POST", "/api/chat")]),
                    ("admission", [("GET", "/api/tags")]),
                    ("worker", []),
                    ("connection", [("GET", "/api/tags")]),
                    ("in_flight", [("GET", "/api/tags"), ("POST", "/api/chat")])):
                with self.subTest(role=role, boundary=boundary):
                    self.check_deadline_control(role, boundary, expected)

    def check_deadline_control(self, role, boundary, expected):
        now = 100.0
        deadline = 104.0
        request = diagnostic_request(role)
        sends = []
        connections = []

        def worker(target, *, daemon):
            def start():
                nonlocal now
                if boundary == "worker":
                    now = deadline
                target()
            return SimpleNamespace(start=start)

        def connection(host, port, *, timeout):
            nonlocal now
            self.assertEqual((host, port), ("127.0.0.1", 11434))
            self.assertEqual(timeout, deadline - now)
            transport = Mock()
            connections.append(transport)
            if boundary == "connection" and len(connections) == 2:
                now = deadline

            def send(method, path, *args):
                nonlocal now
                self.assertLess(now, deadline)
                sends.append((method, path))
                body = self.listing if method == "GET" else response(request["planFields"])
                if method == "POST":
                    chat = json.loads(args[0])
                    self.assertEqual(json.loads(chat["messages"][1]["content"]), request)
                transport.getresponse.return_value = http_response(200, body)
                if (boundary, method) in (("admission", "GET"), ("in_flight", "POST")):
                    now = deadline

            transport.request.side_effect = send
            return transport

        with (patch("kge_v5.execution.monotonic", side_effect=lambda: now),
              patch("kge_v5.execution.Thread", side_effect=worker),
              patch("kge_v5.providers.model_ollama.monotonic", side_effect=lambda: now),
              patch("kge_v5.providers.model_ollama.http.client.HTTPConnection", side_effect=connection)):
            invoke = AdapterFactory({}).invocation(None, 1, deadline=deadline)
            if boundary == "intact":
                self.assertEqual(invoke(self.provider.adapter(), request), AdaptiveReply(request["planFields"], 18, 11, 7))
            else:
                with self.assertRaisesRegex(RegistryError, "MODEL_TIMEOUT"):
                    invoke(self.provider.adapter(), request)
        self.assertEqual(sends, expected)
        for transport in connections:
            transport.close.assert_called_once_with()

    def test_adapter_cap_still_applies_with_or_without_an_engine_deadline(self):
        for engine_deadline in (None, 130.0):
            with (self.subTest(engine_deadline=engine_deadline),
                  patch("kge_v5.providers.model_ollama.monotonic", return_value=100.0),
                  patch.object(self.provider, "_request", side_effect=[self.listing, response(plan())]) as send):
                if engine_deadline is None:
                    self.provider.adapter().run(self.payload)
                else:
                    self.provider.adapter().run_until(self.payload, engine_deadline)
                self.assertEqual([item.args[1] for item in send.call_args_list], [109.0, 109.0])

    def test_standard_http_client_respects_deadline_at_socket_writes(self):
        for role in ("generation", "verification"):
            for delay, expected in (
                    (None, ["GET", "POST", "body"]),
                    ("connect", ["GET"]),
                    ("socket_timeout", ["GET"]),
                    ("body", ["GET", "POST"]),
                    ("response", ["GET", "POST", "body"])):
                with self.subTest(role=role, delay=delay):
                    self.check_socket_deadline(role, delay, expected)

    def check_socket_deadline(self, role, delay, expected):
        now, deadline = 100.0, 101.0
        request = diagnostic_request(role)
        sockets, writes, timeouts = [], [], []

        class Socket:
            def __init__(self, chat):
                self.chat = chat
                self.closed = False

            def setsockopt(self, *args):
                pass

            def settimeout(self, remaining):
                nonlocal now
                timeouts.append(remaining)
                if self.chat and delay == "socket_timeout":
                    now = deadline

            def sendall(self, data):
                nonlocal now
                method = "body"
                if data.startswith((b"GET ", b"POST ")):
                    method = data.partition(b" ")[0].decode("ascii")
                if method == "body":
                    chat = json.loads(data)
                    if json.loads(chat["messages"][1]["content"]) != request:
                        raise AssertionError("Unexpected chat request")
                writes.append((method, now))
                if method == "POST" and delay == "body":
                    now = deadline

            def close(self):
                self.closed = True

        def connect(address, timeout, source_address):
            nonlocal now
            self.assertEqual(address, ("127.0.0.1", 11434))
            self.assertEqual(timeout, deadline - now)
            sock = Socket(chat=bool(sockets))
            sockets.append(sock)
            if sock.chat and delay == "connect":
                now = deadline + 0.125
            return sock

        def receive():
            nonlocal now
            if len(sockets) == 1:
                return http_response(200, self.listing)
            if delay == "response":
                now = deadline
            return http_response(200, response(request["planFields"]))

        with (patch("socket.create_connection", side_effect=connect),
              patch("http.client.HTTPConnection.getresponse", side_effect=receive) as getresponse,
              patch("kge_v5.providers.model_ollama.monotonic", side_effect=lambda: now)):
            adapter = self.provider.adapter()
            if delay is None:
                self.assertEqual(adapter.run_until(request, deadline), AdaptiveReply(request["planFields"], 18, 11, 7))
            else:
                with self.assertRaisesRegex(RegistryError, "MODEL_TIMEOUT"):
                    adapter.run_until(request, deadline)
        self.assertEqual([method for method, _ in writes], expected)
        self.assertTrue(all(sent < deadline for _, sent in writes))
        self.assertEqual(getresponse.call_count, 2 if delay in (None, "response") else 1)
        self.assertTrue(timeouts and all(0 < value <= 1 for value in timeouts))
        self.assertEqual(len(sockets), 2)
        self.assertTrue(all(sock.closed for sock in sockets))

    def test_model_mismatch_blocks_source_transfer(self):
        for item in ({"digest": "b" * 64}, {"remote_host": "unapproved.example"}, {"model": "something:else"}):
            with self.subTest(item=item), patch.object(self.provider, "_request",
                                                       return_value={"models": [{**self.listing["models"][0], **item}]}) as request:
                with self.assertRaisesRegex(RegistryError, "MODEL_NOT_AVAILABLE"):
                    self.provider.invoke(self.payload)
                self.assertEqual(request.call_count, 1)

    def test_bad_output_is_rejected_without_fabricating_usage(self):
        envelopes = (
            (response(plan(), done=False), "MODEL_RESPONSE_INVALID"),
            (response(plan("witnesses")), "MODEL_RESPONSE_INVALID"),
            (response(plan(requirement="other")), "MODEL_RESPONSE_INVALID"),
            (response(plan(), prompt_eval_count=True), "INVALID_TRANSPORT_USAGE"),
            (response(plan(), done_reason="length"), "MODEL_OUTPUT_LIMIT"),
            (response(plan(), message={"role": "assistant", "content": '{"a": 1, "a": 2}'}), "MODEL_RESPONSE_INVALID"),
            (response(plan(), message={"role": "assistant", "content": "not json"}), "MODEL_RESPONSE_INVALID"),
        )
        for envelope, code in envelopes:
            with self.subTest(code=code), patch.object(self.provider, "_request", side_effect=[self.listing, envelope]):
                with self.assertRaisesRegex(RegistryError, code):
                    AdapterFactory({}).invocation(4, 1)(self.provider.adapter(), self.payload)

    def test_transport_denies_redirect_and_distinguishes_provider_errors(self):
        outcomes = ((302, b"", "MODEL_REDIRECT_DENIED"), (404, b"", "MODEL_NOT_AVAILABLE"),
                    (403, b"", "MODEL_PROVIDER_DENIED"), (400, b'{"error":"context length exceeded"}', "MODEL_CONTEXT_LIMIT"),
                    (500, b"", "MODEL_PROVIDER_FAILED"), (200, b"malformed", "MODEL_RESPONSE_INVALID"))
        for status, body, code in outcomes:
            with self.subTest(status=status), patch("kge_v5.providers.model_ollama.http.client.HTTPConnection") as http:
                http.return_value.getresponse.return_value = http_response(status, body)
                with patch.object(self.provider, "_admit_model"), self.assertRaisesRegex(RegistryError, code):
                    self.provider.invoke(self.payload)
                self.assertEqual(http.call_count, 1)
                self.assertEqual(http.call_args.args, ("127.0.0.1", 11434))
                http.return_value.request.assert_called_once()
                http.return_value.close.assert_called_once()
        for error, code in ((TimeoutError, "MODEL_TIMEOUT"), (ConnectionRefusedError, "MODEL_PROVIDER_UNAVAILABLE")):
            with self.subTest(code=code), patch("kge_v5.providers.model_ollama.http.client.HTTPConnection") as http:
                http.return_value.request.side_effect = error
                with self.assertRaisesRegex(RegistryError, code):
                    self.provider.invoke(self.payload)
                http.return_value.request.assert_called_once()

    def test_diagnostics_authorize_profile_and_separate_roles_before_transport(self):
        with TemporaryDirectory() as directory, patch.dict(os.environ, {"KGE_ACCESS_TOKEN": TOKEN}):
            root = Path(directory)
            verifier = {**SETTINGS, "identity": "verifier", "destination": "local:verifier"}
            grants = {}
            config = {"enterpriseId": "enterprise:diagnostics", "workspace": str(root / "workspace"),
                      "stateDirectory": str(root / "state"), "models": {"local": {
                          "generation": SETTINGS, "verification": verifier}},
                      "principals": {"operator": {"tokenSha256": hashlib.sha256(TOKEN.encode()).hexdigest(),
                                                  "grants": grants}}}
            host = LocalHost(config, root / "workspace")
            with patch.object(OllamaProvider, "_request") as request:
                with self.assertRaisesRegex(RegistryError, "ACCESS_DENIED"):
                    host.diagnose_model("local")
                grants["diagnose_model"] = [["local"]]
                verifier["destination"] = SETTINGS["destination"]
                with self.assertRaisesRegex(RegistryError, "INDEPENDENT_VERIFICATION_REQUIRED"):
                    host.diagnose_model("local")
                request.assert_not_called()
            verifier["destination"] = "local:verifier"
            expected = "diagnostic:no-source"
            with patch.object(OllamaProvider, "_request", side_effect=[
                    self.listing, response(plan(requirement=expected)),
                    self.listing, response(plan("witnesses", expected))]) as request:
                args = parser().parse_args(["--workspace", config["workspace"], "--host-config", "unused",
                                            "model", "diagnose", "local"])
                result = Commands(host).run(args)
            self.assertEqual(request.call_count, 4)
            self.assertFalse(result["sourceIncluded"])
            self.assertEqual(result["roles"]["verification"]["promptTokens"], 11)
            with self.assertRaisesRegex(RegistryError, "MODEL_ROLE_UNSUPPORTED"):
                host.adapter_factory().roles("local")

    def test_retired_and_unknown_host_types_fail_before_launch_or_dispatch(self):
        with (TemporaryDirectory() as directory, patch.dict(os.environ, {"KGE_ACCESS_TOKEN": TOKEN}),
              patch("subprocess.Popen") as launch, patch("kge_v5.cli_host._transport") as https,
              patch.object(OllamaProvider, "_request") as ollama):
            root = Path(directory)
            executable = root / "codex.exe"
            executable.touch()
            profile = "test-profile"
            config = {"enterpriseId": "enterprise:diagnostics", "workspace": str(root / "workspace"),
                      "stateDirectory": str(root / "state"), "models": {profile: {}},
                      "principals": {"operator": {"tokenSha256": hashlib.sha256(TOKEN.encode()).hexdigest(),
                                                  "grants": {"diagnose_model": [[profile]]}}}}
            host = LocalHost(config, root / "workspace")
            args = parser().parse_args(["--workspace", config["workspace"], "--host-config", "unused",
                                        "model", "diagnose", profile])
            scope = SimpleNamespace(enterprise=host.enterprise, repository_id="repo:demo", commit="a" * 40)
            for kind in ("codex-cli", "unknown-provider"):
                for name in ("generation", "verification"):
                    with self.subTest(provider=kind, role=name):
                        config["models"][profile] = {
                            role: {"url": f"https://example.test/{role}", "identity": role, "version": "1",
                                   "destination": f"remote:{role}"} for role in ("generation", "verification")
                        }
                        config["models"][profile][name] = {
                            "type": kind, "executable": str(executable), "model": "legacy-model",
                            "identity": name, "version": "1", "destination": f"legacy:{name}",
                        }
                        factory = host.adapter_factory()
                        runtime = SimpleNamespace(adapter_factory=factory, protected_values=())
                        checks = {
                            "selected role": lambda: factory.role(profile, name),
                            "diagnostics CLI": lambda: Commands(host).run(args),
                            "combined intake": lambda: _guided_roles(
                                runtime, scope, {"mode": "combined", "profile": profile}, "operator", lambda *_: True),
                            "adaptive intake": lambda: _guided_roles(
                                runtime, scope, {"mode": "adaptive", "profile": profile}, "operator", lambda *_: True),
                        }
                        for entry, check in checks.items():
                            with self.subTest(entry=entry), self.assertRaises(RegistryError) as failure:
                                check()
                            self.assertEqual(failure.exception.code, "MODEL_ADAPTER_UNAVAILABLE")
                            self.assertEqual(failure.exception.fields, (name,))
            launch.assert_not_called()
            https.assert_not_called()
            ollama.assert_not_called()

    def test_https_diagnostics_still_dispatch_to_both_configured_roles(self):
        with TemporaryDirectory() as directory, patch.dict(os.environ, {"KGE_ACCESS_TOKEN": TOKEN}):
            root = Path(directory)
            roles = {name: {"url": f"https://example.test/{name}", "identity": name, "version": "1",
                            "destination": f"remote:{name}"} for name in ("generation", "verification")}
            roles["verification"]["type"] = "https"
            config = {"enterpriseId": "enterprise:diagnostics", "workspace": str(root / "workspace"),
                      "stateDirectory": str(root / "state"), "models": {"remote": roles},
                      "principals": {"operator": {"tokenSha256": hashlib.sha256(TOKEN.encode()).hexdigest(),
                                                  "grants": {"diagnose_model": [["remote"]]}}}}
            host = LocalHost(config, root / "workspace")
            with patch("kge_v5.cli_host._transport", side_effect=[
                    (200, diagnostic_request(name)["planFields"], "18") for name in roles]) as transport:
                result = host.diagnose_model("remote")
            self.assertEqual([call.args[0].full_url for call in transport.call_args_list],
                             [settings["url"] for settings in roles.values()])
            self.assertEqual([role["reportedTokens"] for role in result["roles"].values()], [18, 18])

    def test_local_roles_still_require_pin_and_destination_egress(self):
        verifier = {**SETTINGS, "identity": "verifier", "destination": "local:verifier"}
        factory = AdapterFactory({"local": {"generation": OllamaProvider(SETTINGS).adapter,
                                           "verification": OllamaProvider(verifier).adapter}})
        runtime = SimpleNamespace(adapter_factory=factory, protected_values=())
        scope = SimpleNamespace(enterprise="enterprise:demo", repository_id="repo:demo", commit="a" * 40)
        bound = (scope.enterprise, scope.repository_id, scope.commit)
        destinations = [(*bound, "local:planner")]

        def policy(actor, operation, target):
            if actor != "operator":
                return False
            return target in destinations if operation == "model_egress" else target == bound

        with patch.object(OllamaProvider, "_request") as request:
            with self.assertRaisesRegex(RegistryError, "VERIFICATION_EGRESS_DENIED"):
                _guided_roles(runtime, scope, {"mode": "adaptive", "profile": "local"}, "operator", policy)
            destinations.append((*bound, "local:verifier"))
            roles = _guided_roles(runtime, scope, {"mode": "adaptive", "profile": "local"}, "operator", policy)
            self.assertEqual([entry[-1] for entry in roles], ["local:planner", "local:verifier"])
            scope.commit = "b" * 40
            with self.assertRaisesRegex(RegistryError, "ACCESS_DENIED"):
                _guided_roles(runtime, scope, {"mode": "adaptive", "profile": "local"}, "operator", policy)
            request.assert_not_called()
