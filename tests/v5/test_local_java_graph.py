"""Pinned standalone Java intake, authority and artifact-only traversal controls."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from kge_v5.__main__ import Parser
from kge_v5.entrypoints.cli import repo_graph
from kge_v5.graph.compiler import canonical_json
from kge_v5.local_go import source
from kge_v5.local_go.bundle import _id
from kge_v5.local_java import build_service, graph
from kge_v5.sources.registry import RegistryError


def pom(artifact, *children):
    modules = "".join(f"<module>{child}</module>" for child in children)
    return f"<project><artifactId>{artifact}</artifactId><modules>{modules}</modules></project>\n"


def controller(owner, handler, route='"/chosen"'):
    return f"""package fixture.{owner};
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;
@RestController
public class Sample {{
    @GetMapping({route})
    public String {handler}() {{ return "value"; }}
}}
"""


def location(module, file="Sample"):
    return f"{module}/src/main/java/fixture/{module}/{file}.java"


class LocalJavaGraphTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.checkout = self.root / "checkout"
        self.checkout.mkdir()
        self.git("init", "-q")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.checkout), *args], capture_output=True, check=True).stdout

    def commit(self, files):
        for path, data in files.items():
            target = self.checkout / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data.encode() if isinstance(data, str) else data)
        self.git("add", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "Fixture")
        return self.git("rev-parse", "HEAD").decode().strip()

    def build(self, commit, name="artifact"):
        output = self.root / name
        command = repo_graph.load_parser(Parser).parse_args([
            "build", "--language", "java", "--checkout", str(self.checkout),
            "--commit", commit, "--output", str(output),
        ])
        result = repo_graph.run(command)
        return output, graph.load(output, result["revision"]), json.loads((output / "summary.json").read_bytes())

    def errors(self, code):
        return self.assertRaisesRegex(RegistryError, code)

    def base(self):
        return {"pom.xml": pom("parent", "first", "second"), "first/pom.xml": pom("first"),
                "second/pom.xml": pom("second"), location("first"): controller("first", "primary"),
                location("second"): controller("second", "secondary"), "readme.txt": "Outside analysis scope",
                "first/src/test/java/Test.java": controller("first", "testOnly")}

    def test_two_owners_both_directions_and_exact_pinned_citations(self):
        pin = self.commit(self.base())
        with patch.object(source, "_blob", wraps=source._blob) as blobs:
            directory, result, summary = self.build(pin)
        self.assertEqual(blobs.call_count, 5)
        repeated, _, _ = self.build(pin, "repeated")
        for filename in ("graph.json", "summary.json", "viewer.html"):
            self.assertEqual((directory / filename).read_bytes(), (repeated / filename).read_bytes())
        self.assertEqual(summary["coverage"]["categoryCounts"]["java"]["tracked"], 3)
        self.assertEqual(summary["coverage"]["categoryCounts"]["java"]["attempted"], 2)
        self.assertEqual(summary["coverage"]["categoryCounts"]["other"]["attempted"], 0)
        self.assertEqual(summary["proof"]["edges"], {"DECLARES_MODULE": 2, "OWNS_ENDPOINT": 2, "HANDLED_BY": 2})
        endpoints = [node for node in result["nodes"].values() if node["kind"] == "APIEndpoint"]
        self.assertEqual({tuple(node["key"][:3]) for node in endpoints},
                         {("first", "GET", "/chosen"), ("second", "GET", "/chosen")})
        with patch.object(subprocess, "run", side_effect=AssertionError("artifact read used Git")):
            loaded = graph.load(directory, result["revision"])
            for node in endpoints:
                outgoing = graph.traverse(loaded, node["id"], "outgoing", "HANDLED_BY")
                edge, = outgoing["edges"]
                incoming = graph.traverse(loaded, edge["target"], "incoming", "HANDLED_BY")
                self.assertEqual(incoming["edges"], outgoing["edges"])
                self.assertEqual(incoming["citations"], outgoing["citations"])
                self.assertEqual(edge["source"], node["id"])
                self.assertEqual(result["nodes"][edge["target"]]["key"][-1],
                                 {"first": "primary", "second": "secondary"}[node["key"][0]])
        for loc in result["citations"].values():
            raw = self.git("cat-file", "blob", f'{pin}:{loc["path"]}')
            if loc["scope"] == "lines":
                raw = b"".join(raw.splitlines(keepends=True)[loc["startLine"] - 1:loc["endLine"]])
            self.assertEqual(sha256(raw).hexdigest(), loc["sha256"])

    def test_prefixed_handler_cites_the_controller_authority_and_mapping_in_either_order(self):
        files = self.base()
        controller_marker = "@RestController"
        prefix_marker = '@RequestMapping("/forge")'
        for module, annotations in (("first", (controller_marker, prefix_marker)),
                                    ("second", (prefix_marker, controller_marker))):
            name = location(module)
            files[name] = files[name].replace("\n@RestController", "\n"
                "import org.springframework.web.bind.annotation.RequestMapping;\n\n"
                "// Unrelated heading\n" + "\n".join(annotations))
        pin = self.commit(files)
        _, result, _ = self.build(pin)
        edges = [edge for edge in result["edges"].values() if edge["relation"] == "HANDLED_BY"]
        self.assertEqual(len(edges), 2)
        for edge in edges:
            with self.subTest(handler=edge["target"]):
                endpoint = result["nodes"][edge["source"]]
                self.assertEqual(endpoint["label"], "GET /forge/chosen")
                module = endpoint["key"][0]
                path = location(module)
                locs = [result["citations"][item] for item in result["nodes"][edge["target"]]["citations"]]
                class_loc = min(locs, key=lambda item: item["startLine"])
                self.assertIn(class_loc["id"], edge["citations"])
                self.assertEqual(class_loc["path"], path)
                raw = self.git("cat-file", "blob", f"{pin}:{path}")
                cited = b"".join(raw.splitlines(keepends=True)[class_loc["startLine"] - 1:class_loc["endLine"]])
                expected = ((controller_marker + "\n" + prefix_marker) if module == "first" else
                            (prefix_marker + "\n" + controller_marker)) + "\npublic class Sample {\n"
                self.assertEqual(cited, expected.encode())
                self.assertEqual(class_loc["sha256"], sha256(cited).hexdigest())

    def test_conflicting_same_line_rival_and_undeclared_module_withheld(self):
        files = self.base()
        files["pom.xml"] = pom("parent", "first", "missing")
        files[location("first", "Rival")] = (controller("first", "other")
            .replace("class Sample", "class Rival").replace('    @GetMapping', '    @Deprecated @GetMapping'))
        _, result, summary = self.build(self.commit(files))
        self.assertEqual(summary["proof"]["unprovedModulePaths"], ["missing", "second"])
        self.assertNotIn("HANDLED_BY", summary["proof"]["edges"])
        candidate = _id("node", result["snapshot"]["repositoryId"], "APIEndpoint", ["first", "GET", "/chosen", ""])
        self.assertEqual(graph.traverse(result, candidate, "outgoing", "HANDLED_BY")["outcome"], "ambiguous")
        absent = _id("node", result["snapshot"]["repositoryId"], "APIEndpoint", ["second", "GET", "/chosen", ""])
        self.assertEqual(graph.traverse(result, absent, "outgoing", "HANDLED_BY")["outcome"], "no_match")

    def test_competitor_inventory_keeps_narrow_owner_verb_and_path(self):
        cases = (
            ("scalar", "first", '@GetMapping("/chosen")', "", True),
            ("path_array", "first", '@GetMapping(path = {"/elsewhere", "/chosen",})', "", True),
            ("value_array", "first", '@GetMapping(value = {"elsewhere", "chosen"})', "", True),
            ("unnamed_array", "first", '@GetMapping({"/chosen"})', "", True),
            ("disjoint_array", "first", '@GetMapping(path = {"/other", "/another"})', "", False),
            ("same_path_other_owner", "second", '@GetMapping(path = {"/chosen"})', "", False),
            ("different_verb", "first", '@PostMapping(path = {"/chosen"})', "", False),
            ("method_array", "first",
             '@RequestMapping(method = {RequestMethod.GET, RequestMethod.POST}, value = {"/chosen"})', "", True),
            ("unresolved", "first", '@GetMapping(path = URL)', "", True),
            ("unresolved_different_verb", "first",
             '@RequestMapping(method = RequestMethod.POST, path = URL)', "", False),
            ("unknown_verb_disjoint_path", "first", '@RequestMapping(path = {"/other"}, method = VERB)', "", False),
            ("unknown_verb_same_path", "first", '@RequestMapping(method = VERB, path = {"/chosen"})', "", True),
            ("prefixed_unresolved", "first", '@GetMapping(path = URL)', '@RequestMapping("/prefix")', False),
            ("prefixed_array_overlap", "first", '@GetMapping(path = {"/chosen"})',
             '@RequestMapping(path = {"", "/prefix"})', True),
            ("unresolved_prefix_overlap", "first", '@GetMapping(path = {"/chosen"})',
             '@RequestMapping(path = PREFIX)', True),
            ("unresolved_prefix_disjoint_suffix", "first", '@GetMapping(path = {"/different"})',
             '@RequestMapping(path = PREFIX)', False),
            ("explicit_import_with_static_wildcard", "first", '@GetMapping(path = {"/chosen"})', "", True),
            ("argument_bound", "first", '@GetMapping(path = ' + " " * 1100 + 'URL)', "", True),
        )
        for name, owner, mapping, prefix, ambiguous in cases:
            with self.subTest(name=name):
                files = self.base()
                rival = controller(owner, "alternative").replace("class Sample", "class Rival")
                if name == "explicit_import_with_static_wildcard":
                    rival = rival.replace("@RestController", "import static java.util.Collections.*;\n@RestController")
                else:
                    rival = rival.replace("import org.springframework.web.bind.annotation.GetMapping;",
                                          "import org.springframework.web.bind.annotation.*;")
                rival = rival.replace("@RestController\n", "@RestController\n" + (prefix + "\n" if prefix else ""))
                rival = rival.replace('@GetMapping("/chosen")', mapping)
                files[location("first", "Rival")] = "package fixture.first;\nclass Rival {}\n"
                files[location("second", "Rival")] = "package fixture.second;\nclass Rival {}\n"
                files[location(owner, "Rival")] = rival
                # Change a tracked non-input path to retain a distinct fixture commit in every case.
                files["readme.txt"] = name
                directory, result, summary = self.build(self.commit(files), name)
                repository = result["snapshot"]["repositoryId"]
                endpoint = _id("node", repository, "APIEndpoint", ["first", "GET", "/chosen", ""])
                handler = _id("node", repository, "JavaHandler", ["first", "GET", "/chosen", "",
                              location("first"), "fixture.first.Sample", "primary"])
                outgoing = graph.traverse(result, endpoint, "outgoing", "HANDLED_BY")
                incoming = graph.traverse(result, handler, "incoming", "HANDLED_BY")
                if ambiguous:
                    self.assertEqual(outgoing["outcome"], "ambiguous")
                    self.assertEqual(incoming["outcome"], "no_match")
                    self.assertEqual(outgoing["edges"], [])
                    self.assertEqual(incoming["edges"], [])
                    self.assertNotIn(handler, (directory / "viewer.html").read_text(encoding="utf-8"))
                    self.assertEqual(summary["coverage"]["pathCoverage"][location("first")]["outcome"],
                                     "ambiguous_handler")
                else:
                    self.assertEqual(outgoing["outcome"], "matched")
                    self.assertEqual(outgoing["edges"], incoming["edges"])
                    self.assertEqual(outgoing["citations"], incoming["citations"])
                other = _id("node", repository, "APIEndpoint", ["second", "GET", "/chosen", ""])
                outcome = graph.traverse(result, other, "outgoing", "HANDLED_BY")["outcome"]
                self.assertEqual(outcome, "ambiguous" if owner == "second" else "matched")
                self.assertFalse(any(record["label"].endswith(".alternative") for record in result["nodes"].values()
                                     if record["kind"] == "JavaHandler"))

    def test_dynamic_route_and_local_annotation_shadow_withhold(self):
        files = self.base()
        files[location("first")] = controller("first", "dynamic", "SETTING")
        files[location("second", "GetMapping")] = "package fixture.second;\n@interface GetMapping {}\n"
        _, result, report = self.build(self.commit(files))
        self.assertNotIn("HANDLED_BY", report["proof"]["edges"])
        outcome = report["coverage"]["pathCoverage"]
        self.assertEqual(outcome[location("first")]["outcome"], "unsupported_route")
        self.assertEqual(outcome[location("second")]["outcome"], "unsupported_java_authority")
        self.assertFalse(result["ambiguousEndpointIds"])

    def test_unreadable_eligible_sibling_and_maven_ambiguous_child(self):
        files = self.base()
        files["pom.xml"] = pom("parent", "first", "second", "second")
        files[location("first", "Unreadable")] = b"\xff\n"
        _, _, report = self.build(self.commit(files))
        self.assertEqual(report["proof"]["unprovedModulePaths"], ["second"])
        self.assertNotIn("HANDLED_BY", report["proof"]["edges"])
        outcome = report["coverage"]["pathCoverage"]
        self.assertEqual(outcome[location("first")]["outcome"], "incomplete_module_inventory")

    def test_tracked_child_manifest_blocks_parent_fallback(self):
        files = self.base()
        files["first/nested/pom.xml"] = "<project><artifactId>x</artifactId><artifactId>y</artifactId></project>"
        files["first/nested/src/main/java/firm/Nested.java"] = controller("nested", "deep")
        _, result, report = self.build(self.commit(files))
        self.assertEqual(report["proof"]["unprovedModulePaths"], ["first/nested"])
        self.assertFalse(any(node["key"][-1] == "deep" for node in result["nodes"].values()))

    def test_dirty_wrong_pin_and_artifact_tamper_are_denied(self):
        pin = self.commit(self.base())
        directory, result, _ = self.build(pin)
        with self.errors("REVISION_MISMATCH"):
            graph.load(directory, "rev:" + "0" * 64)
        altered = deepcopy(result)
        loc = next(iter(altered["citations"].values()))
        loc["sha256"] = "0" * 64
        (directory / "graph.json").write_bytes((canonical_json(altered) + "\n").encode())
        with self.errors("INVALID_JAVA_GRAPH"):
            graph.load(directory, result["revision"])
        with self.errors("REVISION_UNAVAILABLE"):
            self.build("0" * len(pin), "wrong")
        (self.checkout / "readme.txt").write_text("edited", encoding="utf-8")
        with self.errors("DIRTY_CHECKOUT"):
            self.build(pin, "dirty")
        self.assertFalse((self.root / "wrong").exists() or (self.root / "dirty").exists())

    def test_view_renders_from_artifacts_only_and_checks_summary_identity(self):
        directory, result, summary = self.build(self.commit(self.base()))
        output = self.root / "fresh.html"
        parser = repo_graph.load_parser(Parser)
        cmd = ["view", str(directory), "--revision", result["revision"], "--output", str(output)]
        original = {name: (directory / name).read_bytes() for name in ("graph.json", "summary.json", "viewer.html")}
        opened = []
        open_path = Path.open

        def audited(path, *args, **kwargs):
            if path.parent == directory:
                opened.append(path.name)
            return open_path(path, *args, **kwargs)

        with (patch.object(subprocess, "run", side_effect=AssertionError("view used Git")),
              patch.object(build_service, "_read", side_effect=AssertionError("view used intake")),
              patch.object(Path, "open", audited)):
            response = repo_graph.run(parser.parse_args(cmd))
        self.assertEqual(opened, ["graph.json", "summary.json"])
        self.assertEqual(response["revision"], result["revision"])
        self.assertEqual(output.read_bytes(), original["viewer.html"])
        html = output.read_text(encoding="utf-8")
        graph_data = re.search(r'<script id="graph-data" type="application/json">(.*?)</script>', html)
        self.assertIsNotNone(graph_data)
        self.assertEqual(json.loads(graph_data[1]), result)
        self.assertIn('"trackedEntries":7', html)
        self.assertEqual({name: (directory / name).read_bytes() for name in original}, original)
        with self.errors("OUTPUT_NOT_EMPTY"):
            repo_graph.run(parser.parse_args(cmd))
        output = self.root / "rejected.html"
        cmd[-1] = str(output)
        invalid = deepcopy(summary)
        invalid["revision"] = "rev:" + "0" * 64
        invalid_counts = deepcopy(summary)
        invalid_counts["coverage"]["categoryCounts"]["java"]["represented"] = 44
        for value, error in ((invalid, "JAVA_SUMMARY_MISMATCH"), (invalid_counts, "INVALID_JAVA_SUMMARY")):
            (directory / "summary.json").write_bytes((canonical_json(value) + "\n").encode())
            with self.errors(error):
                repo_graph.run(parser.parse_args(cmd))
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
