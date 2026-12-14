"""Deterministic controls applied to independent native-source witnesses."""

from pathlib import Path
import unittest

from kge_v5.proof.source_witness import SourceProof


FIXTURE = Path(__file__).resolve().parents[2] / (
    "KGE-implementation-pack-v5/KGE-implementation-pack-v5/fixtures/adaptive-v1r")


def document(path, text, line=None):
    return {"path": path, "text": text, "startLine": line, "endLine": line,
            "evidenceId": f"{path}:{line}"}


def documents(name):
    return {path.name: document(path.name, path.read_text(encoding="utf-8")) for path in (FIXTURE / name).iterdir()}


def witness(kind, attrs, *docs, anchor=None):
    return {"kind": kind, "attributes": attrs, "evidenceIds": [doc["evidenceId"] for doc in docs],
            "anchorEvidenceId": (anchor or docs[0])["evidenceId"], "occurrence": 0}


class SourceWitnessTests(unittest.TestCase):
    def test_declared_rpc_signature_needs_explicit_imported_types(self):
        files = documents("protobuf")
        contract, types = files["catalog.proto"], files["types.proto"]
        operation = {"namespace": "inventory.catalog", "name": "Inventory", "operation": "Lookup", "version": "",
                     "request": {"name": "StockRequest", "version": ""},
                     "response": {"name": "StockResult", "version": ""}}
        proof = SourceProof(files.values())
        self.assertIsNone(proof.check(witness("operation", operation, contract, types)))
        self.assertEqual(proof.check(witness("operation", operation, contract)), "MISSING_TYPE_DEFINITION")
        bad = {**operation, "operation": "Missing", "request": {"name": "MissingRequest", "version": ""}}
        self.assertEqual(proof.check(witness("operation", bad, contract, types)), "MISSING_TYPE_DEFINITION")
        self.assertEqual(proof.check(witness("operation", {**operation, "version": "1"}, contract, types)),
                         "UNSUPPORTED_SEMANTIC_ATTRIBUTES")
        for field in ("request", "response"):
            with self.subTest(field=field):
                mismatched = {**operation, field: {**operation[field], "version": "1"}}
                self.assertEqual(proof.check(witness("operation", mismatched, contract, types)),
                                 "SEMANTIC_SIGNATURE_MISMATCH")

    def test_comments_strings_and_ambiguous_names_are_not_declarations(self):
        files = documents("protobuf")
        contract = files["catalog.proto"]
        extra = document("extra.notes", 'namespace inventory.catalog; let a = "service Quoted {}";\n'
                         'let b = service Expression {};\nservice Inventory {}\n')
        proof = SourceProof([contract, extra])
        for name, expected in (("Inventory", "AMBIGUOUS_DECLARATION"), ("Colliding", "AMBIGUOUS_DECLARATION"),
                               ("Ghost", "DECLARATION_NOT_OBSERVED"), ("Quoted", "DECLARATION_NOT_OBSERVED"),
                               ("Expression", "DECLARATION_NOT_OBSERVED")):
            self.assertEqual(proof.check(witness("interface", {"namespace": "inventory.catalog", "name": name,
                                                               "version": ""}, contract, extra)), expected)

    def test_implementation_requires_qualified_owner_signature_and_exact_anchor(self):
        files = documents("framework")
        contract, code = files["panel.forge"], files["components.forge"]
        attrs = {"namespace": "addons.panel", "name": "Panel", "operation": "Open", "version": "",
                 "symbol": "Native.Open"}
        lines = code["text"].splitlines()
        correct = document(code["path"], lines[3], 4)
        wrong = document(code["path"], lines[7], 8)
        proof = SourceProof([contract, code, correct, wrong])
        self.assertIsNone(proof.check(witness("implementation", attrs, contract, code, correct, anchor=correct)))
        self.assertEqual(proof.check(witness("implementation", attrs, contract, code, wrong, anchor=wrong)),
                         "IMPLEMENTATION_BINDING_UNESTABLISHED")
        self.assertEqual(proof.check(witness("implementation", {**attrs, "symbol": "Lookalike.Open"},
                                             contract, code, wrong, anchor=wrong)),
                         "IMPLEMENTATION_BINDING_UNESTABLISHED")

    def test_range_without_complete_context_cannot_prove_a_claim(self):
        fragment = document("comment.forge", "interface Fake {}", 3)
        proof = SourceProof([fragment])
        self.assertEqual(proof.check(witness("interface", {"namespace": "any", "name": "Fake", "version": ""},
                                             fragment)), "DECLARATION_NOT_OBSERVED")
