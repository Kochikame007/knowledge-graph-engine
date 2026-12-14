import unittest

from kge_v5.graph.compiler import compile_graph
from kge_v5.graph.ontology import ModelError
from kge_v5.graph.query import GraphQuery
from kge_v5.graph.reconcile import prepare_contribution, reconcile, stage_contribution


REGISTRY = {
    "enterpriseId": "enterprise:fixture",
    "journeys": [{"id": "journey:one", "discoveryRefs": ["discovery:one"]},
                 {"id": "journey:two", "discoveryRefs": ["discovery:two"]}],
    "discoveries": [{"id": "discovery:one", "appCodeRefs": ["appcode:shared"]},
                    {"id": "discovery:two", "appCodeRefs": ["appcode:shared"]}],
    "appCodes": [{"id": "appcode:shared", "code": "001"}],
    "applications": [{"id": f"app:{name}", "appCodeId": "appcode:shared"}
                     for name in ("consumer", "provider", "other")],
    "repositories": [{"id": f"repo:{name}", "appCodeId": "appcode:shared"}
                     for name in ("consumer", "provider", "other")],
}
MAPPING = {"serviceKey": "eligibility", "applicationId": "app:provider", "approvalId": "approval:one"}
REGISTRY["providerMappings"] = [MAPPING]
REGISTRY["approvals"] = {"one": {"changes": {"providerMappings": [
    {"serviceKey": "eligibility", "applicationId": "app:provider"}
]}}}


def contribution(name, facts, *, incomplete=False, standalone=False):
    evidence_id, snapshot_id, repository = f"ev:{name}", f"snap:{name}", f"repo:{name}"
    extraction = {
        "snapshotId": snapshot_id,
        "candidates": [{**item, "evidenceIds": [evidence_id]} for item in facts],
        "evidence": {evidence_id: {"path": f"{name}.py", "repositoryId": repository, "snapshotId": snapshot_id}},
        "coverage": [{"state": "INSPECTED"}], "truncated": incomplete,
    }
    return prepare_contribution(repository, None if standalone else f"app:{name}", extraction,
                                repository_scope=standalone)


class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.consumer = contribution("consumer", [
            {"kind": "call.observed", "handler": "accounts", "serviceKey": "eligibility",
             "method": "POST", "path": "/eligibility", "callSite": "accounts:client:1"},
        ])
        self.route = {"kind": "api.operation", "method": "POST", "path": "/eligibility", "handler": "eligible"}
        self.provider = contribution("provider", [self.route])
        self.other = contribution("other", [self.route])

    def test_consumer_and_provider_order_resolves_same_graph_without_rewriting_evidence(self):
        first = stage_contribution(REGISTRY, {}, self.consumer, provider_mappings=[MAPPING])
        self.assertEqual(first["model"]["unresolvedReferences"][0]["state"], "unresolved")
        self.assertFalse(any(item["kind"] == "APIOperation" for item in first["model"]["concepts"].values()))
        combined = stage_contribution(REGISTRY, first["contributions"], self.provider, provider_mappings=[MAPPING])
        reverse = stage_contribution(REGISTRY, {}, self.provider, provider_mappings=[MAPPING])
        reverse = stage_contribution(REGISTRY, reverse["contributions"], self.consumer, provider_mappings=[MAPPING])
        self.assertEqual(combined["model"], reverse["model"])
        self.assertEqual(len(combined["model"]["bindings"]), 1)
        (call,) = [edge for edge in combined["model"]["assertions"].values() if edge["type"] == "INVOKES"]
        self.assertTrue(call["to"].startswith("ref:"))
        self.assertEqual(call["evidenceIds"], ["ev:consumer"])
        self.assertEqual(len([item for item in combined["model"]["concepts"].values()
                              if item["kind"] == "AppCode"]), 1)

    def test_standalone_provider_requires_review_and_exact_matching_source(self):
        mapping = {"serviceKey": "eligibility", "repositoryId": "repo:provider"}
        registry = {**REGISTRY, "repositories": [
            {"id": f"repo:{name}", "ownershipMode": "repository"} for name in ("consumer", "provider")
        ], "providerMappings": [], "approvals": {}}
        consumer = contribution("consumer", [
            {"kind": "api.reference", "path": "/eligibility", "method": "POST", "serviceKey": "eligibility"},
        ], standalone=True)
        provider = contribution("provider", [self.route], standalone=True)
        existing = {"repo:provider": provider, "repo:consumer": consumer}
        self.assertEqual(reconcile(registry, existing)["bindings"], {})
        pending = {**registry, "providerMappings": [{**mapping, "approvalId": "approval:one"}]}
        with self.assertRaisesRegex(ModelError, "MAPPING_APPROVAL_REQUIRED"):
            reconcile(pending, existing)
        reviewed = {**pending, "approvals": {"one": {"changes": {"providerMappings": [mapping]}}}}
        self.assertEqual(reconcile(reviewed, {"repo:consumer": consumer})["bindings"], {})
        bound = reconcile(reviewed, existing)
        binding, = bound["bindings"].values()
        self.assertEqual(bound["concepts"][binding["apiId"]]["ownerId"], "repo:provider")
        self.assertEqual(bound, reconcile(reviewed, {"repo:consumer": consumer, "repo:provider": provider}))

    def test_competing_mapping_is_ambiguous_and_identical_route_in_other_app_is_distinct(self):
        contributions = {entry["repositoryId"]: entry for entry in (self.consumer, self.provider, self.other)}
        chosen = reconcile(REGISTRY, contributions, provider_mappings=[MAPPING])
        self.assertEqual(len([item for item in chosen["concepts"].values() if item["kind"] == "APIOperation"]), 2)
        binding, = chosen["bindings"].values()
        self.assertEqual(chosen["concepts"][binding["apiId"]]["ownerId"], "app:provider")
        alternative = {**MAPPING, "applicationId": "app:other", "approvalId": "approval:two"}
        with self.assertRaisesRegex(ModelError, "^MAPPING_APPROVAL_REQUIRED$"):
            reconcile(REGISTRY, contributions, provider_mappings=[MAPPING, alternative])
        reviewed = {**REGISTRY, "providerMappings": [MAPPING, alternative], "approvals": {
            **REGISTRY["approvals"], "two": {"changes": {"providerMappings": [
                {"serviceKey": "eligibility", "applicationId": "app:other"}
            ]}},
        }}
        ambiguous = reconcile(reviewed, contributions)
        self.assertEqual(ambiguous["unresolvedReferences"][0]["state"], "ambiguous")
        self.assertEqual(ambiguous["bindings"], {})

    def test_partial_refresh_preserves_older_facts_and_other_repository(self):
        existing = {"repo:consumer": self.consumer, "repo:provider": self.provider}
        partial = stage_contribution(REGISTRY, existing, contribution("consumer", [], incomplete=True))
        self.assertEqual(partial["diff"]["concepts"]["retired"], [])
        self.assertEqual(partial["contributions"]["repo:provider"], self.provider)
        full = stage_contribution(REGISTRY, existing, contribution("consumer", []))
        self.assertTrue(full["diff"]["concepts"]["retired"])
        self.assertTrue(all(full["model"]["concepts"][item["id"]] == item for item in self.provider["concepts"]))

    def test_bad_evidence_or_foreign_owned_records_are_rejected(self):
        malicious = {**self.consumer, "concepts": [{**self.consumer["concepts"][0],
                                                  "contributionId": "repo:provider"}]}
        with self.assertRaisesRegex(ModelError, "^CONTRIBUTION_CONFLICT$"):
            reconcile(REGISTRY, {"repo:consumer": malicious})
        with self.assertRaisesRegex(ModelError, "^EVIDENCE_MISSING$"):
            reconcile(REGISTRY, {"repo:consumer": {**self.consumer, "evidence": {}}})

    def test_reviewed_alias_survives_staging_and_retired_ids_cannot_be_reused(self):
        api = next(item["id"] for item in self.provider["concepts"] if item["kind"] == "APIOperation")
        alias = {"alias": "api:old-provider", "conceptId": api, "approvalId": "approval:rename"}
        initial = stage_contribution(REGISTRY, {}, {**self.provider, "aliases": [alias]})
        updated = stage_contribution(REGISTRY, initial["contributions"], self.provider)
        query = GraphQuery(compile_graph(updated["model"]), allowed=lambda *_: True)
        self.assertEqual(query.get(alias["alias"])["id"], api)
        retired = stage_contribution(REGISTRY, updated["contributions"], contribution("provider", []))
        self.assertIn(api, retired["model"]["tombstones"])
        self.assertIn(alias["alias"], retired["model"]["tombstones"])
        with self.assertRaisesRegex(ModelError, "^RETIRED_ID_REUSED$"):
            stage_contribution(REGISTRY, retired["contributions"], self.provider)

    def test_forged_review_cannot_promote_route_test_or_configuration(self):
        repo, snap, evidence_id = "repo:consumer", "snap:consumer", "ev:consumer"
        evidence = {evidence_id: {"snapshotId": snap, "repositoryId": repo, "path": "test_consumer.py"}}
        extraction = {"snapshotId": snap, "candidates": [], "evidence": {}, "coverage": [], "truncated": False}
        reviewed = {
            "repositoryId": repo, "snapshotId": snap, "evidence": evidence,
            "candidates": [
                {"id": "candidate:test", "kind": "test.declared",
                 "fact": {"symbol": "test_accounts", "status": "passed"}, "evidenceIds": [evidence_id]},
                {"id": "candidate:config", "kind": "configuration.binding",
                 "fact": {"name": "accounts.enabled"}, "evidenceIds": [evidence_id]},
                {"id": "candidate:invented", "kind": "api.operation",
                 "fact": {"method": "GET", "path": "/invented", "handler": "invented"},
                 "evidenceIds": [evidence_id]},
            ],
            "verification": [{"candidateId": name, "outcome": "supported"}
                             for name in ("candidate:test", "candidate:config", "candidate:invented")],
        }
        with self.assertRaisesRegex(ModelError, "^VERIFICATION_REQUIRED$"):
            prepare_contribution(repo, "app:consumer", extraction, reviewed=reviewed)
