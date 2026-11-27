from copy import deepcopy
import json
import re
import tempfile
import unittest

from kge_v5.explorer import explorer_payload, export_explorer, render_explorer
from kge_v5.registry import RegistryError
from kge_v5.query import GraphQuery
from kge_v5.traces import TraversalTraceStore
from test_compiler import CompilerFixture
from test_context import ReadOnlyStore


class ExplorerTests(CompilerFixture, unittest.TestCase):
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
