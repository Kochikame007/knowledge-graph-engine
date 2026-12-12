"""Offline typed host, exact proposal bridge and scripted replay controls."""

from hashlib import sha256
from io import StringIO
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from kge_v5.local_intake.attachment import _encode
from kge_v5.local_intake.task_host import Action, Session, STEP_SCHEMA
from kge_v5.local_go.bundle import _id
from test_local_intake import LocalIntakeFixture
from test_local_java_graph import controller, location, pom


def reply(request, action, arguments):
    return _encode({"schemaVersion": STEP_SCHEMA, "task": request["task"], "sessionId": request["sessionId"],
                    "requestId": request["requestId"], "binding": request["binding"], "action": action,
                    "arguments": arguments})


class _Peer:
    def __init__(self, stream, actions):
        self.stream, self.actions = stream, iter(actions)
        self.buffer = self

    def readline(self, limit):
        request = json.loads(self.stream.getvalue().splitlines()[-1])
        next_step = next(self.actions)
        raw = next_step(request) if callable(next_step) else reply(request, *next_step)
        return raw[:limit]


class LocalAgentTaskTests(LocalIntakeFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        source = self.checkout({"pom.xml": pom("parent", "first", "second"), "first/pom.xml": pom("orchard"),
                                "second/pom.xml": pom("warehouse"), location("first"): controller("first", "alpha"),
                                location("second"): controller("second", "beta")})
        self.base = self.root / "base"
        code, built = self.intake(source, "base")
        self.assertEqual(code, 0, built)
        self.revision = built["revision"]
        self.original = (self.base / "graph.json").read_bytes()
        self.graph = json.loads(self.original)
        self.document = self.root / "synthetic.md"
        self.raw = b"# Notes\r\n\r\n## Review\r\n\r\nFor the orchard module, check the synthetic review marker.\r\n"
        self.document.write_bytes(self.raw)

    def args(self, name):
        return ("agent-task", "--task", "markdown-attachment/1", "--base", self.base, "--revision", self.revision,
                "--document", self.document, "--output", self.root / name)

    def run_peer(self, actions, name="run"):
        from contextlib import redirect_stderr, redirect_stdout
        from kge_v5.__main__ import main

        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err), patch("sys.stdin", _Peer(out, actions)):
            code = main(["repo-graph", *map(str, self.args(name))])
        return code, json.loads((out.getvalue() or err.getvalue()).splitlines()[-1])

    def clear_steps(self, *, terminal=None, lookup=None):
        def inspect(request, action, key, result_key):
            handle = request["history"][-1]["result"][result_key][0]["handle"]
            return reply(request, action, {key: handle})

        def propose(request):
            passage, target = (request["history"][index]["result"] for index in (1, 3))
            supports = {"passageSupport": [passage["evidence"]["handle"]],
                        "targetSupport": [item["handle"] for item in target["evidence"]]}
            if terminal == "missing":
                supports["targetSupport"] = ["invented"]
            if callable(terminal):
                terminal()
            return reply(request, "propose", {"node": target["node"], "passage": passage["passage"],
                                              "relation": "RELATED_TO", **supports})

        return [("find_passages", {}),
                lambda req: inspect(req, "inspect_passage", "passage", "passages"),
                ("find_nodes", lookup or {"kind": "MavenModule", "label": "orchard"}),
                lambda req: inspect(req, "inspect_node", "node", "nodes"), propose]

    def test_proposal_exact_replay_and_explicit_confirmation(self):
        code, result = self.run_peer(self.clear_steps())
        self.assertEqual((code, result["status"], result["reads"]), (0, "propose", 4), result)
        run = self.root / "run"
        request = json.loads((run / "turn-01.request.json").read_bytes())
        self.assertIsNone(request["objective"])
        self.assertEqual(request["history"], [])
        self.assertNotIn("orchard", json.dumps(request))
        self.assertNotIn(str(self.document), json.dumps(request))
        self.assertFalse((run / "overlay.json").exists())
        code, replay = self.invoke(*self.args("replayed"), "--replay", run, "--capture-id", result["captureId"])
        self.assertEqual((code, replay), (0, result))
        plan = json.loads((run / "inspection-plan.json").read_bytes())
        self.assertEqual(plan["planId"], result["inspectionPlanId"])
        self.assertEqual(plan["target"]["node"]["label"], "orchard")
        self.assertEqual(plan["passage"]["citation"]["id"], result["passageCitationId"])
        self.assertEqual(plan["document"]["snapshot"]["sha256"], sha256(self.raw).hexdigest())
        self.assertEqual(plan["proposal"]["proposalId"], result["proposalId"])
        self.assertEqual((run / "inspection-plan.json").read_bytes(),
                         (self.root / "replayed/inspection-plan.json").read_bytes())
        output = self.root / "confirmed"
        code, confirmed = self.invoke("confirm-attachment", "--base", self.base, "--document", self.document,
                                      "--plan", run / "inspection-plan.json", "--plan-id", plan["planId"],
                                      "--output", output)
        self.assertEqual(code, 0, confirmed)
        self.assertEqual(confirmed["attachment"]["provenance"]["kind"], "user_supplied")
        self.assertEqual(confirmed["attachment"]["provenance"]["proposal"], plan["proposal"])
        self.assertIn("Agent-proposed attachment, confirmed by the user.",
                      (output / "viewer.html").read_text(encoding="utf-8"))
        self.assertEqual((self.base / "graph.json").read_bytes(), self.original)
        altered = {key: value for key, value in plan.items() if key != "planId"}
        altered["proposal"] = {**altered["proposal"], "proposalId": "proposal:" + "0" * 64}
        altered_id = _id("attachment-plan", altered)
        altered_plan = self.root / "altered-plan.json"
        altered_plan.write_bytes(_encode({**altered, "planId": altered_id}))
        self.assertEqual(self.invoke("confirm-attachment", "--base", self.base, "--document", self.document,
                                     "--plan", altered_plan, "--plan-id", altered_id,
                                     "--output", self.root / "altered")[1]["error"], "STALE_ATTACHMENT_PLAN")
        raw = run / "turn-04.reply.bin"
        raw.write_bytes(raw.read_bytes() + b" ")
        self.assertEqual(self.invoke(*self.args("tampered"), "--replay", run, "--capture-id", result["captureId"])[1]
                         ["error"], "TASK_CAPTURE_MISMATCH")

    def test_duplicate_read_kind_clarifies_and_absence_abstains(self):
        code, result = self.run_peer([("find_nodes", {"kind": "APIEndpoint", "label": "GET /chosen"}),
                                     ("clarify", {"decision": "ambiguous_target"})], "ambiguity")
        self.assertEqual((code, result["status"]), (0, "clarify"))
        evidence = json.loads((self.root / "ambiguity/turn-01.decision.json").read_bytes())["result"]
        self.assertEqual((evidence["status"], evidence["count"]), ("ambiguous", 2))
        self.assertEqual([node["kind"] for node in evidence["nodes"]], ["APIEndpoint", "APIEndpoint"])
        self.assertFalse((self.root / "ambiguity/inspection-plan.json").exists())
        code, result = self.run_peer([("find_nodes", {"kind": "MavenModule", "label": "absent"}),
                                     ("abstain", {"reason": "no_match"})], "absent")
        self.assertEqual((code, result["status"]), (0, "abstain"))
        self.assertFalse((self.root / "absent/inspection-plan.json").exists())

    def test_proof_denies_ambiguous_wrong_kind_missing_support_and_stale_source(self):
        code, result = self.run_peer(self.clear_steps(lookup={"kind": "MavenModule"}), "ambiguous")
        self.assertEqual((code, result["reason"]), (4, "TASK_LOOKUP_NOT_CONCLUSIVE"))
        code, result = self.run_peer(self.clear_steps(lookup={"kind": "APIEndpoint", "label": "GET /chosen"}),
                                     "wrong-kind")
        self.assertEqual((code, result["reason"]), (4, "TASK_TARGET_KIND_DENIED"))
        code, result = self.run_peer(self.clear_steps(terminal="missing"), "support")
        self.assertEqual((code, result["reason"]), (4, "TASK_SUPPORT_MISMATCH"))
        code, result = self.run_peer(self.clear_steps(terminal=lambda: self.document.write_bytes(
            self.raw.replace(b"review marker", b"changed marker"))), "stale")
        self.assertEqual((code, result["reason"]), (4, "TASK_EVIDENCE_CHANGED"))
        for name in ("ambiguous", "wrong-kind", "support", "stale"):
            self.assertFalse((self.root / name / "inspection-plan.json").exists())

    def test_invalid_and_unconfirmed_steps_stop_without_retry(self):
        failures = [
            ("eof", lambda _: b"", "TASK_PEER_EOF"),
            ("oversize", lambda _: b" " * 3000, "TASK_REPLY_BUDGET_EXCEEDED"),
            ("duplicate", lambda _: b'{"action":"unknown","action":"find_nodes"}\n', "INVALID_TASK_STEP"),
            ("widened", ("find_nodes", {"kind": "MavenModule", "path": "../requested"}), "TASK_ARGUMENT_INVALID"),
            ("invented", ("inspect_node", {"node": "n1-invented"}), "TASK_HANDLE_NOT_OFFERED"),
            ("stale", lambda request: reply({**request, "binding": {}}, "find_passages", {}),
             "TASK_STEP_BINDING_MISMATCH"),
        ]
        for name, step, error in failures:
            with self.subTest(name=name):
                code, result = self.run_peer([step], name)
                self.assertEqual((code, result["reason"], result["turns"]), (4, error, 1))
                self.assertFalse((self.root / name / "inspection-plan.json").exists())
        code, result = self.run_peer([("find_nodes", {"kind": "MavenModule"})] * 5, "budget")
        self.assertEqual((code, result["reason"], result["reads"]), (4, "TASK_READ_BUDGET_EXCEEDED", 4))

    def test_same_host_accepts_an_independent_test_task_registration(self):
        task = SimpleNamespace(name="test-probe/1", binding={"fixture": "fixed"}, instruction="Make one read.",
                               tools={"probe": Action("Probe.", {})},
                               terminal={"close": Action("Close.", {"marker": ("observed",)})},
                               read=lambda name, args, session: {"marker": "observed"},
                               finish=lambda name, args, session: {"decision": args})
        session = Session(task, session_id="session:" + "0" * 32)
        self.assertEqual(session.receive(reply(session.request(), "probe", {}))["result"], {"marker": "observed"})
        self.assertEqual(session.receive(reply(session.request(), "close", {"marker": "observed"}))["status"], "close")


if __name__ == "__main__":
    unittest.main()
