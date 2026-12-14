import tempfile
import unittest
from pathlib import Path

from kge_v5.graph.knowledge_layout import KnowledgeLayout
from test_compiler import CompilerFixture
from test_context import ReadOnlyStore


class KnowledgeLayoutTests(CompilerFixture, unittest.TestCase):
    def test_published_graph_and_evidence_round_trip_preserves_authored_layout(self):
        store = ReadOnlyStore(self.graph)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            authored = {}
            for relative in ("manifest.yaml", "index.md", "log.md", "domain/rules.md", "config/scope.json"):
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                content = relative.encode("utf-8")
                path.write_bytes(content)
                authored[path] = content
            layout = KnowledgeLayout(root, store.enterprise)
            revision = layout.export(store, actor="operator", policy=self.allow)
            self.assertEqual(revision, self.graph["revision"])
            self.assertEqual(layout.export(store, actor="operator", policy=self.allow), revision)
            self.assertEqual(layout.read(actor="operator", policy=self.allow), self.graph)
            self.assertTrue((root / "knowledge" / "graph" / "active.json").is_file())
            self.assertEqual(len(list((root / "knowledge" / "sources").glob("*.json"))), 1)
            for path, content in authored.items():
                self.assertEqual(path.read_bytes(), content)
