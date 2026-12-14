import unittest

from kge_v5.graph.compiler import canonical_json, compile_graph, project
from kge_v5.graph.ontology import ModelError
from kge_v5.graph.reconcile import reconcile
from test_reconcile import MAPPING, REGISTRY, contribution


class CompilerFixture:
    def setUp(self):
        consumer = contribution("consumer", [
            {"kind": "api.operation", "method": "GET", "path": "/accounts", "handler": "accounts"},
            {"kind": "call.observed", "handler": "accounts", "serviceKey": "eligibility",
             "method": "POST", "path": "/eligibility", "callSite": "accounts:1"},
            {"kind": "build.property", "name": "java.version", "value": "21"},
        ])
        provider = contribution("provider", [
            {"kind": "api.operation", "method": "POST", "path": "/eligibility", "handler": "eligible"},
        ])
        self.model = reconcile(REGISTRY, {"repo:consumer": consumer, "repo:provider": provider},
                               provider_mappings=[MAPPING])
        self.graph = compile_graph(self.model)
        self.allow = lambda *_: True


class CompilerTests(CompilerFixture, unittest.TestCase):

    def test_compiler_indexes_are_stable_under_record_reordering(self):
        reordered = {**self.model}
        for group in ("concepts", "assertions", "bindings", "evidence"):
            reordered[group] = dict(reversed(list(self.model[group].items())))
        self.assertEqual(canonical_json(self.graph), canonical_json(compile_graph(reordered)))
        (call,) = [edge for edge in self.graph["assertions"].values() if edge["type"] == "INVOKES"]
        self.assertIn(call["id"], self.graph["indexes"]["forward"][call["from"]])
        self.assertIn(call["id"], self.graph["indexes"]["reverse"][call["to"]])
        self.assertIn({"kind": "assertions", "id": call["id"]}, self.graph["indexes"]["evidence"]["ev:consumer"])
        self.assertTrue(self.graph["revision"].startswith("rev:"))

    def test_expanding_route_replaces_dependency_summary_with_original_exact_assertion(self):
        closed = project(self.graph, "app:consumer", allowed=self.allow)
        route = closed["children"][0]["concept"]["id"]
        self.assertEqual(closed["dependencySummaries"][0]["count"], 1)
        opened = project(self.graph, "app:consumer", allowed=self.allow, expanded=[route])
        self.assertEqual(opened["dependencySummaries"], [])
        (edge,) = opened["exactDependencies"]
        self.assertEqual(closed["dependencySummaries"][0]["assertionIds"], [edge["assertionId"]])
        self.assertTrue(edge["originalTargetId"].startswith("ref:"))
        self.assertTrue(edge["to"].startswith("api:"))

    def test_restricted_topology_and_engineering_are_filtered_before_counts(self):
        view = project(self.graph, "app:consumer",
                       allowed=lambda kind, key: not (kind == "concept" and key.startswith("ref:")))
        self.assertEqual(view["dependencySummaries"], [])
        self.assertEqual(view["exactDependencies"], [])
        repo = project(self.graph, "repo:consumer", allowed=self.allow)
        self.assertEqual([item["name"] for item in repo["engineering"]], ["java.version"])
        denied = project(self.graph, "repo:consumer", allowed=lambda kind, _: kind != "evidence")
        self.assertEqual(denied["engineering"], [])

    def test_two_discoveries_reference_same_app_without_invented_app_relevance(self):
        one = project(self.graph, "discovery:one", allowed=self.allow)
        two = project(self.graph, "discovery:two", allowed=self.allow)
        self.assertEqual(one["children"][0]["concept"], two["children"][0]["concept"])
        self.assertEqual(one["confirmedRelevantApplications"], [])
        self.assertEqual(two["confirmedRelevantApplications"], [])

    def test_missing_evidence_rejects_candidate(self):
        with self.assertRaisesRegex(ModelError, "^EVIDENCE_MISSING$"):
            compile_graph({**self.model, "evidence": {}})
