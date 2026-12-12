"""Normal local intake, immutable plans and artifact-only reader controls."""

from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from kge_v5.__main__ import main
from kge_v5.graph.compiler import canonical_json
from kge_v5.local_go.bundle import _id
from kge_v5.local_intake import planning
from kge_v5.sources.registry import RegistryError
from test_local_java_graph import controller, location, pom


class LocalIntakeFixture:
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def invoke(self, *args):
        output, errors = StringIO(), StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            code = main(["repo-graph", *map(str, args), "--json"])
        return code, json.loads(output.getvalue() or errors.getvalue())

    def intake(self, source, name, *args):
        return self.invoke("build", "--input", source, "--output", self.root / name, *args)

    def git(self, root, *args):
        return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True).stdout

    def checkout(self, files):
        root = self.root / "checkout"
        root.mkdir()
        self.git(root, "init", "-q")
        self.commit(root, files)
        return root

    def commit(self, root, files):
        for name, content in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.encode())
        self.git(root, "add", ".")
        self.git(root, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "-qm", "Fixture")


class AutomaticLocalIntakeTests(LocalIntakeFixture, unittest.TestCase):
    def test_markdown_plan_replay_offsets_and_source_absent_reader(self):
        source = self.root / "notes.md"
        raw = ("\ufeff# Cited title\r\n\r\n## Straße\r\n\r\n~~~md\r\n# False heading\r\n~~~\r\n\r\n"
               "Setext title\r\n------------\r\n\r\n# Last line").encode()
        source.write_bytes(raw)
        code, ready = self.intake(source, "planned", "--plan-only", "--objective", "Keep only the last heading")
        self.assertEqual((code, ready["status"]), (0, "plan-ready"))
        saved = self.root / "planned/plan.json"
        self.assertFalse((self.root / "planned/graph.json").exists())
        original = saved.read_bytes()
        code, result = self.intake(source, "replayed", "--plan", saved, "--plan-id", ready["planId"])
        self.assertEqual((code, result["status"]), (0, "completed"))
        self.assertEqual((self.root / "replayed/plan.json").read_bytes(), original)
        code, automatic = self.intake(source, "automatic")
        self.assertEqual((code, automatic["revision"]), (0, result["revision"]))
        base = self.root / "replayed"
        graph = json.loads((base / "graph.json").read_bytes())
        sections = {node["name"]: graph["citations"][node["citations"][0]]
                    for node in graph["nodes"].values() if node["kind"] == "Section"}
        expected = {"Cited title": (1, 1, b"\xef\xbb\xbf# Cited title\r\n"),
                    "Straße": (3, 3, "## Straße\r\n".encode()),
                    "Setext title": (9, 10, b"Setext title\r\n------------\r\n"),
                    "Last line": (12, 12, b"# Last line")}
        self.assertEqual(sections.keys(), expected.keys())
        for title, (first, last, extent) in expected.items():
            loc = sections[title]
            self.assertEqual((loc["startLine"], loc["endLine"]), (first, last))
            self.assertEqual(raw[loc["startByte"]:loc["endByte"]], extent)
            self.assertEqual(loc["sha256"], sha256(extent).hexdigest())
        self.assertEqual(result["coverage"]["omissions"]["fenced_blocks"], 1)
        self.assertNotIn("False heading", (base / "viewer.html").read_text(encoding="utf-8"))
        source.rename(self.root / "withheld.md")
        with patch.object(subprocess, "run", side_effect=AssertionError("artifact reader used a subprocess")):
            code, read = self.invoke("read-document", base, "--revision", result["revision"])
        self.assertEqual((code, read), (0, graph))
        section = next(node for node in graph["nodes"].values() if node["name"] == "Straße")
        code, read = self.invoke("read-document", base, "--revision", result["revision"], "--node", section["id"])
        self.assertEqual((code, read["outcome"]), (0, "matched"))
        self.assertEqual(len(read["edges"]), 1)
        self.assertEqual(self.invoke("read-document", base, "--revision", "rev:stale")[1]["error"], "REVISION_MISMATCH")
        graph["citations"][section["citations"][0]]["sha256"] = "0" * 64
        (base / "graph.json").write_bytes((canonical_json(graph) + "\n").encode())
        self.assertEqual(self.invoke("read-document", base, "--revision", result["revision"])[1]["error"],
                         "INVALID_LOCAL_MARKDOWN_GRAPH")

    def test_saved_plan_rejects_stale_content_altered_plan_and_other_scope(self):
        source = self.root / "notes.md"
        source.write_bytes(b"# Original\n")
        _, ready = self.intake(source, "plan", "--plan-only")
        saved = self.root / "plan/plan.json"
        source.write_bytes(b"# Changed\n")
        result = self.intake(source, "stale", "--plan", saved, "--plan-id", ready["planId"])
        self.assertEqual((result[0], result[1]["status"]), (4, "stale"))
        self.assertFalse((self.root / "stale/graph.json").exists())
        other = self.root / "other.md"
        other.write_bytes(b"# Outside binding\n")
        with patch.object(planning, "discover", side_effect=AssertionError("compared source contents")):
            result = self.intake(other, "outside", "--plan", saved, "--plan-id", ready["planId"])
        self.assertEqual((result[0], result[1]["error"]), (4, "LOCAL_PLAN_SOURCE_MISMATCH"))
        altered = json.loads(saved.read_bytes())
        altered["limits"]["headings"] = 99_999
        altered["planId"] = _id("plan", {key: value for key, value in altered.items() if key != "planId"})
        saved.write_bytes((canonical_json(altered) + "\n").encode())
        result = self.intake(source, "altered", "--plan", saved, "--plan-id", ready["planId"])
        self.assertEqual((result[0], result[1]["error"]), (4, "INVALID_LOCAL_PLAN"))
        self.assertFalse((self.root / "altered").exists())

    def test_saved_document_cannot_expand_into_a_checkout_or_traverse_parent(self):
        source = self.root / "notes.md"
        source.write_bytes(b"# Original\n")
        _, ready = self.intake(source, "plan", "--plan-only")
        source.rename(self.root / "moved.md")
        source.mkdir()
        with patch.object(planning, "_git_plan", side_effect=AssertionError("expanded the saved scope")):
            code, stale = self.intake(source, "stale-kind", "--plan", self.root / "plan/plan.json",
                                      "--plan-id", ready["planId"])
        self.assertEqual((code, stale["status"], stale["reason"]), (4, "stale", "LOCAL_INPUT_CHANGED"))
        self.assertFalse((self.root / "stale-kind/graph.json").exists())
        with patch.object(planning, "_read_file", side_effect=AssertionError("opened outside the allowed path")):
            code, denied = self.intake(source / ".." / "moved.md", "unsafe")
        self.assertEqual((code, denied["error"]), (4, "UNSAFE_PATH"))

    def test_docx_pdf_decline_before_open_and_oversize_markdown(self):
        for suffix in ("docx", "PDF"):
            source = self.root / ("placeholder." + suffix)
            source.write_bytes(b"Placeholder data")
            with patch.object(planning, "_read_file", side_effect=AssertionError("opened unsupported body")):
                code, result = self.intake(source, suffix)
            self.assertEqual((code, result["status"], result["reason"]),
                             (4, "unsupported", "UNSUPPORTED_LOCAL_DOCUMENT_FORMAT"))
            self.assertFalse((self.root / suffix / "graph.json").exists())
        source = self.root / "oversize.md"
        source.write_bytes(b"x" * 5)
        real_open = planning.os.open

        def guard(path, *args, **kwargs):
            self.assertNotEqual(path, source, "opened oversized body")
            return real_open(path, *args, **kwargs)

        with patch.object(planning, "MAX_DOCUMENT_BYTES", 4), patch.object(planning.os, "open", guard):
            code, result = self.intake(source, "oversize")
        self.assertEqual((code, result["reason"]), (4, "LOCAL_DOCUMENT_BUDGET_EXCEEDED"))

    def test_auto_java_matches_explicit_and_revalidates_clean_scope(self):
        root = self.checkout({"pom.xml": pom("parent", "first"), "first/pom.xml": pom("first"),
                              location("first"): controller("first", "primary"), "note.txt": "recorded"})
        _, planned = self.intake(root, "plan", "--plan-only")
        pin = self.git(root, "rev-parse", "HEAD").decode().strip()
        self.assertEqual(planned["source"]["commit"], pin)
        self.assertEqual(planned["discovery"]["trackedEntries"], 4)
        code, result = self.intake(root, "auto", "--plan", self.root / "plan/plan.json", "--plan-id", planned["planId"])
        self.assertEqual((code, result["adapter"]["id"]), (0, "java"))
        code, legacy = self.invoke("build", "--checkout", root, "--language", "java", "--commit", pin,
                                   "--output", self.root / "explicit")
        self.assertEqual((code, legacy["revision"]), (0, result["revision"]))
        for name in ("graph.json", "summary.json", "viewer.html"):
            self.assertEqual((self.root / "auto" / name).read_bytes(), (self.root / "explicit" / name).read_bytes())
        outputs = self.invoke("build", "--input", root, "--output", root / "inside")
        self.assertEqual(outputs[1]["error"], "OUTPUT_WITHIN_SOURCE")
        self.assertFalse((root / "inside").exists())
        self.git(root, "update-index", "--assume-unchanged", "note.txt")
        (root / "note.txt").write_text("changed", encoding="utf-8")
        code, stale = self.intake(root, "stale", "--plan", self.root / "plan/plan.json", "--plan-id", planned["planId"])
        self.assertEqual((code, stale["status"], stale["reason"]), (4, "stale", "UNSUPPORTED_CHECKOUT_INDEX"))
        self.assertFalse((self.root / "stale/graph.json").exists())
        self.git(root, "update-index", "--no-assume-unchanged", "note.txt")
        self.assertEqual(self.intake(root, "dirty")[1]["error"], "DIRTY_CHECKOUT")
        self.commit(root, {"note.txt": "new committed source"})
        code, stale = self.intake(root, "advanced", "--plan", self.root / "plan/plan.json",
                                  "--plan-id", planned["planId"])
        self.assertEqual((code, stale["status"], stale["reason"]), (4, "stale", "REVISION_UNAVAILABLE"))
        self.assertFalse((self.root / "advanced/graph.json").exists())

    def test_mixed_checkout_ambiguity_never_opens_a_manifest_or_chooses_by_objective(self):
        root = self.checkout({"go.mod": "module example.test/mixed\n", "catalog.go": "package mixed\n",
                              "pom.xml": pom("parent", "first"), location("first"): controller("first", "primary")})
        with patch.object(planning.source, "_blob", side_effect=AssertionError("read ambiguous repository body")):
            code, result = self.intake(root, "ambiguous", "--objective", "Prefer Java")
        self.assertEqual((code, result["status"]), (4, "ambiguous"))
        self.assertEqual(result["discovery"]["candidates"], ["go", "java"])
        self.assertIsNone(result["adapter"])
        self.assertFalse((self.root / "ambiguous/graph.json").exists())

    def test_ordinary_go_and_no_fallback_when_dependency_unavailable(self):
        from kge_v5.local_go import proof

        root = self.checkout({"go.mod": "module example.test/catalog\n\ngo 1.24\n",
                              "catalog.go": "package catalog\nfunc Read() { Record() }\nfunc Record() {}\n"})
        with patch.object(proof, "parser", side_effect=RegistryError("GO_GRAPH_DEPENDENCIES_REQUIRED")):
            code, denied = self.intake(root, "unavailable")
        self.assertEqual((code, denied["reason"]), (4, "GO_GRAPH_DEPENDENCIES_REQUIRED"))
        try:
            proof.parser()
        except RegistryError as error:
            self.skipTest(error.code)
        code, result = self.intake(root, "go")
        self.assertEqual((code, result["adapter"]["id"]), (0, "go"))
        bundle = json.loads((self.root / "go/bundle.json").read_bytes())
        self.assertEqual({edge["type"] for edge in bundle["edges"]}, {"DECLARES", "CALLS"})
        self.assertEqual(result["coverage"]["trackedEntries"], 2)


if __name__ == "__main__":
    unittest.main()
