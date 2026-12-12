"""Exact, local Markdown attachment and read-only overlay controls."""

from copy import deepcopy
from hashlib import sha256
import json
import subprocess
import unittest
from unittest.mock import patch

from kge_v5.graph.compiler import canonical_json
from kge_v5.local_go.bundle import _id
from kge_v5.local_intake import attachment
from test_local_intake import LocalIntakeFixture
from test_local_java_graph import pom


class LocalAttachmentTests(LocalIntakeFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.checkout({"pom.xml": pom("root", "one", "two"), "one/pom.xml": pom("same-name"),
                       "two/pom.xml": pom("same-name")})
        self.base = self.root / "base"
        commit = self.git(self.root / "checkout", "rev-parse", "HEAD").decode().strip()
        code, result = self.invoke("build", "--checkout", self.root / "checkout", "--language", "java",
                                   "--commit", commit, "--output", self.base)
        self.assertEqual(code, 0, result)
        self.revision = result["revision"]
        self.graph = json.loads((self.base / "graph.json").read_bytes())
        self.target = next(node for node in self.graph["nodes"].values() if node["key"] == ["one"])["id"]
        self.other = next(node for node in self.graph["nodes"].values() if node["key"] == ["two"])["id"]
        self.markdown = self.root / "runbook.md"
        self.raw = ("# Fixture\r\n\r\n## Review\r\n\r\n" +
                    "Observe Straße and preserve the <b>literal</b>.\r\n" +
                    "Keep [this link](https://example.invalid/synthetic) as text.\r\n\r\n" +
                    "## Later\r\n\r\nUnselected notes.\r\n").encode()
        self.markdown.write_bytes(self.raw)

    def inspect(self, *, lines="5:6", target=None, output="inspection", revision=None):
        return self.invoke("inspect-attachment", "--base", self.base, "--revision", revision or self.revision,
                           "--target", target or self.target, "--document", self.markdown, "--relation", "RELATED_TO",
                           "--lines", lines, "--output", self.root / output)

    def confirm(self, plan, output="overlay", *, path=None, markdown=None):
        return self.invoke("confirm-attachment", "--base", self.base, "--document", markdown or self.markdown,
                           "--plan", path or self.root / "inspection/plan.json", "--plan-id", plan["planId"],
                           "--output", self.root / output)

    def traverse(self, root, seed, revision, direction, relation):
        return self.invoke("traverse-attachment", root, seed, "--revision", revision,
                           "--direction", direction, "--relation", relation)

    @staticmethod
    def save(path, value):
        path.write_bytes((canonical_json(value) + "\n").encode())

    def test_exact_cited_overlay_and_idempotence_with_inputs_unavailable(self):
        before = {path.name: path.read_bytes() for path in self.base.iterdir()}
        code, plan = self.inspect()
        self.assertEqual((code, plan["status"]), (0, "inspected"))
        self.assertEqual(plan["target"]["node"], self.graph["nodes"][self.target])
        self.assertEqual(len(plan["target"]["citations"]), 2)
        for cite in plan["target"]["citations"]:
            self.assertEqual(cite, self.graph["citations"][cite["id"]])
        passage = plan["passage"]
        cite = passage["citation"]
        self.assertEqual((cite["startLine"], cite["endLine"]), (5, 6))
        exact = self.raw[cite["startByte"]:cite["endByte"]]
        self.assertEqual(exact, passage["text"].encode())
        self.assertEqual(sha256(exact).hexdigest(), cite["sha256"])
        code, result = self.confirm(plan)
        self.assertEqual(code, 0, result)
        self.assertEqual(self.confirm(plan)[1]["error"], "OUTPUT_NOT_EMPTY")
        code, repeated = self.confirm(plan, "repeated")
        self.assertEqual((code, repeated), (0, result))
        root = self.root / "overlay"
        for item in root.iterdir():
            self.assertEqual(item.read_bytes(), (self.root / "repeated" / item.name).read_bytes())
        self.assertEqual((root / "base.json").read_bytes(), before["graph.json"])
        self.assertEqual({path.name: path.read_bytes() for path in self.base.iterdir()}, before)
        code, _ = self.intake(self.markdown, "standalone-md")
        self.assertEqual(code, 0)
        self.assertEqual((root / "document.json").read_bytes(),
                         (self.root / "standalone-md/graph.json").read_bytes())
        self.markdown.rename(self.root / "hidden.md")
        self.base.rename(self.root / "hidden-base")
        (self.root / "checkout").rename(self.root / "hidden-checkout")
        revision, attached = result["revision"], result["attachment"]
        doc = attached["target"]
        self.assertEqual(attached["provenance"]["kind"], "user_supplied")
        with patch.object(subprocess, "run", side_effect=AssertionError("overlay read tried Git")):
            outgoing = self.traverse(root, self.target, revision, "outgoing", "RELATED_TO")[1]
            incoming = self.traverse(root, doc, revision, "incoming", "RELATED_TO")[1]
            sections = self.traverse(root, doc, revision, "outgoing", "HAS_SECTION")[1]
            section = self.traverse(root, passage["sectionId"], revision, "incoming", "HAS_SECTION")[1]
            base_result = self.traverse(root, self.target, revision, "incoming", "DECLARES_MODULE")[1]
        self.assertEqual(outgoing["edges"], incoming["edges"])
        self.assertEqual(outgoing["edges"], [attached])
        self.assertEqual(outgoing["citations"], incoming["citations"])
        self.assertIsNone(incoming["passage"])
        self.assertEqual(sections["passage"], passage)
        self.assertEqual(section["passage"], passage)
        self.assertTrue(all(edge["source"] == doc for edge in sections["edges"] + section["edges"]))
        self.assertIn(section["edges"][0], sections["edges"])
        self.assertEqual(base_result["edges"], [plan["target"]["declaration"]])

    def test_wrong_target_changed_document_and_edited_plan_are_denied(self):
        self.assertEqual(self.inspect(target="same-name")[1]["error"], "EXACT_ATTACHMENT_TARGET_REQUIRED")
        self.assertEqual(self.inspect(target="node:" + "0" * 64)[1]["error"], "ATTACHMENT_MODULE_NOT_FOUND")
        self.assertEqual(self.inspect(revision="rev:" + "0" * 64)[1]["error"], "REVISION_MISMATCH")
        code, plan = self.inspect()
        self.assertEqual(code, 0, plan)
        altered = deepcopy(plan)
        altered["target"]["node"] = self.graph["nodes"][self.other]
        altered["planId"] = _id("attachment-plan", {key: value for key, value in altered.items() if key != "planId"})
        path = self.root / "changed.json"
        self.save(path, altered)
        with patch.object(attachment, "_inspect", side_effect=AssertionError("opened changed input")):
            self.assertEqual(self.confirm(plan, path=path)[1]["error"], "INVALID_ATTACHMENT_PLAN")
            self.assertEqual(self.confirm(plan, markdown=self.root / "different.md")[1]["error"],
                             "INVALID_ATTACHMENT_PLAN")
        self.markdown.write_bytes(self.raw.replace(b"Observe", b"Replace"))
        self.assertEqual(self.confirm(plan)[1]["error"], "STALE_ATTACHMENT_PLAN")
        self.assertFalse((self.root / "overlay").exists())

    def test_missing_and_tampered_attachment_evidence_fail_closed(self):
        _, plan = self.inspect()
        code, result = self.confirm(plan)
        self.assertEqual(code, 0, result)
        root = self.root / "overlay"
        overlay_path = root / "overlay.json"
        original = json.loads(overlay_path.read_bytes())
        removed = deepcopy(original)
        removed["attachment"]["targetEvidenceIds"] = []
        self_rehashed = deepcopy(original)
        self_rehashed["passage"]["text"] = self_rehashed["passage"]["text"].replace("Observe", "Replace")
        for changed in (removed, self_rehashed):
            changed["revision"] = _id("rev", {key: value for key, value in changed.items() if key != "revision"})
            self.save(overlay_path, changed)
            read = self.traverse(root, self.target, changed["revision"], "outgoing", "RELATED_TO")[1]
            self.assertEqual(read["error"], "INVALID_ATTACHMENT_OVERLAY")
        self.save(overlay_path, original)
        (root / "document.json").unlink()
        self.assertEqual(self.traverse(root, self.target, result["revision"], "outgoing", "RELATED_TO")[1]["error"],
                         "SOURCE_NOT_FOUND")
        broken = deepcopy(self.graph)
        first = plan["target"]["citations"][0]["id"]
        del broken["citations"][first]
        self.save(self.base / "graph.json", broken)
        self.assertEqual(self.confirm(plan, "invalid-base")[1]["error"], "INVALID_JAVA_GRAPH")
        self.assertFalse((self.root / "invalid-base").exists())

    def test_only_a_complete_supported_section_paragraph_is_eligible(self):
        self.assertEqual(self.inspect(lines="5:5")[1]["error"], "ATTACHMENT_COMPLETE_PARAGRAPH_REQUIRED")
        self.assertEqual(self.inspect(lines="3:3")[1]["error"], "ATTACHMENT_PASSAGE_NOT_PLAIN_SECTION_TEXT")
        self.markdown.write_bytes(b"# Known\n\n~~~md\n# Pretend\n\nFenced example\n~~~\n\nText after fence\n")
        self.assertEqual(self.inspect(lines="6:6")[1]["error"], "ATTACHMENT_PASSAGE_NOT_PLAIN_SECTION_TEXT")
        code, plan = self.inspect(lines="9:9")
        self.assertEqual(code, 0, plan)
        self.assertEqual(plan["passage"]["text"], "Text after fence\n")
        self.markdown.write_bytes(b"# Known\n\n## Unknown <!-- omitted -->\n\nCannot attribute this paragraph.\n")
        self.assertEqual(self.inspect(lines="5:5", output="unattributed")[1]["error"],
                         "ATTACHMENT_PASSAGE_NOT_PLAIN_SECTION_TEXT")
        self.markdown.write_bytes(b"# Known\n\n" + b"a" * (attachment.MAX_PASSAGE_BYTES + 1))
        self.assertEqual(self.inspect(lines="3:3", output="oversize")[1]["error"], "ATTACHMENT_PASSAGE_BUDGET_EXCEEDED")


if __name__ == "__main__":
    unittest.main()
