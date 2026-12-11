"""Fabricated pinned declaration and legacy compatibility controls."""

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from kge_v5.local_go import bundle, declarations
from kge_v5.sources.registry import RegistryError


def sample():
    return {
        "README.md": ("# Overview\r\n[Go source](code.go) and [setup](docs/help.md#setup)\n"
                      "[missing](ghost.go) [double](docs/help.md#twice) [up](../../bad.go)\n"
                      "[public](https://example.test/) [secret](https://user:secret@example.test/)\n"
                      "```md\n# Fake heading\n[fake](hidden.go)\n- ```\n[still fake](hidden.go)\n```\n"
                      "- ```text\n\n  [list fake](hidden.go)\n  ```\n"
                      "> ```text\n> # Quote fake heading\n> [quote fake](hidden.go)\n> ```\n"
                      "<script>\n\n# HTML fake heading\n</script>\n"),
        "docs/help.md": "# Setup\n# Twice\n# Twice\n",
        "go.mod": ("module demo.test/main\ngo 1.24.1\nrequire (\n dep.test/a v1.2.3 // indirect\n"
                   " dep.test/b v2.0.1\n)\nreplace dep.test/a v1.2.3 => ../local\n"),
        "_examples/nested/go.mod": "module demo.test/child\ngo 1.23\nrequire dep.test/a v1.4.0\n",
        ".github/workflows/build.yml": (
            "name: Build\non: push\njobs:\n  compile:\n    runs-on: ubuntu-latest\n    steps:\n"
            "      - uses: actions/checkout@v4\n      - uses: ./.github/actions/prep\n"
            "      - uses: ./.github/actions/both\n      - uses: ${{ inputs.action }}\n"
            "      - run: |\n          uses: actions/fake@v1\n"
            "  aggregate:\n    needs:\n      - compile\n      - missing\n"
            "    uses: ./.github/workflows/base.yml\n"
            "  service:\n    uses: ./.github/workflows/missing.yml\n"),
        ".github/workflows/base.yml": "on: workflow_call\njobs:\n  work:\n    runs-on: ubuntu-latest\n",
        ".github/workflows/bad.yml": "jobs:\n  build: &template\n    runs-on: ubuntu-latest\n",
        ".github/actions/prep/action.yml": "runs: metadata only\n",
        ".github/actions/both/action.yml": "runs: metadata only\n",
        ".github/actions/both/action.yaml": "runs: metadata only\n",
        "code.go": "package fixture\nfunc Entry(){ Next() }\nfunc Next() {}\n",
        "hidden.go": "package fixture\nfunc Hidden() {}\n",
    }


class RepositoryDeclarationsTests(unittest.TestCase):
    def setUp(self):
        self.source = sample()
        self.tree = "f" * 40
        repository, commit = "repo:controlled", "a" * 40
        self.go_id = bundle._id("file", repository, "code.go")
        self.base = {"schemaVersion": "1.0", "snapshot": {"repositoryId": repository, "commit": commit},
                     "nodes": [{"id": self.go_id, "kind": "File", "path": "code.go"}], "edges": [], "evidence": []}
        self.inputs = {path: (lane, text.encode(), None) for path, text in self.source.items()
                       if (lane := ("Docs" if path.endswith(".md") else "Modules" if path.endswith("go.mod") else
                                    "Workflows" if path.startswith(".github/workflows/") else None))}
        self.inventory = {path: {"ordinary": True} for path in self.source}

    def project(self):
        return declarations.build(self.base, self.tree, self.inventory, self.inputs)

    def test_exact_docs_module_and_workflow_claims(self):
        graph, report = self.project()
        declarations.validate(self.base, self.tree, graph, self.inventory, self.inputs)
        self.assertEqual(graph["baseRevision"], bundle.revision(self.base))
        nodes = {row["id"]: row for row in graph["nodes"]}
        cites = {row["id"]: row for row in graph["evidence"]}
        labels = {row.get("name") for row in nodes.values()}
        for missing in ("Fake heading", "Quote fake heading", "HTML fake heading", "actions/fake@v1",
                        "https://user:secret@example.test/"):
            self.assertNotIn(missing, labels)
        self.assertFalse(any(row["path"] == "hidden.go" for row in nodes.values()))
        self.assertNotIn(self.go_id, nodes)
        edges = graph["edges"]
        go_link, = [e for e in edges if e["to"] == self.go_id]
        self.assertEqual((go_link["type"], cites[go_link["evidenceId"]]["startLine"]), ("LINKS_TO", 2))
        self.assertEqual({node["state"] for node in nodes.values() if node["kind"] == "Reference"},
                         {"ambiguous", "unresolved", "external", "dynamic", "withheld"})
        requirements = [(nodes[e["from"]]["name"], nodes[e["to"]]["version"]) for e in edges if e["type"] == "REQUIRES"
                        and nodes[e["to"]]["module"] == "dep.test/a"]
        self.assertCountEqual(requirements, [("demo.test/main", "v1.2.3"), ("demo.test/child", "v1.4.0")])
        replacement, = [row for row in nodes.values() if row["kind"] == "Replacement"]
        self.assertEqual((replacement["scope"], replacement["targetKind"]), ("exact_version", "local_path"))
        needs, = [e for e in edges if e["type"] == "NEEDS" and nodes[e["to"]]["kind"] == "Job"]
        cite = cites[needs["evidenceId"]]
        self.assertEqual((nodes[needs["from"]]["name"], nodes[needs["to"]]["name"]), ("aggregate", "compile"))
        self.assertEqual(cite["startLine"], 15)
        self.assertEqual({nodes[e["to"]]["path"] for e in edges if e["type"] == "USES"
                          and nodes[e["to"]]["kind"] == "File"},
                         {".github/actions/prep/action.yml", ".github/workflows/base.yml"})
        self.assertEqual(report["paths"][".github/workflows/bad.yml"]["outcome"], "unsupported_source")
        self.assertGreater(report["counts"]["Docs"]["linked"], 0)

    def test_malformed_and_tampered_claims_fail_closed(self):
        self.inputs["go.mod"] = ("Modules", b"module x.test/repo\nmodule y.test/repo\n", None)
        self.inventory["ghost.go"] = {"ordinary": False}
        graph, report = self.project()
        self.assertEqual(report["paths"]["go.mod"]["outcome"], "unsupported_source")
        self.assertFalse(any(row["kind"] == "File" and row["path"] == "ghost.go" for row in graph["nodes"]))
        altered = deepcopy(graph)
        edge = next(row for row in altered["edges"] if row["type"] == "LINKS_TO" and row["to"] == self.go_id)
        heading = next(node["id"] for node in graph["nodes"] if node.get("name") == "Overview")
        edge.update(to=heading)
        edge["id"] = bundle._id("decl-edge", edge["type"], edge["from"], edge["to"], edge["evidenceId"])
        altered["revision"] = "decl:" + bundle._digest({key: value for key, value in altered.items() if key != "revision"})
        with self.assertRaisesRegex(RegistryError, "DECLARATION_SOURCE_MISMATCH"):
            declarations.validate(self.base, self.tree, altered, self.inventory, self.inputs)
        altered = deepcopy(graph)
        altered["evidence"][0]["sha256"] = "0" * 64
        altered["revision"] = "decl:" + bundle._digest({key: value for key, value in altered.items() if key != "revision"})
        with self.assertRaisesRegex(RegistryError, "DECLARATION_EVIDENCE_MISMATCH"):
            declarations.validate(self.base, self.tree, altered, self.inventory, self.inputs)

    def test_normal_build_embeds_addendum_and_keeps_legacy_readable(self):
        self.source["go.mod"] = "module demo.test/main\ngo 1.24.1\nrequire dep.test/a v1.2.3\n"
        self.source[".github/workflows/build.yml"] = "jobs:\n  compile:\n    runs-on: ubuntu-latest\n"
        with TemporaryDirectory() as scratch:
            checkout, output = Path(scratch) / "source", Path(scratch) / "output"
            checkout.mkdir()

            def git(*args):
                subprocess.run(["git", "-C", str(checkout), *args], check=True, capture_output=True)

            git("init", "--quiet", "--template=")
            for path, text in self.source.items():
                file = checkout / path
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(text.encode())
            git("add", ".")
            git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.test", "commit", "-qm", "declarations")
            cli = [sys.executable, "-B", "-m", "kge_v5", "go-graph"]
            subprocess.run([*cli, "build", "--checkout", str(checkout), "--output", str(output)],
                           check=True, capture_output=True)
            old = json.loads((output / "bundle.json").read_bytes())
            addendum = json.loads((output / "declarations.json").read_bytes())
            summary = json.loads((output / "summary.json").read_bytes())
            vocabulary = summary["declarations"]["vocabulary"]
            self.assertEqual(vocabulary["schemaVersion"], addendum["schemaVersion"])
            self.assertEqual(summary["declarations"]["revision"], addendum["revision"])
            self.assertEqual(vocabulary["nodeKinds"], ["Document", "File", "GoVersion", "Heading", "Job", "Module",
                                                       "ModuleVersion", "Reference", "Replacement", "Workflow"])
            self.assertEqual(set(vocabulary["predicates"]), {
                "DECLARES_DOCUMENT", "DECLARES_GO_VERSION", "DECLARES_MODULE", "DECLARES_WORKFLOW", "HAS_HEADING",
                "HAS_JOB", "LINKS_TO", "NEEDS", "REPLACES", "REQUIRES", "USES",
            })
            self.assertEqual(vocabulary["predicates"]["NEEDS"], {"sourceKind": "Job", "targetKinds": ["Job", "Reference"]})
            self.assertEqual(vocabulary["predicates"]["REPLACES"], {"sourceKind": "Module", "targetKinds": ["Replacement"]})
            self.assertFalse({"NEEDS", "REPLACES"}.intersection(edge["type"] for edge in addendum["edges"]))
            self.assertNotIn("Replacement", {node["kind"] for node in addendum["nodes"]})
            view = (output / "viewer.html").read_text(encoding="utf-8")
            embedded = json.loads(view.split('type="application/json">')[1].split("</script>")[0])
            self.assertEqual(embedded["bundle"], old)
            self.assertEqual(embedded["declarations"], addendum)
            self.assertTrue(all(node["kind"] in ("File", "Symbol") for node in old["nodes"]))
            seed = next(row["id"] for row in old["nodes"] if row.get("name") == "Entry")
            result = subprocess.check_output([*cli, "traverse", str(output / "bundle.json"), seed, "--relation", "CALLS"])
            self.assertEqual(json.loads(result)["status"], "match")
