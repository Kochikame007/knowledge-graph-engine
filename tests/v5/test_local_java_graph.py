"""Pinned standalone Java intake, authority and artifact-only traversal controls."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from kge_v5.__main__ import Parser
from kge_v5.graph.compiler import canonical_json
from kge_v5.local_go.bundle import _id
from kge_v5.local_java import cli, graph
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
        command = cli.load_parser(Parser).parse_args([
            "build", "--language", "java", "--checkout", str(self.checkout),
            "--commit", commit, "--output", str(output),
        ])
        result = cli.run(command)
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
        with patch.object(cli.source, "_blob", wraps=cli.source._blob) as blobs:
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


if __name__ == "__main__":
    unittest.main()
