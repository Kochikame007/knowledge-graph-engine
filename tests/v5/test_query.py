import unittest

from kge_v5.graph.compiler import compile_graph
from kge_v5.graph.ontology import ModelError, build_model
from kge_v5.graph.query import GraphQuery, TraversalBudget
from test_compiler import CompilerFixture


class QueryTests(CompilerFixture, unittest.TestCase):
    def test_freshness_is_resolved_only_for_authorized_repository(self):
        seen = []

        def freshness(repository):
            seen.append(repository)
            return "stale"

        query = GraphQuery(self.graph, allowed=lambda *_: True, freshness=freshness)
        self.assertEqual(query.details(self.consumer)["freshness"], "stale")
        restricted = GraphQuery(self.graph, allowed=lambda kind, _: kind != "freshness", freshness=freshness)
        self.assertEqual(restricted.details(self.consumer)["freshness"], "unknown")
        self.assertEqual(seen, ["repo:consumer"])

    def setUp(self):
        super().setUp()
        self.query = GraphQuery(self.graph, allowed=self.allow, cursor_key=b"synthetic-key")
        self.consumer = self.query.discover("/accounts", kind="APIOperation")["items"][0]["id"]
        self.provider = self.query.discover("/eligibility", kind="APIOperation")["items"][0]["id"]

    def test_direct_api_and_journey_navigation_use_same_canonical_identity(self):
        selected = self.query.expand("journey:one")["children"][0]["concept"]
        shared = self.query.expand(selected["id"])["children"][0]["concept"]
        other = self.query.expand("journey:two")["children"][0]["concept"]
        self.assertEqual(shared, self.query.expand(other["id"])["children"][0]["concept"])
        applications = self.query.expand(shared["id"])["children"]
        app = next(row["concept"] for row in applications if row["concept"]["id"] == "app:consumer")
        self.assertEqual(self.query.expand(app["id"])["children"][0]["concept"]["id"], self.consumer)
        details = self.query.details(self.consumer)
        self.assertEqual(details["coverage"], "complete")
        self.assertEqual(details["evidence"][0]["path"], "consumer.py")

    def test_paths_and_reverse_impact_preserve_original_call_direction(self):
        paths = self.query.paths(self.consumer, self.provider)["paths"]
        self.assertEqual(len(paths), 1)
        self.assertEqual(paths[0]["directions"], ["outgoing", "outgoing"])
        result = self.query.impact(self.provider)
        call = next(edge for edge in result["assertions"] if edge["type"] == "INVOKES")
        self.assertTrue(call["to"].startswith("ref:"))
        self.assertEqual(call["resolvedTargetId"], self.provider)
        self.assertIn(self.consumer, {node["id"] for node in result["concepts"]})

    def test_cursor_is_bound_to_results_revision_and_policy(self):
        first = self.query.discover(kind="Application", limit=1)
        second = self.query.discover(kind="Application", limit=1, cursor=first["nextCursor"])
        self.assertNotEqual(first["items"], second["items"])
        filtered = GraphQuery(self.graph, allowed=lambda _, key: key != "app:provider",
                              cursor_key=b"synthetic-key")
        for query, kind in ((filtered, "Application"), (self.query, "Repository")):
            with self.assertRaisesRegex(ModelError, "^INVALID_CURSOR$"):
                query.discover(kind=kind, limit=1, cursor=first["nextCursor"])

    def test_bounded_dependency_cycles_return_unique_concepts(self):
        nodes = [{"id": "repo:r", "kind": "Repository"},
                 {"id": "symbol:a", "kind": "CodeSymbol"},
                 {"id": "symbol:b", "kind": "CodeSymbol"}]
        edges = [{"id": f"assert:{start}", "from": f"symbol:{start}", "type": "CALLS", "to": f"symbol:{end}",
                  "contributionId": "repo:r", "callSite": f"{start}:1"}
                 for start, end in (("a", "b"), ("b", "a"))]
        query = GraphQuery(compile_graph(build_model(nodes, edges)), allowed=self.allow)
        output = query.traverse(["symbol:a"], budget=TraversalBudget(depth=10))
        self.assertEqual([node["id"] for node in output["concepts"]], ["symbol:a", "symbol:b"])
        limited = query.traverse(["symbol:a"], budget=TraversalBudget(depth=10, nodes=1, work=1))
        self.assertTrue(limited["truncated"])
        self.assertEqual(limited["work"], 1)
        self.assertEqual(limited["assertions"], [])
