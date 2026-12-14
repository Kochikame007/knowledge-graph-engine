"""Compatibility of canonical subsystem modules and their original import paths."""

import importlib
from pathlib import Path
import pickle
import subprocess
import sys
import unittest
from unittest.mock import patch


MODULES = {
    "benchmarks": ("benchmark",),
    "orchestration": ("freshness", "lifecycle", "queue", "runtime"),
    "acquisition": (
        "acquisition_library", "adaptive", "adaptive_execution", "angular",
        "build_delivery", "correlation", "declaration_support", "declarative",
        "extraction", "fastapi_static", "ingestion_plan", "investigation",
        "java_spring", "javascript_declarations", "mechanism_catalog",
        "mechanisms", "observations", "openapi", "openapi_declarations", "python_declarations",
    ),
    "proof": (
        "adaptive_verification", "go_grpc_proof", "node_grpc_proof", "source_witness", "verification",
    ),
    "providers": ("fixture_qualification", "model_ollama", "supervised_exchange"),
    "graph": (
        "compiler", "context", "engineering", "explorer", "git_audit", "knowledge_layout",
        "ontology", "publication", "query", "reconcile", "traces",
    ),
    "sources": ("evidence", "inventory", "onboarding", "registry", "source", "structure"),
}


class PackageBoundariesTest(unittest.TestCase):
    def test_legacy_imports_share_module_objects_in_both_import_orders(self):
        script = """
import importlib
import sys

legacy, canonical = sys.argv[1:]
first = importlib.import_module(legacy)
second = importlib.import_module(canonical)
assert first is second
assert sys.modules[legacy] is sys.modules[canonical]
parent, name = legacy.rsplit(".", 1)
assert getattr(importlib.import_module(parent), name) is second
"""
        for group, names in MODULES.items():
            for name in names:
                legacy = f"kge_v5.{name}"
                canonical = f"kge_v5.{group}.{name}"
                for paths in ((legacy, canonical), (canonical, legacy)):
                    with self.subTest(paths=paths):
                        result = subprocess.run([sys.executable, "-B", "-c", script, *paths],
                                                capture_output=True, text=True)
                        self.assertEqual(result.returncode, 0, result.stderr)

    def test_legacy_patch_locations_and_serialized_class_lookup(self):
        from kge_v5.acquisition import ingestion_plan, observations
        from kge_v5.orchestration import freshness, lifecycle, runtime
        from kge_v5.registry import RegistryError

        with patch("kge_v5.lifecycle.mechanism_fingerprint", return_value="patched"):
            self.assertEqual(lifecycle.mechanism_fingerprint(), "patched")
        with patch("kge_v5.acquisition.ingestion_plan._SCOPE_LIMIT", 7):
            legacy = importlib.import_module("kge_v5.ingestion_plan")
            self.assertEqual(legacy._SCOPE_LIMIT, 7)
            self.assertIs(legacy, ingestion_plan)
        self.assertIs(runtime.RegistryError, RegistryError)
        self.assertIs(pickle.loads(b"ckge_v5.observations\nObservationBatch\n."), observations.ObservationBatch)
        self.assertIs(pickle.loads(b"ckge_v5.freshness\nFreshnessOverlay\n."), freshness.FreshnessOverlay)
        self.assertIs(pickle.loads(b"ckge_v5.runtime\nIngestionRuntime\n."), runtime.IngestionRuntime)

    def test_cli_does_not_load_benchmark_or_test_modules(self):
        script = """
import sys
import kge_v5.__main__

assert not any(name.startswith("kge_v5.benchmark") for name in sys.modules)
assert not any(name.startswith(("test_", "tests.")) for name in sys.modules)
"""
        result = subprocess.run([sys.executable, "-B", "-c", script], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_standalone_services_do_not_import_cli_or_http_transports(self):
        script = """
import sys
from kge_v5.local_go import build_service as go
from kge_v5.local_intake import browser_session, build_service as intake
from kge_v5.local_java import build_service as java

assert browser_session.build_service is intake
assert 'kge_v5.entrypoints.cli.repo_graph' not in sys.modules
assert 'kge_v5.entrypoints.cli.go_graph' not in sys.modules
assert 'kge_v5.entrypoints.http.local_workspace' not in sys.modules
assert 'http.server' not in sys.modules
"""
        result = subprocess.run([sys.executable, "-B", "-c", script], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_legacy_browser_import_uses_current_transport(self):
        from kge_v5.entrypoints.http import local_workspace

        self.assertIs(importlib.import_module("kge_v5.local_intake.onboarding_browser"), local_workspace)

    def test_retired_standalone_intake_cli_import(self):
        self.assertIsNone(importlib.util.find_spec("kge_v5.local_intake.cli"))

    def test_retired_standalone_java_cli_import(self):
        self.assertIsNone(importlib.util.find_spec("kge_v5.local_java.cli"))

    def test_retired_standalone_go_cli_import(self):
        self.assertIsNone(importlib.util.find_spec("kge_v5.local_go.cli"))

    def test_proof_and_provider_legacy_patches_and_class_lookup(self):
        from kge_v5.execution import ModelProviderError
        from kge_v5.proof import verification
        from kge_v5.providers import fixture_qualification, model_ollama, supervised_exchange

        with patch("kge_v5.model_ollama.OllamaProvider._request") as transport:
            self.assertIs(model_ollama.OllamaProvider._request, transport)
        with patch("kge_v5.providers.supervised_exchange.time", return_value=123):
            self.assertEqual(importlib.import_module("kge_v5.supervised_exchange").time(), 123)
        self.assertIs(model_ollama.ModelProviderError, ModelProviderError)
        self.assertIs(pickle.loads(b"ckge_v5.verification\nVerificationLedger\n."), verification.VerificationLedger)
        self.assertIs(pickle.loads(b"ckge_v5.fixture_qualification\nReportedUsage\n."),
                      fixture_qualification.ReportedUsage)
        self.assertIs(supervised_exchange.ReportedUsage, fixture_qualification.ReportedUsage)

    def test_retired_provider_has_no_canonical_or_legacy_import(self):
        self.assertIsNone(importlib.util.find_spec("kge_v5.providers.model_codex"))
        self.assertIsNone(importlib.util.find_spec("kge_v5.model_codex"))

    def test_standalone_proof_and_provider_imports_keep_publication_lazy(self):
        script = """
import sys
from kge_v5.proof import verification
from kge_v5.providers import model_ollama, supervised_exchange

assert "kge_v5.publication" not in sys.modules
assert "kge_v5.graph.publication" not in sys.modules
assert "kge_v5.orchestration.runtime" not in sys.modules
assert "kge_v5.cli_host" not in sys.modules
"""
        result = subprocess.run([sys.executable, "-B", "-c", script], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_graph_and_source_legacy_patches_and_class_lookup(self):
        from kge_v5.graph import ontology, publication
        from kge_v5.sources import evidence, registry, source

        with patch("kge_v5.evidence._git") as read:
            self.assertIs(evidence._git, read)
        self.assertIs(source.RegistryError, registry.RegistryError)
        self.assertIs(publication.RegistryError, registry.RegistryError)
        self.assertIs(pickle.loads(b"ckge_v5.ontology\nModelError\n."), ontology.ModelError)
        self.assertIs(pickle.loads(b"ckge_v5.source\nSourceScope\n."), source.SourceScope)
        self.assertIs(pickle.loads(b"ckge_v5.publication\nRevisionStore\n."), publication.RevisionStore)

    def test_explorer_loads_the_graph_template_through_both_import_paths(self):
        from kge_v5.graph import explorer

        legacy = importlib.import_module("kge_v5.explorer")
        resource = Path(__file__).resolve().parents[2] / "kge_v5" / "graph" / "templates" / "explorer.html"
        self.assertEqual(legacy._TEMPLATE.resolve(), resource)
        expected = resource.read_text(encoding="utf-8").replace(
            "__KGE_EXPLORER_DATA__", explorer.render_data({}), 1)
        self.assertEqual(explorer.render_explorer({}), expected)
        with patch("kge_v5.explorer._TEMPLATE") as template:
            template.read_text.return_value = "__KGE_EXPLORER_DATA__"
            self.assertEqual(explorer.render_explorer({}), explorer.render_data({}))

    def test_publication_loads_verification_on_store_construction(self):
        script = """
import sys
from kge_v5.graph.publication import RevisionStore

assert "kge_v5.proof.verification" not in sys.modules
store = RevisionStore(".", "enterprise:fixture")
from kge_v5.proof.verification import VerificationLedger
assert type(store.verification_ledger) is VerificationLedger
"""
        result = subprocess.run([sys.executable, "-B", "-c", script], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
