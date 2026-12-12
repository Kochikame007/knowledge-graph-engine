"""Offline provider wire, exact scoped admission and no-resend controls."""

from hashlib import sha256
import json
import os
from time import monotonic
import unittest
from unittest.mock import patch

from kge_v5.execution import ModelProviderError
from kge_v5.local_intake import task_ollama, task_ollama_wire
from kge_v5.local_intake import task_ollama_launch
from kge_v5.local_intake.attachment import _encode
from kge_v5.local_intake.attachment_task import AttachmentTask
from kge_v5.local_intake.task_ollama_launch import _probe
from kge_v5.local_intake.task_host import Session
from kge_v5.providers.fixture_qualification import ReportedUsage
from test_local_intake import LocalIntakeFixture
from test_local_java_graph import controller, location, pom


class TaskOllamaTests(LocalIntakeFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        source = self.checkout({"pom.xml": pom("parent", "workshop"), "workshop/pom.xml": pom("workshop"),
                                location("workshop"): controller("workshop", "sample")})
        code, built = self.intake(source, "base")
        self.assertEqual(code, 0, built)
        self.base = self.root / "base"
        self.revision = built["revision"]
        self.doc = self.root / "synthetic.md"
        self.doc.write_bytes(b"# Notes\n\n## Brief\n\nWorkshop uses a fabricated peg <|eot_id|> marker.\n")
        payload = {"graph": {"revision": self.revision, "sha256": sha256((self.base / "graph.json").read_bytes()).hexdigest()},
                   "document": {"fileName": self.doc.name, "bytes": self.doc.stat().st_size,
                                "sha256": sha256(self.doc.read_bytes()).hexdigest()}, "provider": {},
                   "objectives": [{"id": "clear", "utf8Text": "Assess the Brief note."}]}
        self.enrollment = self.root / "approved.json"
        self.enrollment.write_bytes(_encode(payload))
        self.pin = sha256(self.enrollment.read_bytes()).hexdigest()
        self.launch = self.root / "launch.json"
        self.launch.write_bytes(_encode({"schemaVersion": "kge-agent-task-ollama-launch/1", "admissionSha256": self.pin,
                                         "port": 10081, "daemonPid": 401, "runnerPort": 10082, "runnerPid": 402,
                                         "modelStore": str(self.root / "models"), "installedWrapper": str(self.root / "wrapper"),
                                         "beforeLaunch": {"ramFreeMiB": 1600, "vramFreeMiB": 4500}}))
        self.launch_pin = sha256(self.launch.read_bytes()).hexdigest()

    def args(self, name, *, live=True):
        base = ("agent-task", "--task", "markdown-attachment/1", "--base", self.base, "--revision", self.revision,
                "--document", self.doc, "--output", self.root / name)
        return base + (("--ollama-admission", self.enrollment, "--ollama-case", "clear", "--ollama-launch", self.launch,
                        "--ollama-launch-sha256", self.launch_pin) if live else ())

    def offline(self, replies, *, fail=None):
        turns = []

        def request(provider, route, deadline, payload=None, **options):
            if route == "/api/version":
                return {"version": "0.40.21"}
            if route == "/api/status":
                return {"cloud": {"disabled": fail != "cloud"}}
            if route == "/api/tags":
                return {"models": [{"name": provider.model, "digest": provider.model_digest}]}
            if route == "/api/ps":
                return {"models": [{"model": provider.model, "digest": provider.model_digest, "size": 100,
                                    "size_vram": 80, "context_length": 4096 if fail == "context" else 8192}]}
            self.assertEqual(route, "/api/generate")
            raw = json.dumps(payload, ensure_ascii=True, allow_nan=False).encode("ascii")
            options["capture"]("request", raw, None)
            if fail == "changed_launch":
                self.launch.write_bytes(self.launch.read_bytes() + b" ")
            options["authorize"]()
            packet = json.loads(payload["prompt"].split("<|start_header_id|>user<|end_header_id|>\n\n")[1]
                                .split("<|eot_id|>")[0])
            turns.append((payload, packet, raw))
            if fail == "timeout":
                raise ModelProviderError("MODEL_TIMEOUT", usage=ReportedUsage(89, 34))
            action, args = replies[len(turns)-1](packet)
            nonce = "wrong" if fail == "nonce" else packet["request"]
            reply = {"model": provider.model, "done": True, "done_reason": "stop", "prompt_eval_count": 80,
                     "eval_count": 25, "response": json.dumps({"request": nonce,
                                                               "step": {"action": action, "arguments": args}})}
            options["capture"]("response", _encode(reply), 200)
            return reply

        return turns, (patch.object(task_ollama, "ADMISSION_SHA", self.pin),
                       patch.object(task_ollama.Launch, "verify"), patch.object(task_ollama.reader, "_authorize_write"),
                       patch("kge_v5.providers.model_ollama.OllamaProvider._request", new=request))

    def controlled(self, name, replies, *, fail=None):
        from contextlib import ExitStack

        turns, patches = self.offline(replies, fail=fail)
        with ExitStack() as stack:
            for change in patches:
                stack.enter_context(change)
            response = self.invoke(*self.args(name))
        return response, turns

    def test_minimized_wire_valid_model_steps_replay_exactly_and_claim_once(self):
        replies = [lambda _: ("find_passages", {}),
                   lambda p: ("inspect_passage", {"passage": p["results"][-1]["passages"][0]["handle"]}),
                   lambda _: ("find_nodes", {"kind": "MavenModule", "label": "workshop"}),
                   lambda p: ("inspect_node", {"node": p["results"][-1]["nodes"][0]["handle"]}),
                   lambda p: ("propose", {"node": p["results"][-1]["node"], "passage": p["results"][1]["passage"],
                                           "targetSupport": [item["handle"] for item in p["results"][-1]["evidence"]],
                                           "passageSupport": [p["results"][1]["evidence"]["handle"]],
                                           "relation": "RELATED_TO"})]
        (code, result), turns = self.controlled("run", replies)
        self.assertEqual((code, result["status"], result["applied"]), (0, "propose", False), result)
        self.assertEqual(len(turns), 5)
        for payload, packet, raw in turns:
            self.assertLessEqual(len(raw), 10000)
            self.assertLessEqual(len(payload["prompt"].encode("ascii")) + 2, 6000)
            self.assertEqual(set(packet), {"request", "objective", "remainingReads", "actions", "results"})
            self.assertNotIn("sourceSha256", raw.decode())
            self.assertNotIn("GET /", raw.decode())
            self.assertNotIn("cite:", raw.decode())
            self.assertNotIn(self.revision, raw.decode())
            self.assertNotIn("\"clear\"", payload["prompt"])
        self.assertNotIn("fabricated peg", turns[1][0]["prompt"])
        self.assertIn(r"\u003c|eot_id|\u003e", turns[2][0]["prompt"])
        audit = json.loads((self.root / "run/provider-audit.json").read_bytes())
        self.assertEqual([item["usage"]["outputTokens"] for item in audit["turns"]], [25]*5)
        code, replay = self.invoke(*self.args("replay", live=False), "--objective", "Assess the Brief note.",
                                   "--replay", self.root / "run", "--capture-id", result["captureId"])
        self.assertEqual((code, replay), (0, result))
        self.assertEqual((self.root / "run/inspection-plan.json").read_bytes(),
                         (self.root / "replay/inspection-plan.json").read_bytes())
        (_, repeated), extra = self.controlled("repeat", replies)
        self.assertEqual(extra, [])
        repeat_audit = json.loads((self.root / "repeat/provider-audit.json").read_bytes())
        self.assertEqual(repeated["status"], "unavailable")
        self.assertEqual(repeat_audit["turns"][0]["status"], "TASK_OLLAMA_CASE_ALREADY_CLAIMED")

    def test_denies_changed_enrollment_objective_and_document_before_provider(self):
        with patch("kge_v5.providers.model_ollama.OllamaProvider._request") as provider:
            _, denied = self.invoke(*self.args("unapproved"))
            self.assertEqual(denied["error"], "TASK_OLLAMA_RECORD_MISMATCH")
            with patch.object(task_ollama, "ADMISSION_SHA", self.pin):
                _, denied = self.invoke(*self.args("objective"), "--objective", "replacement")
                self.assertEqual(denied["error"], "TASK_OLLAMA_SCOPE_DENIED")
                self.doc.write_bytes(self.doc.read_bytes().replace(b"peg", b"pin"))
                _, denied = self.invoke(*self.args("changed"))
                self.assertEqual(denied["error"], "TASK_OLLAMA_SCOPE_DENIED")
            provider.assert_not_called()

    def test_cloud_context_and_reply_denials_preserve_usage_and_stop(self):
        for condition, reason in (("cloud", "TASK_OLLAMA_RUNTIME_MISMATCH"), ("context", "READER_DEPLOYMENT_MISMATCH"),
                                  ("timeout", "MODEL_TIMEOUT")):
            with self.subTest(condition=condition):
                (code, result), turns = self.controlled(condition, [], fail=condition)
                self.assertEqual((code, result["status"], result["turns"]), (4, "unavailable", 1))
                audit = json.loads((self.root / condition / "provider-audit.json").read_bytes())["turns"][0]
                self.assertEqual(audit["status"], reason)
                self.assertEqual(len(turns), int(condition == "timeout"))
                if condition == "timeout":
                    self.assertEqual(audit["usage"], {"inputTokens": 89, "outputTokens": 34})
                    self.assertTrue((self.root / "agent-task-live-claims/clear/reservation.json").is_file())

    def test_wrong_nonce_and_widened_arguments_never_reach_a_second_turn(self):
        (code, result), turns = self.controlled("neg", [lambda _: ("find_passages", {})], fail="nonce")
        self.assertEqual((code, result["status"], len(turns)), (4, "unavailable", 1))
        audit = json.loads((self.root / "neg/provider-audit.json").read_bytes())["turns"][0]
        self.assertEqual(audit["status"], "TASK_OLLAMA_STEP_BINDING")
        self.assertEqual(audit["usage"]["outputTokens"], 25)
        session = Session(AttachmentTask(self.base, self.revision, self.doc))
        request = session.request()
        _, _, _, token = task_ollama_wire.envelope(request)
        raw = _encode({"request": token, "step": {"action": "find_passages", "arguments": {"path": "../other"}}})
        decision = session.receive(task_ollama_wire.step(raw, request, token))
        self.assertEqual(decision["reason"], "TASK_ARGUMENT_INVALID")

    def test_launch_change_at_write_boundary_denies_and_replay_records_stop(self):
        (code, result), turns = self.controlled("changed-launch", [], fail="changed_launch")
        self.assertEqual((code, result["status"], len(turns)), (4, "unavailable", 0))
        audit = json.loads((self.root / "changed-launch/provider-audit.json").read_bytes())["turns"][0]
        self.assertEqual(audit["status"], "TASK_OLLAMA_RECORD_MISMATCH")
        self.assertFalse(audit["writeAuthorized"])
        self.assertEqual(self.invoke(*self.args("replayed-stop", live=False), "--objective", "Assess the Brief note.",
                                     "--replay", self.root / "changed-launch", "--capture-id", result["captureId"]),
                         (4, result))

    def test_render_budget_denies_before_runtime_or_reservation(self):
        with patch.object(task_ollama_wire, "MAX_WIRE_BYTES", 1):
            (code, result), turns = self.controlled("wire-denial", [])
        self.assertEqual((code, result["status"], len(turns)), (4, "unavailable", 0))
        audit = json.loads((self.root / "wire-denial/provider-audit.json").read_bytes())["turns"][0]
        self.assertEqual(audit["status"], "TASK_OLLAMA_WIRE_BUDGET")
        self.assertFalse((self.root / "agent-task-live-claims").exists())

    def test_launch_binds_runner_model_blob_and_detects_process_or_file_change(self):
        root = self.root / "models"
        blobs = root / "blobs"
        blobs.mkdir(parents=True)

        def install(path, raw):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
            return sha256(raw).hexdigest()

        def blob(raw, kind):
            digest = sha256(raw).hexdigest()
            path = blobs / f"sha256-{digest}"
            install(path, raw)
            return path, {"digest": f"sha256:{digest}", "size": len(raw), "mediaType": kind}

        _, config = blob(b"fabricated-config", "config")
        weights, layer = blob(b"fabricated-weights", "application/vnd.ollama.image.model")
        manifest = {"config": config, "layers": [layer]}
        registry = install(root / task_ollama_launch._MANIFEST, _encode(manifest))
        wrapper = install(self.root / "wrapper", _encode({**manifest, "layers": [layer, {"digest": f"sha256:{registry}"}]}))
        daemon = self.root / "ollama.exe"
        runner = self.root / "lib/ollama/llama-server.exe"
        daemon_sha, runner_sha = install(daemon, b"fabricated-daemon"), install(runner, b"fabricated-runner")
        procs = ({"ExecutablePath": str(daemon), "CommandLine": "daemon"},
                 {"ExecutablePath": str(runner), "CommandLine": "runner"})
        args = ["runner", "--offline", "--model", str(weights), "--host", "127.0.0.1", "--port", "10082",
                "-c", "8192", "-np", "1"]

        def launch():
            return task_ollama_launch.Launch(json.loads(self.launch.read_bytes()),
                                              {"executableSha256": daemon_sha, "installedWrapperSha256": wrapper}, self.pin)

        with (patch.object(task_ollama_launch, "_probe", return_value=procs),
              patch.object(task_ollama_launch, "_current", return_value=((1, 2), (3, 4))) as current,
              patch.object(task_ollama_launch, "_argv", side_effect=lambda value: ["daemon", "serve"] if value == "daemon" else args),
              patch.object(task_ollama_launch, "_RUNNER_SHA", runner_sha),
              patch.object(task_ollama.reader, "MODEL_DIGEST", registry)):
            candidate = launch()
            candidate.verify(monotonic() + 2)
            current.return_value = ((1, 2), (3, 5))
            with self.assertRaisesRegex(ModelProviderError, "TASK_OLLAMA_PROCESS_CHANGED"):
                candidate.verify(monotonic() + 2)
            current.return_value = ((1, 2), (3, 4))
            args[3] = str(self.root / "other-weights")
            with self.assertRaisesRegex(ModelProviderError, "TASK_OLLAMA_RUNNER_DENIED"):
                launch().verify(monotonic() + 2)
            weights.write_bytes(b"changed")
            with self.assertRaisesRegex(ModelProviderError, "TASK_OLLAMA_FILE_PIN_MISMATCH"):
                candidate.verify(monotonic() + 2)

    @unittest.skipUnless(os.name == "nt", "Windows process witness")
    def test_owned_runner_listener_parent_and_exact_loopback(self):
        process = [{"ProcessId": 401, "Created": "123456789012345"},
                   {"ProcessId": 402, "ParentProcessId": 401, "Created": "123456789012346"}]
        listeners = [{"LocalAddress": "127.0.0.1", "LocalPort": 10081, "OwningProcess": 401},
                     {"LocalAddress": "127.0.0.1", "LocalPort": 10082, "OwningProcess": 402}]
        with patch("subprocess.check_output", return_value=_encode({"process": process, "listen": listeners})):
            self.assertEqual(_probe(10081, 10082, 401, 402, monotonic()+1), tuple(process))
        listeners[0]["LocalAddress"] = "0.0.0.0"
        with patch("subprocess.check_output", return_value=_encode({"process": process, "listen": listeners})):
            with self.assertRaisesRegex(ModelProviderError, "TASK_OLLAMA_PROCESS_DENIED"):
                _probe(10081, 10082, 401, 402, monotonic()+1)
