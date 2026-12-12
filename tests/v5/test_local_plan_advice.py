"""Offline synthetic planning packets, exact binding and typed reply denials."""

from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from kge_v5.graph.compiler import canonical_json
from kge_v5.local_go import proof
from kge_v5.local_intake import advice, advice_protocol as wire, planning
from kge_v5.sources.registry import RegistryError
from test_local_intake import LocalIntakeFixture


class LocalPlanAdviceTests(LocalIntakeFixture, unittest.TestCase):
    def fixture(self, *, objective="go_call_graph", files=None):
        root = self.checkout(files if files is not None else {
            "go.mod": "module example.test/synthetic\n\ngo 1.24\n",
            "catalog.go": "package catalog\nfunc Read() {}\n",
            "pom.xml": "<project><artifactId>sample</artifactId></project>\n",
            "src/main/java/Example.java": "package sample;\npublic class Example {}\n",
            "fixture-notes.md": "# PRIVATE_FIXTURE_MARKER\nhttps://example.invalid/local-note\n",
        })
        code, baseline = self.intake(root, "plan", "--plan-only", "--objective", "PRIVATE_OBJECTIVE_MARKER")
        self.plan = self.root / "plan/plan.json"
        self.plan_bytes = self.plan.read_bytes()
        self.enrollment = self.root / "enrollment.json"
        reviewed = {"schemaVersion": "kge-plan-advice-enrollment/1", "source": baseline["source"],
                    "planId": baseline["planId"], "objective": objective}
        self.write_json(self.enrollment, reviewed)
        self.enrollment_sha = sha256(self.enrollment.read_bytes()).hexdigest()
        self.source = root
        return code, baseline

    def write_json(self, path, value):
        path.write_bytes((canonical_json(value) + "\n").encode())

    def common(self):
        return ("--input", self.source, "--plan", self.plan, "--enrollment", self.enrollment,
                "--enrollment-sha256", self.enrollment_sha)

    def export(self, name="packet"):
        return self.invoke("advice-export", *self.common(), "--output", self.root / name)

    def request(self, name="packet"):
        return json.loads((self.root / name / "request.json").read_bytes())

    def reply(self, request, outcome, **fields):
        return {"schemaVersion": "kge-plan-advice-reply/1", "requestId": request["requestId"],
                "requestDigest": request["requestDigest"], "outcome": outcome, **fields}

    def incoming(self, exported, raw=None, *, packet="packet", extra=()):
        args = []
        if raw is not None:
            path = self.root / "child.bin"
            path.write_bytes(raw if isinstance(raw, bytes) else json.dumps(raw).encode())
            args = ["--reply", path]
        return self.invoke("advice-import", *self.common(), "--packet", self.root / packet,
                           "--binding-id", exported["bindingId"], *args, *extra)

    def require_go(self):
        try:
            proof.parser()
        except RegistryError as error:
            self.skipTest(error.code)

    def test_exact_eligible_export_and_advisory_import_preserve_raw_and_plan(self):
        self.require_go()
        code, baseline = self.fixture()
        self.assertEqual((code, baseline["status"], baseline["adapter"]), (4, "ambiguous", None))
        code, exported = self.export()
        self.assertEqual((code, exported["status"]), (0, "exported"))
        request = self.request()
        self.assertEqual(request["objective"], "go_call_graph")
        self.assertEqual({option["family"] for option in request["options"]}, {"Go", "Maven/Spring"})
        self.assertEqual(len(request["evidence"]), 4)
        packet_text = (self.root / "packet/request.json").read_text(encoding="utf-8")
        for private in (str(self.source), baseline["source"]["commit"], baseline["source"]["tree"],
                        baseline["source"]["repositoryId"], baseline["planId"], "PRIVATE_FIXTURE_MARKER",
                        "PRIVATE_OBJECTIVE_MARKER", "fixture-notes.md", "https://", "catalog.go"):
            self.assertNotIn(private, packet_text)
        option = next(option for option in request["options"] if option["family"] == "Go")
        raw = b" \r\n" + json.dumps(self.reply(request, "recommend", option=option["handle"],
                                                support=list(reversed(option["support"])))).encode() + b"\r\n"
        with patch.object(planning, "qualify_git_lane", wraps=planning.qualify_git_lane) as preflight:
            code, result = self.incoming(exported, raw)
        self.assertEqual([call.args[1] for call in preflight.call_args_list], ["go", "java"])
        self.assertEqual((code, result["validation"], result["authority"]), (0, "validated", "advisory_only"))
        self.assertEqual(result["advice"]["family"], "Go")
        self.assertEqual(result["rawReplySha256"], sha256(raw).hexdigest())
        self.assertEqual((self.root / "packet/reply/raw-reply.bin").read_bytes(), raw)
        self.assertEqual(json.loads((self.root / "packet/reply/result.json").read_bytes()), result)
        self.assertEqual(self.plan.read_bytes(), self.plan_bytes)
        self.assertEqual(self.git(self.source, "status", "--porcelain"), b"")
        self.assertFalse(any(self.root.rglob("graph.json")))
        self.assertEqual(self.incoming(exported, raw)[1]["error"], "ADVICE_REPLY_ALREADY_RECORDED")

    def test_missing_or_invalid_enrollment_never_reads_checkout(self):
        self.fixture()
        self.enrollment.write_bytes(self.enrollment.read_bytes() + b"\n")
        with patch.object(planning, "discover", side_effect=AssertionError("read unenrolled checkout")):
            code, denied = self.export()
        self.assertEqual((code, denied["error"]), (4, "ADVICE_ENROLLMENT_MISMATCH"))
        reviewed = json.loads(self.enrollment.read_bytes())
        reviewed["objective"] = "PRIVATE_OBJECTIVE_MARKER"
        self.write_json(self.enrollment, reviewed)
        self.enrollment_sha = sha256(self.enrollment.read_bytes()).hexdigest()
        with patch.object(planning, "discover", side_effect=AssertionError("read unenrolled checkout")):
            self.assertEqual(self.export()[1]["error"], "INVALID_ADVICE_ENROLLMENT")
        self.assertFalse((self.root / "packet").exists())

    def test_unambiguous_plan_has_no_offer_even_with_enrollment(self):
        _, baseline = self.fixture(files={"pom.xml": "<project><artifactId>sample</artifactId></project>\n",
                                         "src/main/java/Example.java": "package sample;\npublic class Example {}\n"})
        self.assertEqual(baseline["status"], "plan-ready")
        with patch.object(planning, "discover", side_effect=AssertionError("read unambiguous checkout")):
            self.assertEqual(self.export()[1]["error"], "INVALID_LOCAL_PLAN")
        self.assertFalse((self.root / "packet").exists())

    def test_manifest_and_parser_must_both_qualify_before_any_export(self):
        self.fixture(files={"go.mod": "module example.test/synthetic\n", "catalog.go": "package catalog\n",
                            "pom.xml": "<invalid />\n", "src/main/java/Example.java": "public class Example {}\n"})
        with patch.object(proof, "parser", side_effect=RegistryError("GO_GRAPH_DEPENDENCIES_REQUIRED")):
            code, denied = self.export()
        self.assertEqual((code, denied["error"]), (4, "ADVICE_OFFERS_INCOMPLETE"))
        self.assertEqual(denied["fields"], ["go", "GO_GRAPH_DEPENDENCIES_REQUIRED", "java", "UNSUPPORTED_LOCAL_MANIFEST"])
        self.assertFalse((self.root / "packet").exists())

    def test_synthetic_envelope_is_verified_before_checkout_reads(self):
        self.fixture(files={"go.mod": "module example.test/synthetic\n", "catalog.go": "package catalog\n",
                            "pom.xml": "<project><artifactId>sample</artifactId></project>\n",
                            "src/main/java/Example.java": "public class Example {}\n",
                            "oversize.txt": "x" * (advice.MAX_SYNTHETIC_FILE_BYTES + 1)})
        with patch.object(planning, "discover", side_effect=AssertionError("read file outside the synthetic envelope")):
            self.assertEqual(self.export()[1]["error"], "ADVICE_SYNTHETIC_ENVELOPE_EXCEEDED")
        self.assertFalse((self.root / "packet").exists())

    def test_wrong_or_malformed_replies_preserve_raw_without_checkout_reads(self):
        self.require_go()
        self.fixture()
        self.assertEqual(self.export("original")[0], 0)
        other = self.request("original")
        for name, error in (("cross-request", "ADVICE_REQUEST_MISMATCH"),
                            ("fabricated", "ADVICE_OPTION_NOT_OFFERED"), ("support", "ADVICE_SUPPORT_MISMATCH"),
                            ("widened", "INVALID_ADVICE_REPLY"), ("duplicate", "INVALID_ADVICE_REPLY"),
                            ("nan", "INVALID_ADVICE_REPLY"), ("oversize", "ADVICE_REPLY_BUDGET_EXCEEDED"),
                            ("question", "ADVICE_QUESTION_NOT_OFFERED"),
                            ("reason", "ADVICE_REASON_NOT_OFFERED")):
            with self.subTest(name=name):
                code, exported = self.export(name)
                self.assertEqual(code, 0)
                request = self.request(name)
                option, rival = request["options"]
                raw = self.reply(request, "recommend", option=option["handle"], support=option["support"])
                if name == "cross-request":
                    raw["requestId"] = other["requestId"]
                    raw["requestDigest"] = other["requestDigest"]
                elif name == "fabricated":
                    raw["option"] = "option:" + "f" * 64
                elif name == "support":
                    raw["support"] = rival["support"]
                elif name == "widened":
                    raw["paths"] = ["extra"]
                elif name == "duplicate":
                    raw = b'{"outcome":"recommend",' + json.dumps(raw).encode()[1:]
                elif name == "nan":
                    raw = b'{"timeout":NaN,' + json.dumps(raw).encode()[1:]
                elif name == "oversize":
                    raw = b" " * (wire.MAX_REPLY_BYTES + 1)
                elif name == "question":
                    raw = self.reply(request, "clarify", question="inspect_a_path")
                elif name == "reason":
                    raw = self.reply(request, "abstain", reason="PRIVATE_UNCONTROLLED_TEXT")
                expected_raw = raw if isinstance(raw, bytes) else json.dumps(raw).encode()
                with patch.object(planning, "discover", side_effect=AssertionError("read checkout on rejected reply")):
                    code, result = self.incoming(exported, raw, packet=name)
                self.assertEqual((code, result["validation"], result["reason"]), (4, "rejected", error))
                self.assertIsNone(result["advice"])
                raw_file = self.root / name / "reply/raw-reply.bin"
                if name == "oversize":
                    self.assertFalse(raw_file.exists())
                else:
                    self.assertEqual(raw_file.read_bytes(), expected_raw)

    def test_tampered_offer_artifact_is_rejected_before_reply_or_source_reads(self):
        self.require_go()
        self.fixture()
        _, exported = self.export()
        request = self.request()
        request["options"][0]["family"] = "Some other adapter"
        self.write_json(self.root / "packet/request.json", request)
        with patch.object(planning, "discover", side_effect=AssertionError("read rejected checkout")):
            code, denied = self.incoming(exported)
        self.assertEqual((code, denied["error"]), (4, "ADVICE_REQUEST_MISMATCH"))
        self.assertFalse((self.root / "packet/reply").exists())

    def test_stale_snapshot_and_unavailable_parser_reject_bound_reply(self):
        self.require_go()
        self.fixture()
        _, unavailable = self.export("unavailable")
        _, stale = self.export("stale")
        reply = self.reply(self.request("unavailable"), "abstain", reason="insufficient_evidence")
        with patch.object(proof, "parser", side_effect=RegistryError("GO_GRAPH_DEPENDENCIES_REQUIRED")):
            code, denied = self.incoming(unavailable, reply, packet="unavailable")
        self.assertEqual((code, denied["reason"]), (4, "ADVICE_STALE_PLAN"))
        self.assertIn("GO_GRAPH_DEPENDENCIES_REQUIRED", denied["detail"])
        self.commit(self.source, {"fixture-notes.md": "# New commit"})
        reply = self.reply(self.request("stale"), "clarify", question="which_graph_family")
        with patch.object(planning, "qualify_git_lane", side_effect=AssertionError("read a stale manifest")):
            code, denied = self.incoming(stale, reply, packet="stale")
        self.assertEqual((code, denied["reason"]), (4, "ADVICE_STALE_PLAN"))
        self.assertEqual(denied["detail"], ["REVISION_UNAVAILABLE"])

    def test_missing_and_unobservable_reply_leave_deterministic_clarification(self):
        self.require_go()
        self.fixture(objective="unspecified")
        for name, reason in (("missing", "ADVICE_REPLY_MISSING"), ("unobserved", "ADVICE_REPLY_UNOBSERVABLE")):
            _, exported = self.export(name)
            request = self.request(name)
            raw = self.reply(request, "abstain", reason="objective_underdetermined") if name == "unobserved" else None
            with patch.object(planning, "discover", side_effect=AssertionError("read unsupported result scope")):
                code, result = self.incoming(exported, raw, packet=name,
                                             extra=("--unobservable",) if raw is not None else ())
            self.assertEqual((code, result["validation"], result["reason"]), (4, "unavailable", reason))
            self.assertEqual(result["deterministicClarification"]["question"], "which_graph_family")

    def test_clarify_abstain_and_java_recommendation_share_the_same_host_checks(self):
        self.require_go()
        self.fixture(objective="unspecified")
        checked = []
        for outcome in ("recommend", "clarify", "abstain"):
            with self.subTest(outcome=outcome):
                code, exported = self.export(outcome)
                self.assertEqual(code, 0)
                request = self.request(outcome)
                option = next(item for item in request["options"] if item["family"] == "Maven/Spring")
                values = {"recommend": {"option": option["handle"], "support": option["support"]},
                          "clarify": {"question": "which_graph_family"},
                          "abstain": {"reason": "objective_underdetermined"}}
                raw = self.reply(request, outcome, **values[outcome])
                with patch.object(planning, "qualify_git_lane", wraps=planning.qualify_git_lane) as preflight:
                    code, result = self.incoming(exported, raw, packet=outcome)
                self.assertEqual((code, result["validation"], result["advice"]["outcome"]), (0, "validated", outcome))
                checked.append([(call.args[1], call.args[2]) for call in preflight.call_args_list])
        self.assertEqual(len(checked[0]), 2)
        self.assertEqual(checked, [checked[0]] * 3)


if __name__ == "__main__":
    unittest.main()
