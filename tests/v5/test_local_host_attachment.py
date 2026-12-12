"""Ordinary host retrieval with renamed documents and graph evidence."""

from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import unittest
from unittest.mock import patch

from kge_v5.__main__ import main
from kge_v5.local_intake.attachment import _encode
from kge_v5.local_intake import task_ollama
from test_local_intake import LocalIntakeFixture
from test_local_java_graph import controller, location, pom


class HostAttachmentTests(LocalIntakeFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        source = self.checkout({"pom.xml": pom("parent", "yard", "shed"), "yard/pom.xml": pom("iron-works"),
                                "shed/pom.xml": pom("iron-works-extra"),
                                location("yard"): controller("yard", "check", '"/unit-test"'),
                                location("shed"): controller("shed", "survey", '"/unit-test"')})
        code, built = self.intake(source, "base")
        self.assertEqual(code, 0, built)
        self.base, self.revision = self.root / "base", built["revision"]
        self.doc = self.root / "synthetic.md"
        self.original = (self.base / "graph.json").read_bytes()

    def args(self, output, objective="Review the Handover note."):
        return ("agent-task", "--task", "markdown-attachment/1", "--treatment", "host-run", "--base", self.base,
                "--revision", self.revision, "--document", self.doc, "--objective", objective,
                "--output", self.root / output)

    def write(self, text):
        self.doc.write_bytes(text.encode())

    def scripted(self, name, mutation=lambda value: None):
        out, err = StringIO(), StringIO()

        class Peer:
            @property
            def buffer(self):
                return self

            def readline(self, count):
                envelope = json.loads(out.getvalue())
                packet = json.loads(envelope["prompt"].split("<|start_header_id|>user<|end_header_id|>\n\n")[1]
                                    .split("<|eot_id|>")[0])
                value = {"request": packet["request"], "choice": packet["choices"][0]}
                mutation(value)
                return _encode(value)[:count]

        with redirect_stdout(out), redirect_stderr(err), patch("sys.stdin", Peer()):
            code = main(["repo-graph", *map(str, self.args(name)), "--decision-stdin"])
        return code, json.loads((out.getvalue() or err.getvalue()).splitlines()[-1])

    def trace(self, directory):
        return json.loads((self.root / directory / "host-trace.json").read_bytes())

    def test_real_exact_retrieval_wire_confirmation_and_replay(self):
        self.write("# Handover\n\nThe Iron-Works intake uses a staged ledger.\n\n# Background\n\nThe river swells.\n")
        code, prepared = self.invoke(*self.args("prepared"))
        self.assertEqual((code, prepared["status"], prepared["reads"]), (0, "prepared", 4), prepared)
        trace = self.trace("prepared")
        self.assertEqual(trace["selection"]["selectionBasis"], "objective-heading")
        self.assertEqual(trace["selection"]["lookup"]["count"], 1)
        self.assertEqual(trace["selection"]["lookup"]["nodes"][0]["label"], "iron-works")
        self.assertFalse((self.root / "prepared/inspection-plan.json").exists())
        wire = (self.root / "prepared/decision-wire.json").read_bytes()
        self.assertIn(b"staged ledger", wire)
        self.assertNotIn(b"river swells", wire)
        self.assertNotIn(b"sourceSha256", wire)
        self.assertNotIn(b"cite:", wire)
        self.assertNotIn(b"iron-works-extra", wire)
        self.assertEqual(self.invoke(*self.args("prepared-replay"), "--replay", self.root / "prepared",
                                     "--capture-id", prepared["captureId"]), (0, prepared))
        code, result = self.scripted("proposed")
        self.assertEqual((code, result["status"], result["applied"]), (0, "propose", False), result)
        self.assertEqual(self.trace("proposed")["decisionActor"], "scripted-peer")
        self.assertEqual(self.invoke(*self.args("replay"), "--replay", self.root / "proposed",
                                     "--capture-id", result["captureId"]), (0, result))
        plan = self.root / "proposed/inspection-plan.json"
        self.assertFalse((self.root / "proposed/overlay.json").exists())
        citation = json.loads(plan.read_bytes())["passage"]["citation"]
        self.assertEqual(citation["sha256"], sha256(self.doc.read_bytes()[citation["startByte"]:citation["endByte"]]).hexdigest())
        code, confirmed = self.invoke("confirm-attachment", "--base", self.base, "--document", self.doc,
                                      "--plan", plan, "--plan-id", result["inspectionPlanId"],
                                      "--output", self.root / "confirmed")
        self.assertEqual(code, 0, confirmed)
        self.assertEqual((self.base / "graph.json").read_bytes(), self.original)

    def test_host_stops_distinguish_ambiguity_miss_scope_and_limits(self):
        cases = [
            ("duplicate", "Inspect GET /unit-test to see its declaration.", "clarify", "GRAPH_LABEL_AMBIGUOUS", 2),
            ("absent", "The iron-work checkpoint is pending.", "abstain", "GRAPH_LABEL_NOT_FOUND", 0),
            ("route-case", "Inspect get /UNIT-TEST to see its declaration.", "abstain", "GRAPH_LABEL_NOT_FOUND", 0),
            ("href", "Consult the [manual](https://example.invalid/iron-works).", "abstain", "REFERENCE_NOT_FOUND", None),
            ("competing", "The iron-works and iron-works-extra checkpoints differ.", "clarify", "REFERENCE_AMBIGUOUS", None),
            ("paragraphs", "The iron-works checkpoint.\n\nAnother eligible paragraph.", "clarify", "PASSAGE_AMBIGUOUS", None),
            ("cap", "The iron-works checkpoint.\n\n" + "a" * 600, "abstain", "PASSAGE_SEARCH_INCOMPLETE", None),
        ]
        for name, text, status, reason, count in cases:
            with self.subTest(name=name):
                self.write(f"# Handover\n\n{text}\n")
                _, result = self.invoke(*self.args(name))
                trace = self.trace(name)
                self.assertEqual((result["status"], trace["decisionActor"], trace["selection"]["reason"]),
                                 (status, "host", reason))
                self.assertFalse((self.root / name / "decision-wire.json").exists())
                if count is not None:
                    self.assertEqual(trace["selection"]["lookup"]["count"], count)
        self.write("# Handover\n\nThe Iron-Works intake.\n\n# Review\n\nThe iron-works-extra intake.\n")
        _, result = self.invoke(*self.args("token-boundary", "Compare Handovers."))
        self.assertEqual((result["status"], self.trace("token-boundary")["selection"]["headingMatchCount"]), ("clarify", 0))

    def test_invalid_terminal_cannot_apply_or_widen(self):
        self.write("# Handover\n\nThe iron-works intake uses a staged ledger.\n")
        cases = (("stale", lambda value: value.update(request="previous"), "TASK_HOST_REPLY_BINDING"),
                 ("swapped", lambda value: value["choice"].update(node=value["choice"]["passage"]), "TASK_HOST_REPLY_EVIDENCE"),
                 ("missing", lambda value: value["choice"].pop("targetSupport"), "TASK_HOST_REPLY_EVIDENCE"),
                 ("wide", lambda value: value["choice"].update(path="private"), "TASK_HOST_REPLY_EVIDENCE"))
        for name, mutation, reason in cases:
            with self.subTest(name=name):
                code, result = self.scripted(name, mutation)
                self.assertEqual((code, result["reason"], result["reads"]), (4, reason, 4))
                self.assertFalse((self.root / name / "inspection-plan.json").exists())
        self.assertEqual((self.base / "graph.json").read_bytes(), self.original)

    def test_link_and_image_metadata_cannot_supply_a_reference(self):
        links = (
            '[manual](iron-works)',
            '[manual](iron-works "local service notes")',
            '[manual](notes "iron-works")',
            "![diagram](<iron-works in (archive)> 'iron-works-extra')",
            '[status](notes (iron-works))',
            '[status](notes "a ) mark and iron-works")',
        )
        for index, link in enumerate(links):
            with self.subTest(link=link):
                name = f"opaque-{index}"
                self.write(f"# Handover\n\nConsult {link} for context.\n")
                code, result = self.invoke(*self.args(name))
                trace = self.trace(name)
                self.assertEqual((code, result["status"], result["reads"]), (0, "abstain", 2))
                self.assertEqual(trace["selection"]["reason"], "REFERENCE_NOT_FOUND")
                self.assertNotIn("lookup", trace["selection"])
                self.assertFalse((self.root / name / "decision-wire.json").exists())

    def test_visible_prose_keeps_exact_citation_but_uncertain_link_withholds(self):
        paragraph = 'Consult ![diagram](iron-works-extra "iron-works-extra") for Iron-Works.\n'
        self.write(f"# Handover\n\n{paragraph}")
        code, result = self.scripted("visible")
        self.assertEqual((code, result["status"]), (0, "propose"))
        plan = json.loads((self.root / "visible/inspection-plan.json").read_bytes())
        self.assertEqual(plan["target"]["node"]["label"], "iron-works")
        self.assertEqual(plan["passage"]["text"], paragraph)
        self.assertEqual(plan["passage"]["citation"]["sha256"], sha256(paragraph.encode()).hexdigest())

        for index, bad in enumerate(('[guide](notes "iron-works)', '[guide](part(archive) "iron-works")',
                                     '[guide](<notes "iron-works")')):
            with self.subTest(bad=bad):
                name = f"uncertain-{index}"
                self.write(f"# Handover\n\nIron-Works uses {bad}.\n")
                code, result = self.invoke(*self.args(name))
                trace = self.trace(name)
                self.assertEqual((code, result["status"], result["reads"]), (0, "abstain", 2))
                self.assertEqual(trace["selection"]["reason"], "REFERENCE_METADATA_UNCERTAIN")
                self.assertFalse((self.root / name / "decision-wire.json").exists())

    def test_opt_in_checkpoint_posts_once_only_after_four_reads_and_keeps_legacy_claim(self):
        self.write("# Handover\n\nThe iron-works intake uses a staged ledger.\n")
        grant = self.root / "original-admission.json"
        grant.write_bytes(_encode({"graph": {"revision": self.revision, "sha256": sha256(self.original).hexdigest()},
                                  "document": {"fileName": self.doc.name, "bytes": self.doc.stat().st_size,
                                               "sha256": sha256(self.doc.read_bytes()).hexdigest()}, "provider": {},
                                  "objectives": [{"id": "clear", "utf8Text": "Review the Handover note."}]}))
        base_sha = sha256(grant.read_bytes()).hexdigest()
        checkpoint = self.root / "host-admission.json"
        checkpoint.write_bytes(_encode({"schemaVersion": "kge-host-run-attachment-admission/1",
                                       "sourceAdmissionSha256": base_sha, "treatment": "host-run-attachment/1",
                                       "wireProfile": "kge-host-run-terminal-llama32-raw/1", "maxInferenceRequests": 1}))
        pin = sha256(checkpoint.read_bytes()).hexdigest()
        launch = self.root / "launch.json"
        launch.write_bytes(_encode({"schemaVersion": "kge-agent-task-ollama-launch/1", "admissionSha256": pin,
                                    "port": 10991, "daemonPid": 410, "runnerPort": 10992, "runnerPid": 411,
                                    "modelStore": str(self.root / "store"), "installedWrapper": str(self.root / "wrapper"),
                                    "beforeLaunch": {"ramFreeMiB": 2000, "vramFreeMiB": 4800}}))
        old = self.root / "agent-task-live-claims/clear"
        old.mkdir(parents=True)
        seen = []

        def transport(provider, route, deadline, payload, **options):
            self.assertEqual(route, "/api/generate")
            raw = json.dumps(payload, ensure_ascii=True, allow_nan=False).encode("ascii")
            options["capture"]("request", raw, None)
            options["authorize"]()
            packet = json.loads(payload["prompt"].split("<|start_header_id|>user<|end_header_id|>\n\n")[1]
                                .split("<|eot_id|>")[0])
            self.assertEqual(packet["lookup"]["count"], 1)
            self.assertEqual(packet["candidate"]["label"], "iron-works")
            seen.append(packet)
            result = {"model": provider.model, "done": True, "done_reason": "stop", "prompt_eval_count": 140,
                      "eval_count": 55, "response": json.dumps({"request": packet["request"], "choice": packet["choices"][0]})}
            options["capture"]("response", _encode(result), 200)
            return result

        def live_args(name):
            args = self.args(name)
            return args[:args.index("--objective")] + args[-2:] + ("--ollama-admission", grant, "--ollama-case", "clear",
                   "--ollama-launch", launch, "--ollama-launch-sha256", sha256(launch.read_bytes()).hexdigest(),
                   "--host-admission", checkpoint, "--host-admission-sha256", pin)

        with (patch.object(task_ollama, "ADMISSION_SHA", base_sha), patch.object(task_ollama.LivePeer, "_runtime"),
              patch.object(task_ollama.Launch, "verify"), patch.object(task_ollama.reader, "_authorize_write"),
              patch.object(task_ollama.reader, "_check_loaded"),
              patch("kge_v5.providers.model_ollama.OllamaProvider._request", new=transport)):
            code, result = self.invoke(*live_args("controlled"))
            self.assertEqual((code, result["status"], result["reads"], len(seen)), (0, "propose", 4, 1), result)
            self.assertEqual(self.trace("controlled")["decisionActor"], "model")
            code, blocked = self.invoke(*live_args("repeat"))
            self.assertEqual((code, blocked["status"], len(seen)), (4, "unavailable", 1), blocked)
        self.assertTrue(old.is_dir())
        self.assertTrue((self.root / "host-run-attachment-live-claims/clear/reservation.json").is_file())
        self.assertEqual(self.invoke(*self.args("model-replay"), "--replay", self.root / "controlled",
                                     "--capture-id", result["captureId"]), (0, result))
