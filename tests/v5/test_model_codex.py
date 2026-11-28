"""Transport and fail-closed tests. The suite makes no subscription calls."""

import json
import os
from pathlib import Path
import sys
import tempfile
from time import monotonic, sleep
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from kge_v5.execution import AdapterFactory, diagnostic_request
from kge_v5.lifecycle import _guided_roles
from kge_v5.model_codex import CodexProvider, _json, _parse_response, _run
from kge_v5.registry import RegistryError


def encode_events(rows):
    return "\n".join(map(json.dumps, rows)).encode("utf-8")


def events(plan, usage=None, extra=()):
    rows = [{"type": "thread.started", "thread_id": "test"}, {"type": "turn.started"},
            *extra, {"type": "item.completed",
                     "item": {"id": "item_1", "type": "agent_message", "text": json.dumps(plan)}},
            {"type": "turn.completed", "usage": usage}]
    return encode_events(rows)


class CodexProviderTests(TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        exe = self.root / ("codex.exe" if os.name == "nt" else "codex")
        exe.touch()
        self.settings = {"type": "codex-cli", "executable": str(exe), "identity": "planner", "version": "1",
                         "model": "test-model", "destination": "codex:test-planner"}
        self.provider = CodexProvider(self.settings, "generation")
        self.request = diagnostic_request("generation")
        self.plan = self.request["planFields"]

    def test_qualified_response_and_usage(self):
        body = json.dumps(self.plan).encode()
        usage = {"input_tokens": 14100, "cached_input_tokens": 71, "output_tokens": 30}
        result = _parse_response(events(self.plan, usage), body, self.plan, 24000)
        self.assertEqual((result.prompt_tokens, result.completion_tokens, result.total_tokens), (14100, 30, 14130))
        with self.assertRaisesRegex(RegistryError, "REPORTED_TOKEN_LIMIT"):
            _parse_response(events(self.plan, usage), body, self.plan, 14130)

    def test_non_json_numeric_literals_are_rejected(self):
        body = json.dumps(self.plan).encode()
        usage = {"input_tokens": 17, "output_tokens": 4, "cached_input_tokens": 73}
        reasoning = {"type": "item.completed",
                     "item": {"type": "reasoning", "text": "Quoted NaN, Infinity, and -Infinity"}}
        stream = events(self.plan, usage, [reasoning])
        reply = _parse_response(stream, body, self.plan, 24000)
        self.assertEqual((reply.prompt_tokens, reply.completion_tokens, reply.total_tokens), (17, 4, 21))

        for literal in (b"NaN", b"Infinity", b"-Infinity"):
            invalid_body = body.replace(b'"DEFER"', literal)
            rows = [json.loads(line) for line in stream.splitlines()]
            rows[-2]["item"]["text"] = invalid_body.decode("ascii")
            cases = {
                "event usage": (stream.replace(b'"cached_input_tokens": 73', b'"cached_input_tokens": ' + literal),
                                body),
                "completed message": (encode_events(rows), body),
                "final response": (stream, invalid_body),
            }
            with self.subTest(literal=literal, boundary="shared decoder"), self.assertRaisesRegex(
                    RegistryError, "^MODEL_RESPONSE_INVALID$"):
                _json(b'{"ignored":{"value":' + literal + b"}}")
            for boundary, (transcript, final) in cases.items():
                with self.subTest(literal=literal, boundary=boundary), self.assertRaisesRegex(
                        RegistryError, "^MODEL_RESPONSE_INVALID$"):
                    _parse_response(transcript, final, self.plan, 24000)

    def test_supported_items_inside_turn_for_both_roles(self):
        reasoning = {"id": "item_0", "type": "reasoning", "text": "Synthetic reasoning"}
        usage = {"input_tokens": 10, "output_tokens": 5}
        for role in ("generation", "verification"):
            with self.subTest(role=role):
                plan = diagnostic_request(role)["planFields"]
                body = json.dumps(plan).encode()
                stream = events(plan, usage, [
                    {"type": "item.completed", "item": reasoning},
                    {"type": "item.started", "item": {"id": "item_1", "type": "agent_message", "text": ""}},
                    {"type": "item.updated", "item": {"id": "item_1", "type": "agent_message", "text": "{"}},
                ])
                reply = _parse_response(stream, body, plan, 24000)
                self.assertEqual((reply.prompt_tokens, reply.completion_tokens, reply.total_tokens), (10, 5, 15))

    def test_invalid_transcript_lifecycle(self):
        body = json.dumps(self.plan).encode()
        usage = {"input_tokens": 10, "output_tokens": 5}
        valid = events(self.plan, usage)
        thread, start, message, complete = map(json.loads, valid.splitlines())
        cases = {
            "missing both starts": [message, complete],
            "missing thread start": [start, message, complete],
            "missing turn start": [thread, message, complete],
            "missing message": [thread, start, complete],
            "missing completion": [thread, start, message],
            "duplicate thread start": [thread, thread, start, message, complete],
            "duplicate turn start": [thread, start, start, message, complete],
            "duplicate message": [thread, start, message, message, complete],
            "duplicate completion": [thread, start, message, complete, complete],
            "reversed starts": [start, thread, message, complete],
            "message before turn": [thread, message, start, complete],
            "message after completion": [thread, start, complete, message],
            "reasoning after completion": [thread, start, message, complete,
                                           {"type": "item.completed", "item": {"type": "reasoning"}}],
        }
        for name, rows in cases.items():
            with self.subTest(case=name), self.assertRaisesRegex(RegistryError, "^MODEL_RESPONSE_INVALID$"):
                _parse_response(encode_events(rows), body, self.plan, 24000)
        with self.assertRaisesRegex(RegistryError, "^MODEL_RESPONSE_INVALID$"):
            _parse_response(valid.rsplit(b"\n", 1)[0] + b'\n{"type":"turn.completed"', body, self.plan, 24000)

    def test_invalid_response_and_tool_events(self):
        body = json.dumps(self.plan).encode()
        usage = {"input_tokens": 10, "output_tokens": 5}
        cases = [(events(self.plan, usage), b'{"broken":', "MODEL_RESPONSE_INVALID"),
                 (events(self.plan, usage), b'{"status":"DEFER","status":"DEFER"}', "MODEL_RESPONSE_INVALID"),
                 (events({**self.plan, "status": "SUBMIT"}, usage), body, "MODEL_RESPONSE_INVALID"),
                 (events(self.plan), body, "MODEL_USAGE_UNAVAILABLE"),
                 (events(self.plan, {**usage, "output_tokens": True}), body, "INVALID_TRANSPORT_USAGE")]
        for tool in ("command_execution", "mcp_tool_call", "web_search", "file_change"):
            unexpected = {"type": "item.started", "item": {"type": tool}}
            cases.append((events(self.plan, usage, [unexpected]), body, "MODEL_TOOL_EVENT_DENIED"))
        for stream, final, error in cases:
            with self.subTest(error=error), self.assertRaisesRegex(RegistryError, error):
                _parse_response(stream, final, self.plan, 24000)

    def test_timeout_terminates_child_and_descendant(self):
        started, escaped = self.root / "started", self.root / "escaped"
        descendant = "from pathlib import Path; import sys,time; time.sleep(1.5); Path(sys.argv[1]).touch()"
        leader = ("import subprocess,sys,time; from pathlib import Path; "
                  "subprocess.Popen([sys.executable,'-c',sys.argv[1],sys.argv[2]]); "
                  "Path(sys.argv[3]).touch(); time.sleep(20)")
        with self.assertRaisesRegex(RegistryError, "MODEL_TIMEOUT"):
            _run([sys.executable, "-c", leader, descendant, str(escaped), str(started)],
                 directory=self.root, environment=os.environ.copy(), deadline=monotonic() + 1)
        self.assertTrue(started.exists())
        sleep(1.55)
        self.assertFalse(escaped.exists())

    def test_profile_is_fail_closed_for_source_and_wrong_role(self):
        with patch("kge_v5.model_codex._run") as invoke:
            for request in ({**self.request, "feedback": [{"text": "source"}]}, diagnostic_request("verification")):
                with self.assertRaisesRegex(RegistryError, "MODEL_SOURCE_ISOLATION_UNVERIFIED"):
                    self.provider.invoke(request)
            verifier = CodexProvider({**self.settings, "identity": "verifier",
                                      "destination": "codex:test-verifier"}, "verification")
            factory = AdapterFactory({"test": {"generation": self.provider.adapter, "verification": verifier.adapter}})
            runtime = SimpleNamespace(adapter_factory=factory, protected_values=())
            scope = SimpleNamespace(enterprise="enterprise:test", repository_id="repo:test", commit="a"*40)
            intake = {"mode": "adaptive", "profile": "test"}
            with self.assertRaisesRegex(RegistryError, "MODEL_SOURCE_ISOLATION_UNVERIFIED"):
                _guided_roles(runtime, scope, intake, "operator", lambda *_: True)
            with self.assertRaisesRegex(RegistryError, "MODEL_EGRESS_DENIED"):
                _guided_roles(runtime, scope, intake, "operator", lambda _, op, _scope: op != "model_egress")
            invoke.assert_not_called()

    def test_authentication_and_provider_failures_are_sanitized(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "unexpected", "CODEX_API_KEY": "unexpected",
                                     "KGE_ACCESS_TOKEN": "unexpected"}):
            with patch("kge_v5.model_codex._run", return_value=(0, b"Logged in using an API key", b"")) as run:
                with self.assertRaisesRegex(RegistryError, "CODEX_CHATGPT_AUTH_REQUIRED"):
                    self.provider.invoke(self.request)
                self.assertEqual(run.call_count, 1)
                self.assertFalse({"OPENAI_API_KEY", "CODEX_API_KEY", "KGE_ACCESS_TOKEN"} &
                                 run.call_args.kwargs["environment"].keys())
        for provider, error in ((b"usage_limit_reached", "CODEX_USAGE_LIMIT"), (b"arbitrary", "MODEL_PROVIDER_FAILED")):
            with patch("kge_v5.model_codex._run", side_effect=[(0, b"Logged in using ChatGPT", b""), (1, b"", provider)]) as run:
                with self.assertRaisesRegex(RegistryError, error):
                    self.provider.invoke(self.request)
                launch = run.call_args.args[0]
                self.assertIn('forced_login_method="chatgpt"', launch)
                self.assertIn("--ephemeral", launch)
                self.assertEqual(json.loads(run.call_args.kwargs["prompt"]), self.request)
