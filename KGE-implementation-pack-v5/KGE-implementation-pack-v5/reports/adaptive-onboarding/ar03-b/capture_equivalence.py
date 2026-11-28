"""Capture exact extraction and publication records using the existing pinned fixture helpers."""

import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from kge_v5.evidence import SnapshotReader
from kge_v5.extraction import extract_snapshot
from kge_v5.registry import _load
from kge_v5.reconcile import prepare_contribution, reconcile
from kge_v5.compiler import compile_graph
from kge_v5.verification import VerificationLedger
from kge_v5.structure import discover
from test_end_to_end import evaluate_fixture
from test_extraction import ConsumerExtractionTests, CoverageTests
from test_source import ENTERPRISE, REPO, SourceFixture
from test_structure import fixture


class PinnedFixture(SourceFixture, unittest.TestCase):
    pass


def run(output):
    os.environ.update(GIT_AUTHOR_DATE="2025-01-01T00:00:00+00:00", GIT_COMMITTER_DATE="2025-01-01T00:00:00+00:00")
    cases = {}
    read_case = CoverageTests.extract
    selected = {
        "openapi": "test_openapi_handler_requires_compatible_generator_and_unique_override",
        "angular": "test_angular_client_requires_agreeing_approved_snapshot_environment_files",
        "fastapi": "test_fastapi_default_mount_joins_tracked_sources_and_withholds_conditional_mount",
    }
    for label, method in selected.items():
        collected = []

        def collect(test, files, **options):
            collected.append((files, options))
            return read_case(test, files, **options)

        with patch.object(CoverageTests, "extract", collect):
            result = unittest.TestResult()
            CoverageTests(method).run(result)
            assert result.wasSuccessful(), (result.errors, result.failures)
        cases.update({f"{label}-{index}": case for index, case in enumerate(collected)})
    captured = {}
    for name, (files, options) in {**cases, "structural": (fixture("worker"), {})}.items():
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for location, content in files.items():
                path = root / location
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8", newline="\n")
            case = PinnedFixture()
            case.fixture_path = root
            try:
                case.setUp()
                reader = SnapshotReader(case.known, case.scope, case.binding, actor="operator", policy=case.policy)
                registry = _load(case.known, ENTERPRISE)
                ledger = VerificationLedger(case.workspace / "ledger", ENTERPRISE)
                extraction = extract_snapshot(reader, ledger=ledger, **options)
                candidate = prepare_contribution(REPO, None, extraction, ledger=ledger, repository_scope=True)
                captured[name] = {"pin": case.commit, "extraction": extraction,
                                  "graph": compile_graph(reconcile(registry, {REPO: candidate}, ledger=ledger))}
                if name == "structural":
                    captured[name]["structure"] = discover(reader, registry)
            finally:
                case.doCleanups()
    case = ConsumerExtractionTests("test_static_maven_spring_workflow_and_nx_expectations")
    try:
        case.setUp()
        reader = SnapshotReader(case.known, case.scope, case.binding, actor="operator", policy=case.policy)
        captured["consumer-static"] = {"pin": case.commit, "extraction": extract_snapshot(reader)}
    finally:
        case.doCleanups()
    with TemporaryDirectory() as directory:
        result = evaluate_fixture(Path(directory))
    captured["composition"] = {key: result[key] for key in
                               ("graph", "context", "commits", "graphOrderEquivalent", "consumerFirstUnresolved")}
    with Path(output).open("x", encoding="utf-8") as stream:
        json.dump(captured, stream, sort_keys=True, separators=(",", ":"))
        stream.write("\n")


if __name__ == "__main__":
    run(sys.argv[1])
