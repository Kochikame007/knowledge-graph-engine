from copy import deepcopy
from types import SimpleNamespace
import unittest

from kge_v5.graph.reconcile import _assertion
from kge_v5.proof.adaptive_verification import _native_rpc_evidence, _witness_key
from kge_v5.proof.source_witness import SourceProof
from kge_v5.semantic import project_review
from kge_v5.sources.evidence import EvidenceRegistry, Locator
from kge_v5.sources.registry import RegistryError


REPO = "repo:native-proto"
SNAPSHOT = "snap:native-proto"
SERVICE = ('syntax = "proto3";\npackage example.control;\nimport "contracts/types.proto";\n'
           'service Control {\n  rpc Send(Input) returns (Output);\n}\n')
TYPES = ("package example.control;\nmessage Input {\n  string text = 1;\n}\n"
         "message Output {\n  int32 count = 1;\n}\n")
ATTRIBUTES = {"namespace": "example.control", "name": "Control", "version": "", "operation": "Send",
              "request": {"name": "Input", "version": ""}, "response": {"name": "Output", "version": ""}}


class NativeRpcDependencyTests(unittest.TestCase):
    def inputs(self, *, service=SERVICE, types=TYPES, extra=None):
        reader = SimpleNamespace(_scope=SimpleNamespace(repository_id=REPO), snapshot_id=SNAPSHOT)
        records, documents = {}, []
        files = {"service.proto": service, "contracts/types.proto": types}
        if extra is not None:
            files["duplicate.proto"] = extra
        for path, text in files.items():
            receipt = EvidenceRegistry._record_text(reader, Locator(path), text)
            records[receipt["id"]] = receipt
            documents.append({"evidenceId": receipt["id"], "path": path, "text": text,
                              "startLine": None, "endLine": None})
        witness = {"kind": "operation", "attributes": deepcopy(ATTRIBUTES), "evidenceIds": sorted(records),
                   "anchorEvidenceId": documents[0]["evidenceId"], "occurrence": 0}
        return reader, records, documents, witness

    def test_only_unique_exact_local_declarations_supply_dependencies(self):
        _, _, documents, witness = self.inputs()
        valid = SourceProof(documents)
        spans = valid.rpc_dependencies(witness)
        self.assertEqual(spans["interface"][1:], (4, 6))
        self.assertEqual(spans["request"][1:], (2, 4))
        self.assertEqual(spans["response"][1:], (5, 7))
        for changes, reason in (
                ({"service": SERVICE.replace('import "contracts/types.proto";', "")}, "MISSING_TYPE_DEFINITION"),
                ({"types": TYPES.replace("Output", "Other")}, "MISSING_TYPE_DEFINITION"),
                ({"extra": "package example.control;\nmessage Input {}\n"}, "AMBIGUOUS_DECLARATION")):
            with self.subTest(changes=changes):
                _, _, invalid, draft = self.inputs(**changes)
                self.assertEqual(SourceProof(invalid).check(draft), reason)
                self.assertIsNone(SourceProof(invalid).rpc_dependencies(draft))
        wrong = deepcopy(witness)
        wrong["attributes"]["request"]["name"] = "Wrong"
        self.assertEqual(valid.check(wrong), "SEMANTIC_SIGNATURE_MISMATCH")
        self.assertIsNone(valid.rpc_dependencies(wrong))

    def test_projection_requires_matching_owner_and_unaltered_scope(self):
        reader, evidence, documents, witness = self.inputs()
        row = {**witness, "id": "candidate:control", "outcome": "supported"}
        dependencies = {_witness_key(witness): SourceProof(documents).rpc_dependencies(witness)}
        records, exact = _native_rpc_evidence(reader, documents, [row], dependencies, len(evidence))
        self.assertEqual(len(exact), 3)
        review = {"repositoryId": REPO, "snapshotId": SNAPSHOT, "verifier": "independent-source",
                  "candidates": [row], "evidence": {**evidence, **exact},
                  "verificationProvenance": {"witnessStrategies": {row["id"]: ["independent-source"]},
                                             "nativeRpcDependencies": records}}
        nodes, edges, used, gaps = project_review(review, _assertion)
        self.assertEqual({node["kind"] for node in nodes.values()},
                         {"InterfaceContract", "DataContract", "InterfaceOperation"})
        self.assertEqual({edge["type"] for edge in edges.values()},
                         {"CONTAINS", "DECLARES_OPERATION", "REQUEST_SCHEMA", "RESPONSE_SCHEMA"})
        self.assertFalse(gaps)
        self.assertTrue(set(exact) <= used.keys())
        nodes, edges, _, gaps = project_review(review, _assertion, registered_modules={"contracts": "module:other"})
        self.assertEqual((nodes, edges), ({}, {}))
        self.assertIn("NATIVE_RPC_OWNERSHIP_UNPROVED", gaps)
        changed = deepcopy(review)
        citation = records[row["id"]]["request"]["evidenceId"]
        changed["evidence"][citation]["snapshotId"] = "snap:old"
        with self.assertRaisesRegex(RegistryError, "VERIFICATION_MISMATCH"):
            project_review(changed, _assertion)

    def test_derivation_respects_the_existing_evidence_limit(self):
        reader, _, documents, witness = self.inputs()
        dependencies = {_witness_key(witness): SourceProof(documents).rpc_dependencies(witness)}
        rows = [{**witness, "id": "candidate:control", "outcome": "supported"}]
        self.assertEqual(_native_rpc_evidence(reader, documents, rows, dependencies, 62), ({}, {}))
