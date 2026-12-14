"""Approved source forms, separate proof and persistent reuse through guided publication."""

from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from kge_v5.acquisition.acquisition_library import AcquisitionLibrary
from kge_v5.orchestration.lifecycle import GuidedSessions, preflight
from kge_v5.acquisition.mechanism_catalog import MECHANISMS
from kge_v5.sources.onboarding import SourceOnboarding
from kge_v5.graph.publication import RevisionStore
from kge_v5.orchestration.queue import IngestionQueue
from kge_v5.sources.registry import RegistryError, approve_registry, setup
from kge_v5.orchestration.runtime import IngestionRuntime
from kge_v5.sources.source import LocalBinding, propose_source_scope
from kge_v5.proof.source_witness import SourceProof
from test_acquisition_library import ENTERPRISE, capability, policy as library_policy, rule, stage_approved
from test_adaptive_v1r import observed_knowledge
from test_source import git


FIXTURE = Path(__file__).resolve().parents[2] / (
    "KGE-implementation-pack-v5/KGE-implementation-pack-v5/fixtures/acquisition-v2")
PROTO, FIRST, SECOND = "repo:protobuf", "repo:freight", "repo:greenhouse"
EXPECTED = {
    PROTO: {("interface", "Catalog"), ("schema", "Query"), ("schema", "Reply"), ("operation", "Catalog.Read"),
            ("request", "Catalog.Read:Query"), ("response", "Catalog.Read:Reply")},
    FIRST: {("interface", "Freight"), ("schema", "Parcel"), ("schema", "Receipt"), ("operation", "Freight.Book"),
            ("request", "Freight.Book:Parcel"), ("response", "Freight.Book:Receipt")},
    SECOND: {("interface", "Climate"), ("schema", "Sensor"), ("schema", "Sample"), ("operation", "Climate.Read"),
             ("request", "Climate.Read:Sensor"), ("response", "Climate.Read:Sample")},
}


def fixture_digest(path):
    return sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


class DeclarativeGuidedTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.workspace = self.root / "knowledge"
        self.workspace.mkdir()
        self.pins, self.paths, self.approvals = {}, {}, {}
        self.auth = {"actor": "operator", "policy": self.policy}
        self.reopen()

    @staticmethod
    def policy(actor, operation, scope):
        if operation.endswith("_acquisition"):
            return library_policy(actor, operation, scope)
        if operation == "model_egress":
            return False
        if operation in {"approve_registry", "approve_source_scope", "approve_change"}:
            return actor == "reviewer"
        if operation in {"publish_change", "publish_source_revision"}:
            return actor == "publisher"
        if operation == "read_revision":
            return actor == "reader"
        return actor == "operator"

    def reopen(self):
        self.store = RevisionStore(self.root / "published", ENTERPRISE)
        self.queue = IngestionQueue(self.root / "queue", self.workspace, ENTERPRISE, self.store)
        self.onboarding = SourceOnboarding(self.workspace, self.root / "sources", ENTERPRISE)
        self.guided = GuidedSessions(self.root / "sessions", self.workspace, ENTERPRISE, self.queue)
        self.library = AcquisitionLibrary(self.root / "library", ENTERPRISE)
        self.runtime = IngestionRuntime(self.onboarding, self.queue, self.store, acquisition=self.library)

    def install(self, technology, *, identity=None):
        extraction = FIXTURE / "rules" / f"{technology}-extraction.json"
        verification = FIXTURE / "rules" / f"{technology}-proof.json"
        expectations = fixture_digest(FIXTURE / "README.md")
        approved = []
        for purpose, author, path in (("EXTRACTION", "extractor", extraction), ("VERIFICATION", "proof-author", verification)):
            forms = json.loads(path.read_bytes())
            data = rule(purpose, forms=forms)
            data["provenance"] = {**data["provenance"], "referenceDigest": fixture_digest(path)}
            data["validation"] = {"fixtureDigest": fixture_digest(path), "resultDigest": expectations}
            approved.append(stage_approved(self.library, data, author))
        data = capability(*(record["id"] for record in approved))
        data["identity"] = identity or "capability:" + technology
        data["provenance"] = {**data["provenance"], "referenceDigest": expectations}
        data["validation"] = {"fixtureDigest": expectations, "resultDigest": expectations}
        data["applicability"] = {"formats": [".proto" if technology == "protobuf" else ".anvil"],
                                 "technology": technology, "version": "3" if technology == "protobuf" else "1",
                                 "signature": ["syntax", "=", '"proto3"', ";"] if technology == "protobuf"
                                 else ["anvil", "format1", ";"],
                                 "constructTokens": ["package" if technology == "protobuf" else "realm"]}
        return stage_approved(self.library, data, "steward"), approved[1]

    def source(self, repo, name, *, incompatible=False):
        proposal = setup(self.workspace, {"enterpriseId": ENTERPRISE,
                         "repositories": [{"id": repo, "name": name}]}, **self.auth)
        approve_registry(self.workspace, proposal, proposal["digest"], actor="reviewer", policy=self.policy)
        path = self.root / name
        path.mkdir()
        for original in (FIXTURE / name).iterdir():
            data = original.read_bytes().replace(b"\r\n", b"\n")
            (path / original.name).write_bytes(data.replace(b"anvil format1", b"anvil format2") if incompatible else data)
        git(path, "init", "--quiet", "--object-format=sha1")
        for key, value in (("core.autocrlf", "false"), ("user.name", "V2 fixture"),
                           ("user.email", "fixture@example.invalid"), ("commit.gpgsign", "false"),
                           ("core.hooksPath", str(self.root / "disabled-hooks"))):
            git(path, "config", key, value)
        git(path, "add", ".")
        with patch.dict(os.environ, {"GIT_AUTHOR_DATE": "2026-11-28T13:00:00Z",
                                     "GIT_COMMITTER_DATE": "2026-11-28T13:00:00Z"}):
            git(path, "commit", "--quiet", "-m", "Pin independently specified acquisition fixture")
        pin = git(path, "rev-parse", "HEAD")
        self.pins[repo], self.paths[repo] = pin, path
        self.onboarding.bind(LocalBinding(repo, path), **self.auth)
        approval = propose_source_scope(self.workspace, ENTERPRISE, repo, pin, **self.auth)
        self.approvals[repo] = self.onboarding.approve(approval, approval["digest"], actor="reviewer", policy=self.policy)

    def plan(self, repo, *, max_files=32):
        session = self.guided.save({"mode": "declarative", "objective": "Document static contracts",
                                    "limits": {"maxFiles": max_files},
                                    "sources": [{"location": str(self.paths[repo]), "repositoryId": repo}],
                                    "knowledgeRequirements": [{"category": "api", "repositoryId": repo}]}, **self.auth)
        checked = preflight(session, [self.approvals[repo]], self.runtime, policy_version="v2-fixture", **self.auth)
        self.assertTrue(checked["readyForGeneration"], checked["checks"])
        return self.guided.save_readiness(session, checked, **self.auth), checked

    def run_plan(self, session, checked):
        return self.guided.run(session, checked["planDigest"], self.runtime, policy_version="v2-fixture", **self.auth)

    def publish(self, repo):
        session, checked = self.plan(repo)
        staged = self.run_plan(session, checked)
        self.assertEqual(staged["state"], "AWAITING_APPROVAL")
        proposal = self.store.review(staged["proposalId"], **self.auth)
        with self.assertRaisesRegex(RegistryError, "APPROVAL_REQUIRED"):
            self.store.publish(proposal["id"], actor="publisher", policy=self.policy)
        contribution = proposal["contributions"][repo]
        semantic = contribution["semanticReview"]
        self.assertEqual(semantic["verifier"], "approved-declarative-proof")
        tampered = deepcopy(semantic)
        evidence = next(iter(tampered["evidence"].values()))
        evidence["contentDigest"] = "0" * 64
        with self.assertRaisesRegex(RegistryError, "VERIFICATION_MISMATCH"):
            self.store.verification_ledger.check_semantic_review(tampered, repo, contribution["snapshotId"])
        self.store.approve(proposal["id"], proposal["digest"], actor="reviewer", policy=self.policy)
        published = self.store.publish(proposal["id"], actor="publisher", policy=self.policy)
        graph = self.store.published(actor="reader", policy=self.policy)
        self.assertEqual({item["repositoryId"] for item in semantic["evidence"].values()}, {repo})
        self.assertEqual({item["snapshotId"] for item in semantic["evidence"].values()}, {contribution["snapshotId"]})
        observed = observed_knowledge(graph) - set().union(*(EXPECTED[other] for other in self.pins if other != repo))
        self.assertEqual(observed, EXPECTED[repo])
        self.assertEqual(staged["completed"][repo]["declarative"]["metrics"]["modelCalls"], 0)
        observations = contribution["acquisitionObservations"]["records"].values()
        self.assertTrue(any(item["strategy"] == "DECLARATIVE_PATTERN" for record in observations
                            for item in record["producers"]))
        current = self.guided.read(session["id"], **self.auth)
        assessment = self.guided.assess(current, self.runtime, policy_version="v2-fixture", **self.auth)
        self.assertEqual(assessment["status"], "PUBLISHED")
        self.assertEqual(assessment["requirements"][0]["observation"], "VERIFIED_POSITIVE")
        return {"sourcePin": self.pins[repo], "publishedRevision": published["revision"],
                "expected": sorted(EXPECTED[repo]), "observed": sorted(observed),
                "assessment": contribution["declarativeAssessment"],
                "semanticOutcomes": dict(Counter(item["outcome"] for item in semantic["candidates"]))}

    def test_pinned_protobuf_and_unfamiliar_dsl_reuse_after_restart(self):
        self.install("protobuf")
        anvil, _ = self.install("anvil")
        self.source(PROTO, "protobuf")
        proto = self.publish(PROTO)
        reasons = proto["assessment"]["diagnostics"]
        self.assertTrue({"UNSUPPORTED_CONSTRUCT", "MISSING_OR_AMBIGUOUS_TYPE_DEFINITION",
                         "AMBIGUOUS_DECLARATION"} <= reasons.keys())
        self.assertGreater(proto["semanticOutcomes"]["insufficient"], 0)
        self.source(FIRST, "anvil-first")
        source = self.paths[FIRST] / "contracts.anvil"
        self.assertFalse(MECHANISMS.declarations_for(source))
        self.assertFalse(SourceProof([{"evidenceId": "fixture", "path": source.name, "startLine": None,
                                       "text": source.read_text(encoding="utf-8")}]).sources)
        first = self.publish(FIRST)
        self.assertIn("UNSUPPORTED_CONSTRUCT", first["assessment"]["diagnostics"])
        before = self.store._graph(first["publishedRevision"])
        self.reopen()
        self.source(SECOND, "anvil-second")
        second = self.publish(SECOND)
        first_version, = first["assessment"]["matchedCapabilities"]
        self.assertEqual(first_version["id"], anvil["id"])
        self.assertEqual(second["assessment"]["matchedCapabilities"], [first_version])
        graph = self.store._graph(second["publishedRevision"])
        second_nodes = [value for value in graph["concepts"].values() if value.get("contributionId") == SECOND]
        self.assertTrue(second_nodes)
        self.assertFalse({item["name"] for item in second_nodes} & {"Freight", "Book", "Parcel", "Receipt"})
        self.assertTrue(all(graph["evidence"][key]["repositoryId"] == SECOND for node in second_nodes
                            for key in node["evidenceIds"]))
        self.assertEqual(self.store._graph(first["publishedRevision"]), before)
        if target := os.environ.get("KGE_AR05_V2_EVIDENCE"):
            Path(target).write_text(json.dumps({"protobuf": proto, "repositoryA": first, "repositoryB": second,
                                               "reusedCapability": first_version, "restart": True,
                                               "historicalRevisionUnchanged": True}, indent=2, sort_keys=True) + "\n",
                                    encoding="utf-8")

    def test_incompatible_source_cannot_execute_from_extension_alone(self):
        self.install("anvil")
        self.source(FIRST, "anvil-first", incompatible=True)
        session, checked = self.plan(FIRST)
        staged = self.run_plan(session, checked)
        self.assertEqual(staged["completed"][FIRST]["declarative"]["diagnostics"], {"INCOMPATIBLE_SOURCE": 1})
        self.assertNotIn("semanticReview", self.store.review(staged["proposalId"], **self.auth)["contributions"][FIRST])

    def test_revoked_proof_invalidates_preflight_without_execution(self):
        _, proof = self.install("anvil")
        self.source(FIRST, "anvil-first")
        session, checked = self.plan(FIRST)
        self.library.revoke(proof["id"], proof["digest"], actor="reviewer", policy=library_policy)
        with self.assertRaisesRegex(RegistryError, "PLAN_STALE"):
            self.run_plan(session, checked)
        self.assertIsNone(self.store.published(actor="reader", policy=self.policy))

    def test_bounded_and_ambiguous_selection_withhold_semantics(self):
        self.install("protobuf")
        self.source(PROTO, "protobuf")
        session, checked = self.plan(PROTO, max_files=1)
        staged = self.run_plan(session, checked)
        report = staged["completed"][PROTO]["declarative"]
        self.assertEqual((report["status"], report["metrics"]["sourceReads"]), ("DEFERRED", 1))
        self.install("protobuf", identity="capability:another-compatible-rule")
        session, checked = self.plan(PROTO)
        staged = self.run_plan(session, checked)
        report = staged["completed"][PROTO]["declarative"]
        self.assertEqual(report["status"], "INSUFFICIENT_EVIDENCE")
        self.assertEqual(report["diagnostics"], {"AMBIGUOUS_CAPABILITY": 2})
