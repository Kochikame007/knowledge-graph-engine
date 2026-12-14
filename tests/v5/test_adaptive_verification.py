"""Independent static registration verification over adaptive source observations."""

from hashlib import sha256
import json
import unittest

from kge_v5.acquisition.adaptive import run_investigation
from kge_v5.proof.adaptive_verification import STATIC_REGISTRATION, review_adaptive, supported_kinds, verifier_contract
from kge_v5.sources.evidence import SnapshotReader
from kge_v5.acquisition.extraction import extract_snapshot
from kge_v5.acquisition.investigation import InvestigationTools
from kge_v5.sources.registry import RegistryError
from kge_v5.semantic import _attributes
from kge_v5.proof.verification import VerificationLedger
from test_source import ENTERPRISE, REPO, SourceFixture, git


def declaration(kind, attributes):
    return {"kind": kind, "attributes": attributes}


def registration(kind, attributes, path, line, text):
    return {**declaration(kind, attributes), "site": {"path": path, "startLine": line, "endLine": line,
                                                        "contentDigest": sha256(text.encode("utf-8")).hexdigest()}}


def manifest(declarations, registrations=()):
    return json.dumps({"format": STATIC_REGISTRATION, "declarations": declarations, "registrations": list(registrations)})


def candidate(kind, attributes, *sources, anchor=None):
    return {**declaration(kind, attributes), "observationIds": [source["observationId"] for source in sources],
            **({"anchorObservationId": anchor["observationId"]} if anchor else {})}


class AdaptiveVerificationTests(SourceFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.service = {"namespace": "warehouse", "name": "Quote", "version": "1"}
        self.operation = {**self.service, "operation": "send"}
        self.implementation = {**self.operation, "symbol": "serve"}
        self.site = "dispatch($request, serve)"
        (self.root / "routes.unfamiliar").write_text(self.site + "\n" + self.site + "\n", encoding="utf-8")
        (self.root / "registrations.json").write_text(manifest(
            [declaration("interface", self.service), declaration("operation", self.operation)],
            [registration("implementation", self.implementation, "routes.unfamiliar", 1, self.site)]), encoding="utf-8")
        git(self.root, "add", "routes.unfamiliar", "registrations.json")
        git(self.root, "commit", "-m", "Pin independent registration fixture")
        self.commit = git(self.root, "rev-parse", "HEAD")
        self.reader = self.new_reader()
        self.ledger = VerificationLedger(self.known / "host", ENTERPRISE)
        self.extracted = extract_snapshot(self.reader, paths=[], ledger=self.ledger, replayable=True)
        self.tools = InvestigationTools(self.reader)
        self.decl = self.tools.execute("read", {"path": "registrations.json"})
        self.registered = self.tools.execute("read", {"path": "routes.unfamiliar", "startLine": 1, "endLine": 1})
        self.misleading = self.tools.execute("read", {"path": "routes.unfamiliar", "startLine": 2, "endLine": 2})

    def new_reader(self):
        return SnapshotReader(self.known, self.approve(self.commit), self.binding, actor="operator", policy=self.policy)

    def policy(self, actor, operation, scope):
        if operation in {"generate_candidates", "verify_candidates"}:
            return actor == "operator" and scope == (ENTERPRISE, REPO, self.commit)
        return super().policy(actor, operation, scope)

    def review(self, *candidates, producer="planner", verifier_id="static-registration", reader=None):
        investigation = {"results": [{"result": item} for item in (self.decl, self.registered, self.misleading)],
                         "candidates": candidates}
        return review_adaptive(reader or self.reader, self.extracted, [(
            {"requirementId": "requirement:quote", "category": "api", "scope": "."}, investigation
        )], producer=producer, ledger=self.ledger, actor="operator", policy=self.policy, verifier_id=verifier_id)

    def test_independent_binding_checks_exact_registered_location_and_ledger(self):
        expected = [candidate("interface", self.service, self.decl),
                    candidate("operation", self.operation, self.decl),
                    candidate("implementation", self.implementation, self.decl, self.registered, anchor=self.registered),
                    candidate("implementation", self.implementation, self.decl, self.misleading, anchor=self.misleading)]
        extraction, review, assessments, metrics = self.review(*expected)
        self.assertEqual(len(assessments[0]["submissions"]), 4)
        self.assertEqual(metrics["sourceReads"], 3)
        self.assertIn("implementation", verifier_contract()["static-registration"]["kinds"])
        by_outcome = {"supported": [], "insufficient": []}
        for row in review["candidates"]:
            by_outcome[row["outcome"]].append(row)
        self.assertEqual({row["kind"] for row in by_outcome["supported"]}, {"interface", "operation", "implementation"})
        refused, = by_outcome["insufficient"]
        self.assertEqual(review["evidence"][refused["anchorEvidenceId"]]["startLine"], 2)
        self.assertEqual(extraction["receiptId"], review["extractionReceiptId"])
        self.ledger.check_semantic_review(review, REPO, self.reader.snapshot_id)

    def test_fabricated_evidence_and_unsupported_category_are_recorded(self):
        invented = {**candidate("interface", self.service, self.decl), "observationIds": ["observation:" + "0" * 64]}
        forbidden = candidate("BusinessProcess", self.service, self.decl)
        _, review, reports, _ = self.review(invented, forbidden)
        self.assertIsNone(review)
        self.assertEqual([item["reason"] for item in reports[0]["rejections"]],
                         ["SEMANTIC_OBSERVATION_UNAVAILABLE", "UNSUPPORTED_SEMANTIC_CANDIDATE"])

    def test_reference_options_follow_observed_static_proof_and_keep_qualified_callers(self):
        qualified = {"namespace": "contracts", "name": "Input", "version": "2", "serviceKey": "service-input"}
        operation = {**self.operation, "request": qualified, "response": {"name": "Output", "version": "1"}}
        (self.root / "registrations.json").write_text(manifest(
            [declaration("interface", self.service), declaration("operation", operation)]), encoding="utf-8")
        git(self.root, "add", "registrations.json")
        git(self.root, "commit", "-m", "Pin static qualified schema reference")
        self.commit = git(self.root, "rev-parse", "HEAD")
        reader = self.new_reader()
        extraction = extract_snapshot(reader, paths=[], ledger=self.ledger, replayable=True)
        requirement = {"requirementId": "requirement:quote", "category": "api", "scope": "."}
        options = []

        def respond(packet):
            options.append(packet["semanticKinds"]["operation"]["references"])
            if not packet["feedback"]:
                return {"requirementId": requirement["requirementId"], "status": "CONTINUE",
                        "actions": [{"tool": "read", "args": {"path": "registrations.json"}}]}
            source = packet["feedback"][0]["result"]
            return {"requirementId": requirement["requirementId"], "status": "SUBMIT", "actions": [],
                    "candidates": [candidate("interface", self.service, source), candidate("operation", operation, source)]}

        result = run_investigation(requirement, InvestigationTools(reader), respond)
        initial, observed = options
        self.assertEqual([entry["keys"] for entry in initial["request"]], [["name", "version"]])
        self.assertEqual(observed["request"][1], {"keys": ["name", "namespace", "serviceKey", "version"],
                                                   "proof": "static-registration", "sourceFormat": STATIC_REGISTRATION})
        self.assertEqual(observed["response"], initial["response"])
        self.assertEqual(supported_kinds("api", native=True, results=result["results"])["operation"]["references"],
                         initial)
        _, review, _, _ = review_adaptive(reader, extraction, [(requirement, result)], producer="planner",
                                         ledger=self.ledger, actor="operator", policy=self.policy)
        verified, = [row for row in review["candidates"] if row["kind"] == "operation"]
        self.assertEqual((verified["outcome"], verified["attributes"]), ("supported", operation))

    def test_partial_and_malformed_nested_references_still_fail_validation(self):
        for slot in ("request", "response"):
            for reference in ({"namespace": "other", "name": "Schema", "version": ""}, {"name": "Schema"},
                              {"name": "Schema", "version": 2}, {"name": "Schema", "version": "", "extra": "x"}):
                with (self.subTest(slot=slot, reference=reference),
                      self.assertRaisesRegex(RegistryError, "^INVALID_SEMANTIC_ATTRIBUTES$")):
                    _attributes("operation", {**self.operation, slot: reference})

    def test_unregistered_same_source_and_stale_pin_are_rejected(self):
        expected = candidate("interface", self.service, self.decl)
        for producer, verifier in (("planner", "planner"), ("static-registration", "static-registration")):
            with self.subTest(producer=producer), self.assertRaisesRegex(RegistryError, "INDEPENDENT_VERIFICATION_REQUIRED"):
                self.review(expected, producer=producer, verifier_id=verifier)
        git(self.root, "commit", "--allow-empty", "-m", "Change the authorized source pin")
        self.commit = git(self.root, "rev-parse", "HEAD")
        with self.assertRaisesRegex(RegistryError, "VERIFICATION_MISMATCH"):
            self.review(expected, reader=self.new_reader())
