"""Compatibility of canonical subsystem modules and their original import paths."""

import importlib
import pickle
import subprocess
import sys
import unittest
from unittest.mock import patch


MODULES = {
    "benchmarks": ("benchmark",),
    "orchestration": ("lifecycle", "queue", "runtime"),
    "acquisition": (
        "acquisition_library", "adaptive", "adaptive_execution", "angular",
        "build_delivery", "correlation", "declaration_support", "declarative",
        "extraction", "fastapi_static", "ingestion_plan", "investigation",
        "java_spring", "javascript_declarations", "mechanism_catalog",
        "mechanisms", "openapi", "openapi_declarations", "python_declarations",
    ),
    "proof": (
        "adaptive_verification", "go_grpc_proof", "node_grpc_proof", "source_witness", "verification",
    ),
    "providers": ("fixture_qualification", "model_codex", "model_ollama", "supervised_exchange"),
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
        from kge_v5.acquisition import ingestion_plan
        from kge_v5.orchestration import lifecycle, runtime
        from kge_v5.registry import RegistryError

        with patch("kge_v5.lifecycle.mechanism_fingerprint", return_value="patched"):
            self.assertEqual(lifecycle.mechanism_fingerprint(), "patched")
        with patch("kge_v5.acquisition.ingestion_plan._SCOPE_LIMIT", 7):
            legacy = importlib.import_module("kge_v5.ingestion_plan")
            self.assertEqual(legacy._SCOPE_LIMIT, 7)
            self.assertIs(legacy, ingestion_plan)
        self.assertIs(runtime.RegistryError, RegistryError)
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

    def test_proof_and_provider_legacy_patches_and_class_lookup(self):
        from kge_v5.execution import ModelProviderError
        from kge_v5.proof import verification
        from kge_v5.providers import fixture_qualification, model_codex, model_ollama, supervised_exchange

        with patch("kge_v5.model_codex._run") as transport:
            self.assertIs(model_codex._run, transport)
        with patch("kge_v5.providers.supervised_exchange.time", return_value=123):
            self.assertEqual(importlib.import_module("kge_v5.supervised_exchange").time(), 123)
        self.assertIs(model_codex.ModelProviderError, ModelProviderError)
        self.assertIs(model_ollama.ModelProviderError, ModelProviderError)
        self.assertIs(pickle.loads(b"ckge_v5.verification\nVerificationLedger\n."), verification.VerificationLedger)
        self.assertIs(pickle.loads(b"ckge_v5.fixture_qualification\nReportedUsage\n."),
                      fixture_qualification.ReportedUsage)
        self.assertIs(supervised_exchange.ReportedUsage, fixture_qualification.ReportedUsage)

    def test_standalone_proof_and_provider_imports_keep_publication_lazy(self):
        script = """
import sys
from kge_v5.proof import verification
from kge_v5.providers import model_codex, model_ollama, supervised_exchange

assert "kge_v5.publication" not in sys.modules
assert "kge_v5.orchestration.runtime" not in sys.modules
assert "kge_v5.cli_host" not in sys.modules
"""
        result = subprocess.run([sys.executable, "-B", "-c", script], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
