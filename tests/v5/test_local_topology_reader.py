from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from kge_v5.graph.compiler import canonical_json
from kge_v5.local_go import bundle, declarations, topology
from kge_v5.local_go.topology_answer_view import export, packet
from kge_v5.local_go.topology_reader import DeclaredTopology, HOSTING, REQUEST
from kge_v5.sources.registry import RegistryError
from test_local_application_topology import declaration_slice_sample


def fixture(*, duplicate_post=False):
    sources = declaration_slice_sample()
    if duplicate_post:
        sources["backend/widget/inventory.py"] += "\n@catalog.post('/api/inventory')\ndef add_item():\n    return {}\n"
    files = {path: value.encode() for path, value in sources.items()}
    inventory = {path: {"ordinary": True} for path in files}
    base = {"schemaVersion": "1.0", "snapshot": {"repositoryId": "repo:fixture", "commit": "1" * 40},
            "nodes": [], "edges": [], "evidence": []}
    addition, _ = declarations.build(base, "2" * 40, inventory, {})
    graph, _ = topology.build(base, addition, "2" * 40, inventory, (files, {}))
    return base, addition, graph, files


def reseal(document, prefix):
    document["revision"] = prefix + bundle._digest({key: value for key, value in document.items() if key != "revision"})
    return document["revision"]


class LocalTopologyReaderTests(unittest.TestCase):
    def setUp(self):
        self.base, self.addition, self.graph, self.files = fixture()
        self.reader = DeclaredTopology(self.base, self.addition, self.graph, self.graph["revision"])
        self.page = next(row["id"] for row in self.graph["nodes"] if row.get("route") == "/overview")
        self.service = next(row["id"] for row in self.graph["nodes"] if row["kind"] == "Service")

    def test_canonical_directions_and_role_citations(self):
        forward = self.reader.project("path", seed=self.page, target=self.service)
        reverse = self.reader.project("path", seed=self.service, direction="incoming", target=self.page)
        self.assertEqual(forward["status"], "supported")
        self.assertEqual(reverse["status"], "supported")
        for key in ("paths", "edges", "nodes", "evidence"):
            self.assertEqual(forward[key], reverse[key])
        path, = forward["paths"]
        edges = {row["id"]: row for row in forward["edges"]}
        self.assertEqual([edges[key]["type"] for key in path["edgeIds"]], [REQUEST, HOSTING])
        self.assertEqual([(edges[key]["from"], edges[key]["to"]) for key in path["edgeIds"]],
                         list(zip(path["nodeIds"], path["nodeIds"][1:])))
        cites = {row["id"]: row for row in forward["evidence"]}
        expected = {"ownedScriptTag": b"<script", "literalRequest": b"fetch('/api/inventory')",
                    "registeredHandler": b"def items(", "serviceDeclaration": b"inventory:",
                    "serviceEntry": b"server = make_site()", "authorityGap": b"sign_in.init_app(site)"}
        self.assertEqual({row["role"] for row in path["primaryCitations"]}, expected.keys())
        for row in path["primaryCitations"]:
            self.assertIn(row["evidenceId"], edges[row["edgeId"]]["evidenceIds"])
            cite = cites[row["evidenceId"]]
            fragment = b"".join(self.files[cite["path"]].splitlines(keepends=True)[cite["startLine"] - 1:cite["endLine"]])
            self.assertIn(expected[row["role"]], fragment, row["role"])

    def test_scoped_no_match_missing_unsupported_incomplete_and_unknown(self):
        post = self.reader.project("request", seed=self.page, method="POST", route="/api/inventory")
        self.assertEqual(post["status"], "no_match")
        self.assertEqual(post["paths"], [])
        self.assertEqual(len(post["alternatives"]), 1)
        unrelated = self.reader.project("request", seed=self.page, method="POST", route="/unrelated")
        self.assertEqual(unrelated["status"], "no_match")
        self.assertEqual(unrelated["alternatives"], [])
        self.assertEqual(self.reader.project("path", seed="foreign")["status"], "missing")
        self.assertEqual(self.reader.project("path", seed=self.service)["status"], "unsupported")
        self.assertEqual(self.reader.project("request", seed=self.page, method="post", route="/api/inventory")["status"],
                         "unsupported")
        limited = self.reader.project("path", seed=self.service, direction="incoming", limit=1)
        self.assertEqual(limited["status"], "incomplete")
        self.assertFalse(limited["coverage"]["completeWithinScope"])
        runtime = self.reader.project("runtime", seed=self.page)
        self.assertEqual(runtime["status"], "unknown")
        self.assertEqual(set(runtime["unknowns"].values()), {"unknown"})

    def test_frozen_artifact_rejects_stale_revision_and_resealed_invalid_records(self):
        with self.assertRaisesRegex(RegistryError, "TOPOLOGY_REVISION_MISMATCH"):
            DeclaredTopology(self.base, self.addition, self.graph, "topology:" + "0" * 64)
        for mutation in ("cross_scope_citation", "wrong_evidence_id", "missing_service_scope", "wrong_direction"):
            with self.subTest(mutation=mutation):
                graph = deepcopy(self.graph)
                edge = next(row for row in graph["edges"] if row["type"] == REQUEST)
                if mutation == "cross_scope_citation":
                    absent = next(row["id"] for row in graph["evidence"] if row["id"] not in edge["evidenceIds"])
                    edge["authorityGaps"][0]["evidenceIds"] = [absent]
                elif mutation == "wrong_evidence_id":
                    graph["evidence"][0]["sha256"] = "0" * 64
                elif mutation == "missing_service_scope":
                    service = next(row for row in graph["nodes"] if row["kind"] == "Service")
                    service["effectiveRouting"] = "resolved"
                else:
                    edge["from"], edge["to"] = edge["to"], edge["from"]
                    edge["id"] = bundle._id("topology-edge", self.base["snapshot"]["repositoryId"], edge["type"],
                                            edge["from"], edge["to"])
                with self.assertRaisesRegex(RegistryError, "INVALID_TOPOLOGY_ARTIFACT"):
                    DeclaredTopology(self.base, self.addition, graph, reseal(graph, "topology:"))
        addition = deepcopy(self.addition)
        addition["tree"] = "3" * 40
        reseal(addition, "decl:")
        with self.assertRaisesRegex(RegistryError, "TOPOLOGY_COMPANION_MISMATCH"):
            DeclaredTopology(self.base, addition, self.graph, self.graph["revision"])

    def test_same_service_post_declaration_is_not_a_page_link(self):
        result = self.reader.project("request", seed=self.page, method="POST", route="/api/inventory")
        self.assertEqual(result["status"], "no_match")
        self.assertEqual(result["paths"], [])
        declaration, = result["unlinkedDeclarations"]
        self.assertEqual(declaration["serviceId"], self.service)
        self.assertEqual(declaration["pageLink"], "absent_within_scope")
        self.assertFalse(any(edge["type"] == REQUEST and edge["to"] == declaration["endpointId"] for edge in result["edges"]))
        hosting = next(edge for edge in result["edges"] if edge["id"] == declaration["hostingEdgeId"])
        self.assertEqual((hosting["type"], hosting["from"], hosting["to"]), (HOSTING, declaration["endpointId"], self.service))
        locator, = declaration["primaryCitations"]
        cite = next(row for row in result["evidence"] if row["id"] == locator["evidenceId"])
        self.assertIn(b"def edit(", self.files[cite["path"]].splitlines()[cite["startLine"] - 1])
        context = packet(result)[0]["context"]
        self.assertEqual(context["declaredEndpointWithoutPageLink"]["method"], "POST")
        self.assertEqual(context["nearbyDeclaration"]["method"], "GET")
        unrelated = self.reader.project("request", seed=self.page, method="POST", route="/different")
        self.assertFalse(unrelated["unlinkedDeclarations"])
        base, addition, graph, _ = fixture(duplicate_post=True)
        ambiguous = DeclaredTopology(base, addition, graph, graph["revision"])
        self.assertFalse(ambiguous.project("request", seed=self.page, method="POST",
                                          route="/api/inventory")["unlinkedDeclarations"])

    def test_replay_withholds_claims_and_keeps_canonical_view(self):
        result = self.reader.project("path", seed=self.page, target=self.service)
        offer, _, _ = packet(result)
        self.assertNotIn("topology-edge:", json.dumps(offer))
        self.assertNotIn("topology-ev:", json.dumps(offer))
        claim = offer["claims"][0]
        valid = {"resultId": offer["resultId"], "requestId": offer["requestId"], "status": "explain",
                 "sentences": [{"claimId": claim["claimId"], "sentence": claim["sentences"][0],
                                "supports": claim["supports"]}]}
        cases = (
            ("validated", valid),
            ("abstained", {**valid, "status": "abstain", "sentences": []}),
            ("withheld", {**valid, "requestId": "request:stale"}),
            ("withheld", {**valid, "sentences": [{**valid["sentences"][0], "supports": ["s5", "s2", "s3"]}]}),
            ("withheld", {**valid, "sentences": [{**valid["sentences"][0], "sentence": "Login is required at runtime."}]}),
            ("withheld", {**valid, "sentences": [{**valid["sentences"][0], "sentence": "GET is deployed at wrong.py:3."}]}),
            ("withheld", {**valid, "sentences": [*valid["sentences"], *valid["sentences"]]}),
            ("unavailable", None),
        )
        with TemporaryDirectory() as directory, patch("http.client.HTTPConnection.request", side_effect=AssertionError):
            root = Path(directory)
            for number, (status, reply) in enumerate(cases):
                with self.subTest(status=status, reply=reply):
                    capture = root / f"reply-{number}.json"
                    if reply is not None:
                        capture.write_text(json.dumps(reply), encoding="utf-8")
                    output = root / f"run-{number}"
                    report = export(result, output, prepare=True, reply=capture)
                    self.assertEqual(report["explanationStatus"], status)
                    self.assertEqual((output / "canonical.json").read_bytes(), (canonical_json(result) + "\n").encode())
                    self.assertIn("Cited declaration path", (output / "reader.html").read_text(encoding="utf-8"))
                    self.assertFalse(json.loads((output / "explanation.json").read_bytes())["providerRequestAttempted"])
            reverse = self.reader.project("path", seed=self.service, target=self.page, direction="incoming")
            self.assertNotEqual(packet(reverse)[0]["requestId"], offer["requestId"])

    def test_normal_cli_uses_only_exact_artifacts(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            inputs, output = root / "inputs", root / "output"
            inputs.mkdir()
            supplied = dict(zip(("bundle", "declarations", "topology"), (self.base, self.addition, self.graph)))
            for name, rows in supplied.items():
                (inputs / (name + ".json")).write_text(canonical_json(rows), encoding="utf-8")
            command = [sys.executable, "-B", "-m", "kge_v5", "go-graph", "read-topology", str(inputs), "--revision",
                       self.graph["revision"], "--output", str(output), "request", self.page, "POST", "/api/inventory"]
            run = subprocess.run(command, capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(run.stdout)["status"], "no_match")
            self.assertTrue((output / "reader.html").is_file())
            for name, rows in supplied.items():
                self.assertEqual((inputs / (name + ".json")).read_text(encoding="utf-8"), canonical_json(rows))
