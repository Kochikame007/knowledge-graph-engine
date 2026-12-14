from copy import deepcopy
import json
import re
import tempfile
import unittest

from kge_v5.graph.explorer import explorer_payload, export_explorer, render_explorer
from kge_v5.sources.registry import RegistryError
from kge_v5.graph.query import GraphQuery
from kge_v5.graph.traces import TraversalTraceStore
from test_compiler import CompilerFixture
from test_context import ReadOnlyStore


class ExplorerTests(CompilerFixture, unittest.TestCase):
    def test_only_the_authorized_native_angular_invocation_exposes_selection_mode(self):
        graph = deepcopy(self.graph)
        call = next(edge for edge in graph["assertions"].values() if edge["type"] == "INVOKES")
        caller, target = call["from"], call["to"]
        call_id = call["id"]
        baseline = explorer_payload(graph, [caller, target], allowed=self.allow)
        call["angularHttpCaller"] = 1
        call["properties"] = {"selectionMode": "native-operator-reviewed", "internalReceipt": "opaque"}
        for order in ([caller, target], [target, caller]):
            approved = explorer_payload(graph, order, allowed=self.allow)
            record = approved["proof"][call_id]
            self.assertEqual(record.pop("selectionMode"), "native-operator-reviewed")
            self.assertNotIn("properties", record)
            self.assertEqual(record, baseline["proof"][call_id])
        for properties in ({}, {"selectionMode": "unknown"}, {"selectionMode": ["native-operator-reviewed"]}):
            changed = deepcopy(graph)
            changed["assertions"][call_id]["properties"] = properties
            self.assertEqual(explorer_payload(changed, [caller, target], allowed=self.allow), baseline)
        changed = deepcopy(graph)
        changed["assertions"][call_id].pop("angularHttpCaller")
        self.assertEqual(explorer_payload(changed, [caller, target], allowed=self.allow), baseline)
        changed = deepcopy(graph)
        changed["assertions"][call_id]["type"] = "CALLS"
        self.assertNotIn("selectionMode", explorer_payload(changed, [caller, target], allowed=self.allow)["proof"][call_id])
        for denied in (("assertion", call_id), *(("evidence", key) for key in call["evidenceIds"])):
            restricted = explorer_payload(graph, [caller, target], allowed=lambda kind, key: (kind, key) != denied)
            self.assertNotIn(call_id, restricted["proof"])

    def test_authorized_recorded_traversal_is_exported_with_assertion_filtering(self):
        store = ReadOnlyStore(self.graph)
        query = GraphQuery(self.graph, allowed=self.allow)
        api = query.discover("/accounts", kind="APIOperation")["items"][0]["id"]
        call = next(edge["id"] for edge in self.graph["assertions"].values() if edge["type"] == "INVOKES")
        with tempfile.TemporaryDirectory() as directory:
            traces = TraversalTraceStore(directory, store.enterprise)
            _, trace_id = traces.traverse(query, [api], actor="operator", policy=self.allow)
            inputs = {"service_actor": "service", "service_policy": self.allow,
                      "trace_store": traces, "trace_id": trace_id}
            output = export_explorer(store, ["journey:one"], actor="reader", policy=self.allow, **inputs)
            self.assertIn('"kind":"recorded"', output)
            self.assertIn(call, output)

            def restricted(actor, operation, scope):
                return not (operation == "explorer_assertion" and scope[-1] == call)

            output = export_explorer(store, ["journey:one"], actor="reader", policy=restricted, **inputs)
            self.assertNotIn(call, output)
    def test_canonical_views_show_owned_targets_and_expand_proof(self):
        payload = explorer_payload(self.graph, ["journey:one", "journey:two"], allowed=self.allow)
        self.assertEqual(payload["roots"], ["journey:one", "journey:two"])
        self.assertEqual(list(payload["views"]).count("appcode:shared"), 1)
        view = payload["views"]["app:consumer"]
        (summary,) = view["collapsed"]["summaries"]
        self.assertEqual(view["expanded"]["summaries"], [])
        (exact,) = view["expanded"]["exact"]
        self.assertEqual(exact["to"], summary["targetId"])
        self.assertEqual(summary["assertionIds"], [exact["assertionId"]])
        proof = payload["proof"][exact["assertionId"]]
        self.assertEqual(proof["evidence"][0]["path"], "consumer.py")
        self.assertEqual(payload["views"][exact["to"]]["concept"]["kind"], "APIOperation")
        self.assertIn(exact["assertionId"], payload["views"][exact["to"]]["crosslinks"]["incoming"])
        self.assertEqual(payload["views"]["repo:consumer"]["coverage"], "complete")
        with self.assertRaisesRegex(RegistryError, "^BUDGET_EXCEEDED$"):
            explorer_payload(self.graph, ["journey:one"], allowed=self.allow, max_bytes=1024)

    def test_restricted_export_omits_topology_evidence_and_trace(self):
        call = next(edge["id"] for edge in self.graph["assertions"].values() if edge["type"] == "INVOKES")
        hidden = {"app:provider", "repo:provider", "ev:provider", call}
        payload = explorer_payload(self.graph, ["journey:one"], allowed=lambda _, item: item not in hidden,
                                   trace=[call], trace_kind="recorded")
        self.assertIsNone(payload["trace"])
        html = render_explorer(payload)
        for item in hidden:
            self.assertNotIn(item, html)
        self.assertNotIn("provider.py", html)

    def test_snapshot_caps_are_section_specific_and_child_proof_is_authorized(self):
        root = "journey:one"
        complete = explorer_payload(self.graph, [root], allowed=self.allow)
        limited = explorer_payload(self.graph, [root], allowed=self.allow, max_views=1, section_limit=1)
        view = limited["views"][root]
        self.assertTrue(limited["truncated"])
        self.assertEqual(len(view["children"]), 1)
        self.assertEqual(view["limits"]["children"], len(complete["views"][root]["children"]) > 1)
        self.assertFalse(view["limits"]["engineering"])
        child = view["children"][0]
        target = child["concept"]["id"]
        self.assertNotIn(target, limited["views"])
        self.assertEqual(limited["nodes"][target]["id"], target)
        for edge_id in child["relationshipIds"]:
            self.assertEqual(limited["proof"][edge_id]["to"], target)
        for edge_id in child["relationshipIds"]:
            denied = explorer_payload(self.graph, [root], allowed=lambda _, key: key != edge_id)
            self.assertNotIn(edge_id, denied["proof"])

    def test_dependency_work_reports_incomplete_projection(self):
        query = GraphQuery(self.graph, allowed=self.allow)
        root = "journey:one"
        partial = query.expand(root, dependency_work=1)
        complete = query.expand(root)
        self.assertTrue(partial["dependencyLimited"])
        self.assertEqual(partial["children"], complete["children"])

    def test_connection_continuation_is_bound_to_direction_and_authorized_results(self):
        query = GraphQuery(self.graph, allowed=self.allow, cursor_key=b"reader")
        root = "app:consumer"
        expected = query.connections(root, limit=100)["items"]
        first = query.connections(root, limit=1)
        self.assertTrue(first["nextCursor"])
        cursor = first["nextCursor"]
        with self.assertRaisesRegex(ValueError, "INVALID_CURSOR"):
            query.connections(root, direction="incoming", limit=1, cursor=cursor)
        restricted = GraphQuery(self.graph, allowed=lambda _, key: key != expected[-1]["assertion"]["id"],
                                cursor_key=b"reader")
        with self.assertRaisesRegex(ValueError, "INVALID_CURSOR"):
            restricted.connections(root, limit=1, cursor=cursor)
        rows = first["items"]
        while cursor:
            page = query.connections(root, limit=1, cursor=cursor)
            rows.extend(page["items"])
            cursor = page["nextCursor"]
        self.assertEqual(rows, expected)

    def test_source_labels_are_inert_json_and_trace_has_origin_label(self):
        graph = deepcopy(self.graph)
        graph["concepts"]["journey:one"]["name"] = '</script><script>alert("fixture")</script>'
        call = next(edge["id"] for edge in graph["assertions"].values() if edge["type"] == "INVOKES")
        payload = explorer_payload(graph, ["journey:one"], allowed=self.allow,
                                   trace=[call], trace_kind="synthetic")
        html = render_explorer(payload)
        self.assertNotIn('</script><script>alert("fixture")', html)
        snapshot = re.search(r'id="explorer-data" type="application/json">([^<]*)</script>', html)[1]
        self.assertEqual(json.loads(snapshot)["trace"], {"kind": "synthetic", "assertionIds": [call]})
        self.assertIn('aria-label="Starting points"', html)
        self.assertIn('href="#content"', html)

    def test_export_authorizes_before_raw_graph_read(self):
        store = ReadOnlyStore(self.graph)
        with self.assertRaisesRegex(RegistryError, "^ACCESS_DENIED$"):
            export_explorer(store, ["journey:one"], actor="unknown", policy=lambda *_: False,
                            service_actor="internal", service_policy=lambda *_: True)
        self.assertEqual(store.reads, [])
