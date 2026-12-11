"""Verified reader and recorded Ollama transport controls. No inference is used."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from kge_v5.execution import ModelProviderError
from kge_v5.graph.compiler import canonical_json
from kge_v5.graph.query import TraversalBudget
from kge_v5.local_go import answer, bundle, reader, reader_explanation as explanation
from test_local_go_answer import fixture


LOOPBACK = "http://127.0.0.1:11434"
HEADROOM = {"ramFreeMiB": 2300, "vramFreeMiB": 7000}


class VerifiedReaderTests(unittest.TestCase):
    def setUp(self):
        self.document = fixture()
        self.revision = bundle.revision(self.document)
        self.result = answer.project(self.document, self.revision, "callers", seed="sym:Store",
                                     file="sample/fixture.go")

    def test_ordinary_cli_exports_ordered_path_without_model(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            artifact, output = root / "graph.json", root / "read"
            artifact.write_text(canonical_json(self.document), encoding="utf-8")
            command = [sys.executable, "-B", "-m", "kge_v5", "go-graph", "read", str(artifact),
                       "--revision", self.revision, "--output", str(output), "path", "sym:Store", "sym:Intake",
                       "--direction", "incoming"]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["explanationStatus"], "omitted")
            expected = answer.project(self.document, self.revision, "path", seed="sym:Store", target="sym:Intake",
                                      direction="incoming")
            self.assertEqual(json.loads((output / "canonical.json").read_bytes()), expected)
            html = (output / "reader.html").read_text(encoding="utf-8")
            self.assertIn("Intake → Relay → Store", html)
            self.assertIn("sample/fixture.go:6", html)
            self.assertIn(self.revision, html)
            self.assertIn("Search direction</dt><dd>incoming", html)
            self.assertNotIn("<script", html)
            self.assertEqual({path.name for path in output.iterdir()}, {"reader.html", "canonical.json", "explanation.json"})

    def test_status_only_incomplete_and_ambiguous_do_not_dispatch(self):
        statuses = (
            (answer.project(self.document, self.revision, "runtime"), "Runtime behavior unknown"),
            (answer.project(self.document, self.revision, "callers", seed="sym:Detached"), "No match in this graph"),
            (answer.project(self.document, self.revision, "callers", seed="sym:Store", budget=TraversalBudget(edges=1)),
             "Query incomplete"),
            (answer.project(self.document, self.revision, "callers", seed="sym:Unknown"), "scope is unavailable"),
            (answer.project(self.document, self.revision, "path", seed="sym:Intake", target="sym:Store"),
             "Verified static result"),
        )
        for result, message in statuses:
            with (self.subTest(message=message), TemporaryDirectory() as scratch,
                  patch.object(explanation.OllamaProvider, "_request") as transport):
                output = Path(scratch)
                reader.export(result, output, ollama_url=LOOPBACK, retain_model_evidence=True, public_labels=True,
                              labels={"sym:Store": "Store"})
                transport.assert_not_called()
                check = json.loads((output / "explanation.json").read_bytes())
                self.assertEqual(check["status"], "withheld")
                self.assertFalse(check["providerRequestAttempted"])
                self.assertIn(message, (output / "reader.html").read_text(encoding="utf8"))
                self.assertFalse((output / "raw-model.txt").exists())

    def _recorded_run(self, adjust=lambda reply, packet: None, *, raw_transform=None, cloud_disabled=True, retain=True,
                      headroom=None, timeout=False, url=LOOPBACK, digest=explanation.MODEL_DIGEST, context=8192,
                      input_tokens=420, public_labels=True, labels=None):
        calls = []
        captured = {}
        with TemporaryDirectory() as scratch:
            directory = Path(scratch)

            def respond(path, deadline, payload=None, **kwargs):
                calls.append(path)
                if path == "/api/status":
                    return {"cloud": {"disabled": cloud_disabled}}
                if path == "/api/version":
                    return {"version": explanation.DAEMON}
                if path == "/api/tags":
                    return {"models": [{"model": explanation.MODEL, "digest": digest}]}
                if path == "/api/ps":
                    return {"models": [{"model": explanation.MODEL, "digest": explanation.MODEL_DIGEST,
                                        "context_length": context, "size": 100, "size_vram": 85}]}
                self.assertEqual(path, "/api/generate")
                self.assertTrue((directory / "canonical.json").is_file())
                self.assertIn("Verified static result", (directory / "reader.html").read_text(encoding="utf8"))
                if timeout:
                    raise ModelProviderError("MODEL_TIMEOUT")
                packet = json.loads(payload["prompt"].split("<|start_header_id|>user<|end_header_id|>\n\n")[1]
                                    .split("<|eot_id|>")[0])
                claim = packet["claims"][0]
                reply = {"resultId": packet["resultId"], "requestId": packet["requestId"], "status": "explain",
                         "sentences": [{"claimId": claim["claimId"], "sentence": claim["sentences"][1],
                                        "supports": claim["supports"][:]}]}
                adjust(reply, packet)
                raw = "  " + json.dumps(reply) + "\n"
                if raw_transform is not None:
                    raw = raw_transform(raw)
                captured.update(raw=raw, request=payload)
                return {"model": explanation.MODEL, "done": True, "done_reason": "stop",
                        "response": raw, "prompt_eval_count": input_tokens, "eval_count": 50}

            with (patch.object(explanation.OllamaProvider, "_request", side_effect=respond),
                  patch.object(explanation, "_headroom", return_value=HEADROOM if headroom is None else headroom),
                  patch.object(explanation, "_free_ram", return_value=HEADROOM["ramFreeMiB"])):
                reader.export(self.result, directory, ollama_url=url, retain_model_evidence=retain,
                              public_labels=public_labels, labels=labels or {"sym:Store": "Store"})
            checks = {path.name: path.read_bytes() for path in directory.iterdir()}
        self.assertEqual(checks["canonical.json"], (canonical_json(self.result) + "\n").encode())
        return json.loads(checks["explanation.json"]), checks, calls, captured

    def test_model_sentence_joins_exact_call_sites_and_preserves_raw_text(self):
        result, files, calls, captured = self._recorded_run()
        self.assertEqual(calls, ["/api/status", "/api/version", "/api/tags", "/api/generate", "/api/ps"])
        self.assertEqual(result["status"], "validated")
        sentence, = result["sentences"]
        self.assertEqual([(item["edgeId"], item["citationId"]) for item in sentence["supports"]],
                         [("edge:call-6", "ev:call-6"), ("edge:call-7", "ev:call-7")])
        self.assertEqual(files["raw-model.txt"], captured["raw"].encode())
        self.assertEqual(result["rawResponseSha256"], sha256(files["raw-model.txt"]).hexdigest())
        self.assertEqual(result["requestSha256"], sha256(files["model-request.json"]).hexdigest())
        request = json.loads(files["model-request.json"])
        self.assertTrue(request["raw"])
        self.assertIs(request["truncate"], False)
        self.assertIs(request["shift"], False)
        self.assertEqual(request["options"], explanation.OPTIONS)
        self.assertTrue(request["prompt"].startswith("<|begin_of_text|><|start_header_id|>system<|end_header_id|>"))
        self.assertTrue(request["prompt"].endswith("<|start_header_id|>assistant<|end_header_id|>\n\n"))
        self.assertEqual(result["promptTokenUpperBound"], len(request["prompt"].encode("ascii")) + 2)
        self.assertNotIn("sample/fixture.go", request["prompt"])
        self.assertNotIn("sym:Relay", request["prompt"])
        self.assertNotIn("ev:call-7", request["prompt"])
        self.assertIn("Relay", request["prompt"])
        self.assertIn("Store", request["prompt"])
        panel = files["reader.html"].split(b"Optional explanation")[1]
        self.assertIn(b"sample/fixture.go:6", panel)
        self.assertIn(b"sample/fixture.go:7", panel)
        self.assertIn(b"2 distinct recorded call sites from Relay to Store", panel)
        self.assertNotIn(files["raw-model.txt"], files["reader.html"])

    def test_path_explanation_checks_adjacency_and_both_citations(self):
        graph = fixture()
        graph["edges"] = [row for row in graph["edges"] if row["id"] not in ("edge:call-3", "edge:call-7")]
        graph["evidence"] = [row for row in graph["evidence"] if row["id"] not in ("ev:call-3", "ev:call-7")]
        self.result = answer.project(graph, bundle.revision(graph), "path", seed="sym:Intake", target="sym:Store")
        result, files, _, _ = self._recorded_run()
        sentence, = result["sentences"]
        self.assertEqual([item["edgeId"] for item in sentence["supports"]], ["edge:call-2", "edge:call-6"])
        panel = files["reader.html"].split(b"Optional explanation")[1]
        self.assertIn(b"The path links Intake to Store through two calls that meet at Relay.", panel)
        self.assertIn(b"sample/fixture.go:2", panel)
        self.assertIn(b"sample/fixture.go:6", panel)
        denied, files, _, _ = self._recorded_run(
            lambda reply, packet: reply["sentences"][0].update(sentence="The path links Intake directly to Store."))
        self.assertEqual(denied["status"], "withheld")
        self.assertNotIn(b"directly to Store", files["reader.html"])

    def test_model_organization_and_wording_reach_the_view_in_reply_order(self):
        def organize(reply, packet):
            reply["sentences"] = [{"claimId": claim["claimId"], "sentence": claim["sentences"][0],
                                   "supports": claim["supports"][:]} for claim in reversed(packet["claims"])]

        result, files, _, _ = self._recorded_run(organize)
        self.assertEqual(result["status"], "validated")
        self.assertEqual([item["claimId"] for item in result["sentences"]], ["k2", "k1"])
        panel = files["reader.html"].split(b"Optional explanation")[1]
        self.assertLess(panel.index(b"Spur appears in this file"), panel.index(b"Relay appears in this file"))
        self.assertNotIn(b"2 distinct recorded call sites", panel)

    def test_maximum_offer_bound_and_distinct_request_binding(self):
        claims = {f"k{index}": {"sentences": [f"Caller{index} calls Target.", f"Target has a call from Caller{index}."],
                               "supports": [f"s{index}"], "rows": ()}
                  for index in range(1, explanation.MAX_CHOICES + 1)}
        envelope, request, bound, wire = explanation._envelope(self.result, claims)
        _, other, _, _ = explanation._envelope(self.result, claims)
        self.assertNotEqual(request, other)
        self.assertEqual(bound, len(envelope["prompt"].encode("ascii")) + 2)
        self.assertLessEqual(bound + explanation.OPTIONS["num_predict"], explanation.OPTIONS["num_ctx"])
        self.assertLessEqual(len(wire), explanation.MAX_WIRE_BYTES)
        reply = {"resultId": reader.identity(self.result), "requestId": request, "status": "explain",
                 "sentences": [{"claimId": "k24", "sentence": "Caller24 calls Target.", "supports": ["s24"]}]}
        checked, = explanation._validate(json.dumps(reply), reader.identity(self.result), request, claims)
        self.assertEqual(checked["claimId"], "k24")
        with self.assertRaisesRegex(ModelProviderError, "READER_EXPLANATION_MISMATCH"):
            explanation._validate(json.dumps(reply), reader.identity(self.result), other, claims)
        long_claims = {key: {**claim, "sentences": ["A" * 300, "B" * 300]} for key, claim in claims.items()}
        with self.assertRaisesRegex(ModelProviderError, "READER_EXPLANATION_BUDGET"):
            explanation._envelope(self.result, long_claims)

    def test_untrusted_graph_text_is_inert_in_offline_view(self):
        self.result["callers"][0]["caller"]["name"] = "<script>abc</script>"
        html = reader.render(self.result)
        self.assertIn("&lt;script&gt;abc&lt;/script&gt;", html)
        self.assertNotIn("<script>", html)
        self.assertIn("default-src 'none'", html)

    def test_invalid_choice_and_swapped_binding_leave_only_canonical_facts(self):
        for adjust in (
            lambda reply, packet: reply.update(status="select", focus="s2") or reply.pop("sentences"),
            lambda reply, packet: reply.update(requestId="stale"),
            lambda reply, packet: reply.update(resultId="swapped"),
            lambda reply, packet: reply.update(sentences=[]),
            lambda reply, packet: reply["sentences"][0].update(claimId="nonexistent"),
            lambda reply, packet: reply["sentences"][0].update(supports=["s1"]),
            lambda reply, packet: reply["sentences"][0]["supports"].reverse(),
            lambda reply, packet: reply["sentences"][0].update(supports=packet["claims"][1]["supports"]),
            lambda reply, packet: reply["sentences"][0].update(sentence=packet["claims"][1]["sentences"][0]),
            lambda reply, packet: reply["sentences"][0].update(sentence="Store calls Relay [1]."),
            lambda reply, packet: reply["sentences"][0].update(sentence=reply["sentences"][0]["sentence"] + " [1]"),
            lambda reply, packet: reply["sentences"].append({"claimId": "k2", "sentence": "Store runs in production.",
                                                              "supports": ["s3"]}),
        ):
            result, files, calls, _ = self._recorded_run(adjust)
            self.assertEqual(result["status"], "withheld")
            self.assertEqual(calls.count("/api/generate"), 1)
            self.assertIn(b"Explanation withheld", files["reader.html"])
            self.assertNotIn(b"Local model explanation", files["reader.html"])
            self.assertIn("raw-model.txt", files)

    def test_abstention_and_local_transport_failures_preserve_view(self):
        abstained, files, _, _ = self._recorded_run(
            lambda reply, packet: reply.update(status="abstain", sentences=[]), retain=False)
        self.assertEqual(abstained["status"], "abstained")
        self.assertIn(b"The local model abstained", files["reader.html"])
        self.assertNotIn("raw-model.txt", files)
        self.assertNotIn("model-request.json", files)
        for options in (
            {"cloud_disabled": False}, {"digest": "1" * 64},
            {"headroom": {"ramFreeMiB": 1599, "vramFreeMiB": 7000}}, {"url": "http://example.test:11434"},
        ):
            result, files, calls, _ = self._recorded_run(**options)
            self.assertEqual(result["status"], "unavailable")
            self.assertNotIn("/api/generate", calls)
            self.assertIn(b"Verified static result", files["reader.html"])
        for options in ({"timeout": True}, {"context": 4096}, {"input_tokens": 7000}):
            result, files, calls, _ = self._recorded_run(**options)
            self.assertEqual(result["status"], "unavailable")
            self.assertEqual(calls.count("/api/generate"), 1)
            self.assertIn(b"Verified static result", files["reader.html"])
            self.assertNotIn(b"Local model explanation", files["reader.html"])

    def test_public_label_approval_and_shape_are_checked_before_transport(self):
        for settings in ({"public_labels": False}, {"labels": {"sym:Store": "<|start_header_id|>"}},
                         {"labels": {"sym:Store": "Relay"}}):
            result, files, calls, _ = self._recorded_run(**settings)
            self.assertEqual(result["status"], "withheld")
            self.assertFalse(calls)
            self.assertIn(b"Verified static result", files["reader.html"])


if __name__ == "__main__":
    unittest.main()
