"""Cited answers over a fabricated minimal graph and its trusted revision."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from kge_v5.graph.query import TraversalBudget
from kge_v5.local_go import answer, bundle
from kge_v5.sources.registry import RegistryError


def fixture():
    content = [b"func Intake() {\n", b"    Relay()\n", b"    Spur()\n", b"}\n",
               b"func Relay() {\n", b"    Store()\n", b"    Store()\n", b"}\n",
               b"func Spur() {\n", b"    Store()\n", b"}\n", b"func Store() { Intake() }\n",
               b"func Detached() {}\n"]
    symbols = {"Intake": (1, 4), "Relay": (5, 8), "Spur": (9, 11), "Store": (12, 12), "Detached": (13, 13)}
    nodes = [{"id": "file:fixture", "kind": "File", "path": "sample/fixture.go"}]
    nodes.extend({"id": "sym:" + name, "kind": "Symbol", "name": name} for name in symbols)
    edges, evidence = [], []

    def edge(key, relation, left, right, first, last):
        edges.append({"id": "edge:" + key, "type": relation, "from": left, "to": right, "evidenceId": "ev:" + key})
        evidence.append({"id": "ev:" + key, "fileId": "file:fixture", "startLine": first, "endLine": last,
                         "sha256": sha256(b"".join(content[first - 1:last])).hexdigest(), "method": "static_extraction"})

    for name, (first, last) in symbols.items():
        edge("decl-" + name, "DECLARES", "file:fixture", "sym:" + name, first, last)
    for left, right, line in (
            ("Intake", "Relay", 2), ("Intake", "Spur", 3),
            ("Relay", "Store", 6), ("Relay", "Store", 7), ("Spur", "Store", 10), ("Store", "Intake", 12)):
        edge("call-" + str(line), "CALLS", "sym:" + left, "sym:" + right, line, line)
    return {"schemaVersion": "1.0", "snapshot": {"repositoryId": "repo:fixture", "commit": "4" * 40},
            "nodes": nodes, "edges": edges, "evidence": evidence}


class CitedAnswerTests(unittest.TestCase):
    def setUp(self):
        self.document = fixture()
        self.revision = bundle.revision(self.document)

    def path(self, *, incoming=False, budget=TraversalBudget()):
        source, target, direction = ("Store", "Intake", "incoming") if incoming else ("Intake", "Store", "outgoing")
        return answer.project(self.document, self.revision, "path", seed="sym:" + source, target="sym:" + target,
                              direction=direction, budget=budget)

    def test_paths_are_full_ordered_canonical_chains_in_both_directions(self):
        outgoing = self.path()
        incoming = self.path(incoming=True)
        self.assertEqual(outgoing["status"], "supported")
        self.assertEqual(incoming["status"], "supported")
        self.assertEqual(outgoing["revision"], self.revision)
        self.assertEqual(outgoing["snapshot"], self.document["snapshot"])
        self.assertTrue(outgoing["coverage"]["completeWithinScope"])
        self.assertEqual(outgoing["paths"], incoming["paths"])
        self.assertEqual(len(outgoing["paths"]), 3)
        edges = {row["id"]: row for row in self.document["edges"]}
        citations = {row["id"]: row for row in self.document["evidence"]}
        for path in outgoing["paths"]:
            ids = [row["id"] for row in path["nodes"]]
            self.assertEqual((ids[0], ids[-1]), ("sym:Intake", "sym:Store"))
            self.assertEqual(len(ids), len(set(ids)))
            self.assertEqual(len(path["steps"]), len(ids) - 1)
            for index, row in enumerate(path["steps"]):
                edge = row["edge"]
                self.assertEqual(edge, edges[edge["id"]])
                self.assertEqual((edge["from"], edge["to"]), (ids[index], ids[index + 1]))
                self.assertEqual(row["citation"], citations[edge["evidenceId"]])
                self.assertEqual(row["citationPath"], "sample/fixture.go")

    def test_direct_caller_scope_completes_without_hiding_parallel_calls(self):
        result = answer.project(self.document, self.revision, "callers", seed="sym:Store")
        self.assertEqual(result["status"], "supported")
        self.assertTrue(result["coverage"]["completeWithinScope"])
        self.assertEqual(result["coverage"]["depth"], 1)
        self.assertEqual([row["caller"]["id"] for row in result["callers"]], ["sym:Relay", "sym:Spur"])
        self.assertEqual([[call["citation"]["startLine"] for call in row["calls"]] for row in result["callers"]],
                         [[6, 7], [10]])
        self.assertTrue(all(call["edge"]["to"] == "sym:Store"
                            for row in result["callers"] for call in row["calls"]))
        truncated = answer.project(self.document, self.revision, "callers", seed="sym:Store",
                                   budget=TraversalBudget(edges=1))
        self.assertEqual(truncated["status"], "incomplete")
        self.assertFalse(truncated["coverage"]["completeWithinScope"])
        self.assertEqual(sum(len(row["calls"]) for row in truncated["callers"]), 1)
        # The pre-existing traversal retains its original depth-bound behavior.
        self.assertTrue(bundle.traverse(self.document, "sym:Store", direction="incoming", relation="CALLS",
                                        budget=TraversalBudget(depth=1))["truncated"])

    def test_file_scope_applies_before_caller_budgets(self):
        self.document["nodes"].append({"id": "file:other", "kind": "File", "path": "sample/other.go"})
        for edge in self.document["edges"]:
            if edge["id"] == "edge:decl-Spur":
                edge["from"] = "file:other"
        for citation in self.document["evidence"]:
            if citation["id"] in ("ev:decl-Spur", "ev:call-10"):
                citation["fileId"] = "file:other"
        revision = bundle.revision(self.document)
        result = answer.project(self.document, revision, "callers", seed="sym:Store", file="sample/fixture.go",
                                budget=TraversalBudget(nodes=2, edges=2, work=2))
        self.assertEqual(result["status"], "supported")
        self.assertEqual(result["query"]["file"], "sample/fixture.go")
        self.assertTrue(result["coverage"]["completeWithinScope"])
        caller, = result["callers"]
        self.assertEqual(caller["caller"]["id"], "sym:Relay")
        self.assertEqual([row["edge"]["id"] for row in caller["calls"]], ["edge:call-6", "edge:call-7"])
        other = answer.project(self.document, revision, "callers", seed="sym:Relay", file="sample/other.go")
        self.assertEqual((other["status"], other["callers"]), ("no_match", []))
        unknown = answer.project(self.document, revision, "callers", seed="sym:Store", file="sample/unknown.go")
        self.assertEqual((unknown["status"], unknown["reason"]), ("unknown", "unknown_file"))

    def test_path_bounds_and_unknown_never_create_shortcuts_or_runtime_claims(self):
        short = self.path(budget=TraversalBudget(depth=1))
        self.assertEqual((short["status"], short["paths"]), ("no_match", []))
        for budget in (TraversalBudget(paths=1), TraversalBudget(nodes=2),
                       TraversalBudget(edges=1), TraversalBudget(work=1)):
            with self.subTest(budget=budget):
                partial = self.path(budget=budget)
                self.assertEqual(partial["status"], "incomplete")
                self.assertFalse(partial["coverage"]["completeWithinScope"])
                self.assertTrue(all(len(path["steps"]) == 2 for path in partial["paths"]))
        self.assertEqual(self.path(budget=TraversalBudget(paths=3))["status"], "supported")
        absent = answer.project(self.document, self.revision, "path", seed="sym:Intake", target="sym:Detached")
        self.assertEqual((absent["status"], absent["paths"]), ("no_match", []))
        unknown = answer.project(self.document, self.revision, "path", seed="sym:Intake", target="sym:missing")
        self.assertEqual((unknown["status"], unknown["reason"], unknown["paths"]), ("unknown", "unknown_node", []))
        runtime = answer.project(self.document, self.revision, "runtime")
        self.assertEqual((runtime["status"], runtime["reason"]), ("unknown", "runtime_evidence_unavailable"))
        self.assertNotIn("paths", runtime)
        self.assertNotIn("callers", runtime)

    def test_trusted_pin_rejects_fabricated_edge_wrong_citation_and_omitted_hop(self):
        for changed in ("endpoint", "digest", "omitted_hop", "wrong_citation"):
            altered = deepcopy(self.document)
            edge, = [row for row in altered["edges"] if row["id"] == "edge:call-2"]
            if changed == "endpoint":
                edge["to"] = "sym:Store"
            elif changed == "digest":
                next(row for row in altered["evidence"] if row["id"] == edge["evidenceId"])["sha256"] = "0" * 64
            elif changed == "omitted_hop":
                altered["edges"].remove(edge)
                altered["evidence"] = [row for row in altered["evidence"] if row["id"] != edge["evidenceId"]]
            else:
                other, = [row for row in altered["edges"] if row["id"] == "edge:call-3"]
                other["evidenceId"], edge["evidenceId"] = edge["evidenceId"], other["evidenceId"]
            with self.subTest(changed=changed), self.assertRaisesRegex(RegistryError, "GO_GRAPH_REVISION_MISMATCH"):
                answer.project(altered, self.revision, "path", seed="sym:Intake", target="sym:Store")
        altered = deepcopy(self.document)
        altered["evidence"].pop()
        with self.assertRaisesRegex(RegistryError, "INVALID_GO_GRAPH_BUNDLE"):
            answer.project(altered, bundle.revision(altered), "callers", seed="sym:Store")

    def test_cli_reads_only_bundle_and_explicit_query(self):
        with TemporaryDirectory() as temporary:
            artifact = Path(temporary) / "bundle.json"
            artifact.write_text(json.dumps(self.document), encoding="utf-8")
            command = [sys.executable, "-B", "-m", "kge_v5", "go-graph", "answer", str(artifact),
                       "--revision", self.revision]
            result = subprocess.run([*command, "path", "sym:Store", "sym:Intake", "--direction", "incoming"],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), self.path(incoming=True))
            result = subprocess.run([*command, "callers", "sym:Store", "--file", "sample/fixture.go"],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len(json.loads(result.stdout)["callers"]), 2)
            result = subprocess.run([*command, "runtime"], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["status"], "unknown")


if __name__ == "__main__":
    unittest.main()
