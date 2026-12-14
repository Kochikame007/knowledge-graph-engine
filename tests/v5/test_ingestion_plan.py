"""Acquisition planning uses authorized inventory and registered mechanisms."""

import unittest
from unittest.mock import patch

from kge_v5.acquisition.extraction import Adapter, BUILTINS
from kge_v5.acquisition.ingestion_plan import (
    acquisition_requirements, assess_acquisition, interpret_objective, objective_readiness, publication_assessment,
    requirement_id,
)
from kge_v5.sources.registry import RegistryError, _digest
from kge_v5.sources.structure import discover, selection
from test_structure import REPO, Reader, fixture, registry


class AcquisitionPlanningTests(unittest.TestCase):
    def test_reviewed_profile_scales_and_explicit_requirements_keep_stable_identity(self):
        for count in (1, 2, 3, 10, 17, 50):
            repos = [f"repo:r{index:02d}" for index in range(count)]
            intake = {"objective": "Repository architecture", "operation": "CREATE",
                      "sources": [{"repositoryId": repo} for repo in reversed(repos)]}
            proposal, _ = interpret_objective(intake)
            self.assertEqual(proposal, interpret_objective({**intake, "sources": intake["sources"][::-1]})[0])
            reviewed, rows = interpret_objective(intake, proposal["reviewDigest"])
            self.assertEqual(reviewed["status"], "REVIEWED")
            self.assertEqual(len(rows), count * 6)
            self.assertEqual({row["repositoryId"] for row in rows}, set(repos))
            self.assertNotIn("unassessedRepositoryIds", reviewed)
            changed = {**intake, "sources": [*intake["sources"], {"repositoryId": "repo:added"}]}
            with self.assertRaisesRegex(RegistryError, "OBJECTIVE_REVIEW_MISMATCH"):
                interpret_objective(changed, proposal["reviewDigest"])
            if count <= 2:
                original = {key: proposal[key] for key in ("id", "profile", "version", "repositoryIds", "categories")}
                self.assertEqual(proposal["reviewDigest"], _digest(original))
        explicit = {"category": "api", "repositoryId": "repo:r00"}
        self.assertEqual(requirement_id("objective:test", explicit),
                         requirement_id("objective:test", {**explicit, "required": False, "deferred": True}))
        self.assertEqual(acquisition_requirements([explicit], repos), [explicit])
        definitions = acquisition_requirements([{"repositoryId": repo, "category": "api"} for repo in repos], repos)
        structured = {**intake, "knowledgeRequirements": definitions}
        authored, individual = interpret_objective(structured)
        self.assertEqual(authored["repositoryIds"], repos)
        self.assertEqual(len(individual), 50)
        self.assertNotEqual(authored["intentDigest"], interpret_objective(
            {**structured, "sources": changed["sources"]})[0]["intentDigest"])

    def test_mixed_relevance_dispositions_and_objective_readiness(self):
        requirement = {"category": "api", "repositoryId": REPO}
        for extras, expected, readiness in (
            ({"service.proto": "", "README.md": "", "art.svg": ""}, (1, 1, 0, 2), "PARTIAL"),
            ({"README.md": "", "art.svg": ""}, (1, 0, 0, 2), "POTENTIALLY_ESTABLISHABLE"),
            ({"extension.data": ""}, (1, 0, 1, 0), "PARTIAL"),
        ):
            assessment = assess_acquisition(Reader({"api.py": "", **extras}), registry(), [requirement],
                                            ownership=[[], []], coverage={}, adapters=BUILTINS, roles=[])
            scope = assessment["requirements"][0]["scopes"][0]
            self.assertEqual(tuple(scope["sourceRelevance"].values()), expected)
            interpreted = {"id": "objective:test", "status": "EXPLICIT"}
            self.assertEqual(objective_readiness(interpreted, [{"acquisition": assessment}], [], [requirement])[
                "status"], readiness)
    def test_unresolved_text_and_bounded_scope_cannot_establish_objective_completeness(self):
        unresolved, requirements = interpret_objective({"objective": "What did the CEO decide?",
                                                        "operation": "CREATE"})
        self.assertEqual(unresolved["status"], "UNRESOLVED")
        self.assertEqual(requirements, ())
        reader = Reader(fixture("worker", "other"))
        reader.inventory["truncated"] = True
        query = {"repositoryId": REPO, "category": "structure"}
        with patch("kge_v5.acquisition.ingestion_plan._SCOPE_LIMIT", 1):
            assessment = assess_acquisition(reader, registry(), [query], ownership=[[], []],
                                            coverage={}, adapters=[], roles=[], objective_id="objective:fixture")
        ready = objective_readiness({"id": "objective:fixture", "status": "EXPLICIT"},
                                    [{"acquisition": assessment}], [], [query])
        self.assertIn("REQUIRED_SCOPE_INCOMPLETE", ready["reasons"])
        self.assertNotEqual(ready["status"], "POTENTIALLY_ESTABLISHABLE")

    def test_approved_scope_keeps_identity_when_proof_changes_or_disappears(self):
        files = fixture("worker")
        approved = registry()
        discovered = discover(Reader(files), approved)
        candidate, = discovered["candidates"]
        changes, proof = selection(discovered, {candidate["id"]: "ACCEPT"})
        approved.update(changes, structuralProvenance=proof)
        module = candidate["ownership"]["moduleId"]
        query = {"repositoryId": REPO, "scopeId": module, "category": "structure"}
        for state, observed in (("CHANGED", {**files, "worker/Dockerfile": "FROM busybox\n"}),
                                ("MISSING", {"README.md": "No workload declaration"})):
            reader = Reader(observed, "snap:next")
            acquisition = assess_acquisition(reader, approved, [query], ownership=[[], []],
                                             coverage={}, adapters=[], roles=[])
            scope, = acquisition["requirements"][0]["scopes"]
            self.assertEqual((scope["scopeId"], scope["structureStatus"], scope["evidenceStatus"]),
                             (module, "APPROVED", state))
            self.assertFalse(scope["currentStructuralProof"])
            self.assertEqual(scope["followUp"], "REVIEW_STRUCTURE")
            rows = publication_assessment({"repositoryId": REPO, "snapshotId": reader.snapshot_id,
                                           "acquisition": acquisition},
                                          {"concepts": {module: {"evidenceIds": ["ev:old"]}},
                                           "evidence": {"ev:old": {"snapshotId": "snap:one"}}},
                                          {"structuralEvidence": {module: ["ev:old"]}})
            self.assertEqual(rows[0]["status"], "UNRESOLVED")
            self.assertNotIn("evidenceIds", rows[0])

    def test_requirements_validate_and_normalize_without_widening_scope(self):
        api = {"repositoryId": REPO, "category": "api", "format": ".proto"}
        call = {"repositoryId": REPO, "category": "call"}
        self.assertEqual(acquisition_requirements([api, call, api], {REPO}),
                         acquisition_requirements([call, api], {REPO}))
        with self.assertRaisesRegex(RegistryError, "OUTSIDE_REQUESTED_SCOPE"):
            acquisition_requirements([{**api, "repositoryId": "repo:foreign"}], {REPO})
        for row in ({**api, "format": "../secret"}, {**api, "scopeId": "../../secret"},
                    {**api, "scopeId": {}}, {**api, "category": []}):
            with self.assertRaisesRegex(RegistryError, "INVALID_KNOWLEDGE_REQUIREMENTS"):
                acquisition_requirements([row], {REPO})

    def test_scope_and_mechanism_keep_recognition_distinct_from_support(self):
        files = fixture("worker", "other")
        files.update({"worker/routes.py": "", "other/service.proto": "", "protos/shared.proto": ""})
        reader = Reader(files)
        approved = registry()
        observed = discover(reader, approved)
        other, worker = observed["candidates"]
        changes, proof = selection(observed, {worker["id"]: "ACCEPT", other["id"]: "DEFER"})
        approved.update(changes, structuralProvenance=proof, approvals={"review": {"structuralReview": {
            "snapshotId": reader.snapshot_id, "decisions": {worker["id"]: "ACCEPT", other["id"]: "DEFER"},
        }}})
        coverage = {"inspectedUnits": 1, "eligibleUnits": None, "unresolvedUnits": 1}
        module = worker["ownership"]["moduleId"]
        query = {"repositoryId": REPO, "category": "api"}

        def forbidden(*_):
            self.fail("preflight must not execute extractors")

        adapters = [Adapter("fixture-python", "7", lambda path: path.suffix == ".py", forbidden, ("api",)),
                    Adapter("fixture-protobuf-format", "2", lambda path: path.suffix == ".proto",
                            forbidden, ("build",))]
        plan = assess_acquisition(reader, approved, [query, {**query, "scopeId": module},
                                                     {**query, "format": ".proto"},
                                                     {**query, "scopeId": module, "category": "verification"},
                                                     {**query, "scopeId": module, "category": "runtime"}],
                                  ownership=[[], []], coverage={"modules": {"worker": {"categories": {
                                      "api": coverage}}}}, adapters=adapters, roles=[])
        all_scopes, scoped, protocol, verification, runtime = plan["requirements"]
        scopes = {row["path"]: row for row in all_scopes["scopes"]}
        self.assertEqual(scopes["other"]["structureStatus"], "DEFERRED")
        self.assertEqual(scopes["other"]["status"], "UNSUPPORTED_CAPABILITY")
        self.assertEqual(scopes["worker"]["scopeId"], module)
        self.assertEqual(scoped["scopes"][0]["recordedCoverage"], coverage)
        self.assertEqual(scoped["scopes"][0]["mechanisms"], [{"id": "fixture-python", "version": "7"}])
        shared = protocol["scopes"][0]
        self.assertEqual((shared["observedUnits"], shared["matchedUnits"], shared["supportingUnits"]), (1, 1, 0))
        self.assertEqual(shared["samplePaths"], ["protos/shared.proto"])
        self.assertNotIn("recordedCoverage", shared)
        self.assertIn("COMBINED_MODE_REQUIRED", verification["scopes"][0]["reasons"])
        self.assertEqual(runtime["scopes"][0]["followUp"], "REQUEST_COVERAGE")
