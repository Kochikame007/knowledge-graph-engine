"""Independent warehouse fixture, published in both orders and graded offline."""

import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
from time import perf_counter
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from kge_v5.benchmarks.benchmark import score_cases
from kge_v5.graph.compiler import canonical_json
from kge_v5.sources.evidence import Locator, SnapshotReader
from kge_v5.acquisition.extraction import extract_snapshot
from kge_v5.graph.publication import RevisionStore
from kge_v5.graph.query import GraphQuery
from kge_v5.graph.reconcile import prepare_contribution, stage_contribution
from kge_v5.sources.registry import approve_registry, setup
from kge_v5.sources.source import LocalBinding, approve_source_scope, propose_source_scope
from test_end_to_end import ENTERPRISE, FIXTURE, _fixture_git, _policy


def _observe(graph):
    concepts = graph["concepts"]
    facts = set()
    for concept in concepts.values():
        if concept["kind"] == "APIOperation":
            properties = concept["properties"]
            facts.add(("api", f"{concept['ownerId']} {properties['method']} {properties['path']}"))
        if concept["kind"] == "EntryPointGroup":
            facts.add(("identity", f"{concept['ownerId']} owns {concept['name']}"))
    for binding in graph["bindings"].values():
        reference = concepts[binding["referenceId"]]["properties"]["serviceKey"]
        facts.add(("binding", f"{reference} -> {concepts[binding['apiId']]['ownerId']}"))
    for edge in graph["assertions"].values():
        if edge["type"] == "NEEDS":
            facts.add(("delivery", f"{concepts[edge['from']]['name']} -> {concepts[edge['to']]['name']}"))
    for records in graph["engineering"].values():
        for fact in records:
            if fact["kind"] == "config.declared":
                facts.add(("configuration", f"{fact['name']}={fact['default']}"))
            if fact["kind"] == "build.maven-project":
                facts.add(("build", ":".join(str(fact[key]) for key in ("groupId", "artifactId", "version"))))
    return facts


def _retrieve(reader, preferred, *, read_budget=2):
    started = perf_counter()
    paths = sorted(item["path"] for item in reader.inventory["files"] if item["path"].startswith("stock/"))
    choices = [*dict.fromkeys((*preferred, *paths))]
    reads = bytes_read = 0
    result = None
    for path in choices[:read_budget]:
        source = reader.read(Locator(path))
        reads += 1
        bytes_read += len(source.encode("utf-8"))
        route = re.search(r'@\w+\.get\("/stock"\)\s*def\s+(\w+)\s*\(', source)
        if route:
            result = {"path": path, "symbol": route[1]}
            break
    return {"result": result, "reads": reads, "bytesRead": bytes_read, "readBudget": read_budget,
            "elapsedMs": round((perf_counter() - started) * 1000, 2)}


def run_warehouse(workspace):
    started = perf_counter()
    knowledge = workspace / "knowledge"
    knowledge.mkdir()
    names = ("picking", "stock", "backup")
    apps = [{"id": f"app:{name}", "name": name, "appCodeId": "appcode:warehouse"} for name in names]
    repos = ("repo:picking", "repo:inventory")
    delta = setup(knowledge, {"enterpriseId": ENTERPRISE, "applications": apps,
                             "appCodes": [{"id": "appcode:warehouse", "code": "704"}],
                             "repositories": [{"id": repo, "name": repo, "appCodeId": "appcode:warehouse"}
                                              for repo in repos],
                             "modules": [{"id": f"module:{name}", "name": name, "repositoryId": repos[1],
                                          "sourcePath": name, "applicationId": "app:" + name}
                                         for name in ("stock", "backup")],
                             "providerMappings": [{"serviceKey": "warehouse-stock", "applicationId": "app:stock"}]},
                  actor="operator", policy=_policy)
    registry = approve_registry(knowledge, delta, delta["digest"], actor="reviewer", policy=_policy)
    readers, scopes = {}, {}
    for repo, name in zip(repos, ("consumer", "provider"), strict=True):
        root = workspace / name
        commit = _fixture_git(root, "remediation/warehouse-" + name)
        proposal = propose_source_scope(knowledge, ENTERPRISE, repo, commit, actor="operator", policy=_policy)
        scopes[repo] = approve_source_scope(knowledge, proposal, proposal["digest"], actor="reviewer", policy=_policy)
        readers[repo] = SnapshotReader(knowledge, scopes[repo], LocalBinding(repo, root),
                                       actor="operator", policy=_policy)

    def governed(order, folder):
        store = RevisionStore(workspace / folder, ENTERPRISE)
        carried, base = {}, None
        for index, repo in enumerate(order):
            modules = {"stock": "app:stock", "backup": "app:backup"} if repo == repos[1] else {}
            extraction = extract_snapshot(readers[repo], module_paths=modules, ledger=store.verification_ledger)
            change = prepare_contribution(repo, None if modules else "app:picking", extraction,
                                          module_applications=modules, ledger=store.verification_ledger)
            step = stage_contribution(registry, carried, change, ledger=store.verification_ledger)
            carried = step["contributions"]
            staged = store.propose(step["model"], scopes[repo], base_revision=base,
                                   actor="operator", policy=_policy, contributions=carried, registry=registry)
            store.approve(staged["id"], staged["digest"], actor="reviewer", policy=_policy)
            base = store.publish(staged["id"], actor="publisher", policy=_policy)["revision"]
            if index == 0:
                first = store.published(actor="reader", policy=_policy)
        return first, store.published(actor="reader", policy=_policy)

    consumer, graph = governed(repos, "forward")
    _, reverse = governed(repos[::-1], "reverse")
    expected = json.loads((FIXTURE / "remediation/warehouse-expected.json").read_text(encoding="utf-8"))
    bindings = graph["bindings"].values()
    query = GraphQuery(graph, allowed=lambda *_: True)
    route = next(item for item in query.discover("/stock", kind="APIOperation")["items"]
                 if item["ownerId"] == "app:stock")
    locator_hints = [item["path"] for item in query.details(route["id"])["evidence"]]
    evidence = [hashlib.sha256(readers[record["repositoryId"]].read(Locator(record["path"])).encode()).hexdigest()
                == record["contentDigest"] for record in graph["evidence"].values()]
    checks = [
        any(item["kind"] == "APIOperation" and item["properties"]["path"] == "/stock"
            for item in consumer["concepts"].values()),
        any(graph["concepts"][item["apiId"]]["ownerId"] == "app:backup" for item in bindings),
        "executionStatus" in canonical_json(graph),
        graph["coverage"][repos[1]] != "partial",
    ]
    report = score_cases({tuple(row) for row in expected["facts"]}, _observe(graph), evidence_checked=evidence,
                         duration_ms=round((perf_counter() - started) * 1000, 2))
    trials = {"sourceOnly": _retrieve(readers[repos[1]], []),
              "withGraph": _retrieve(readers[repos[1]], locator_hints)}
    return {**report, "commits": {repo: scope.commit for repo, scope in scopes.items()},
            "revision": graph["revision"], "mode": "deterministic", "maxFilesPerRepository": 500,
            "adapterVersions": graph["coverageReports"][repos[0]]["adapterVersions"],
            "orderEquivalent": reverse == graph, "consumerUnresolved": bool(consumer["unresolvedReferences"]),
            "negativeFailures": [case for case, failed in zip(expected["negative"], checks, strict=True) if failed],
            "retrievalTrials": trials, "retrievalExpected": expected["retrieval"],
            "retrievalContextBytes": len(canonical_json(locator_hints).encode("utf-8"))}


class WarehouseBenchmark(unittest.TestCase):
    def test_independent_static_facts_and_negative_cases(self):
        with tempfile.TemporaryDirectory() as directory:
            result = run_warehouse(Path(directory).resolve())
        self.assertTrue(result["orderEquivalent"])
        self.assertTrue(result["consumerUnresolved"])
        self.assertFalse(result["negativeFailures"])
        self.assertEqual(result["evidence"]["accuracy"], 1.0)
        self.assertTrue(all(row["recall"] == row["precision"] == 1.0 for row in result["facts"].values()))
        self.assertTrue(all(row["result"] == result["retrievalExpected"] for row in result["retrievalTrials"].values()))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        print(json.dumps(run_warehouse(Path(directory).resolve()), indent=2))
