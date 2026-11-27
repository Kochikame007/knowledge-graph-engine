"""Executable V5 consumer/provider fixture and public-safe benchmark report."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
from time import perf_counter
import unittest

from kge_v5.agents import RoleAdapter, run_roles
from kge_v5.benchmark import score_cases
from kge_v5.compiler import canonical_json, compile_graph
from kge_v5.context import ContextBudget, ContextRequest, HarnessContext
from kge_v5.evidence import Locator, SnapshotReader
from kge_v5.onboarding import SourceOnboarding
from kge_v5.publication import RevisionStore
from kge_v5.query import GraphQuery, TraversalBudget
from kge_v5.queue import IngestionQueue
from kge_v5.reconcile import stage_contribution
from kge_v5.registry import approve_registry, setup
from kge_v5.runtime import IngestionRuntime
from kge_v5.source import LocalBinding, propose_source_scope


FIXTURE = (Path(__file__).resolve().parents[2]
           / "KGE-implementation-pack-v5/KGE-implementation-pack-v5/fixtures")
ENTERPRISE = "enterprise:benchmark"
ROUTE = "src/main/java/demo/AccountsController.java"
CLIENT = "src/main/java/demo/EligibilityClient.java"
PROVIDER = "src/main/java/demo/EligibilityController.java"
_CATEGORIES = {
    "interface": {"F01", "F03", "F05", "F06"},
    "behavior": {"F02", "F04"},
    "engineering": {"F07", "F08", "F09", "F10"},
    "enterprise": {"F11"},
}


def _fixture_git(root, name):
    root.mkdir()
    for original in sorted((FIXTURE / name).rglob("*")):
        if original.is_file():
            target = root / original.relative_to(FIXTURE / name)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(original.read_bytes().replace(b"\r\n", b"\n"))
    env = {**os.environ, "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z",
           "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"}

    def run(*args):
        result = subprocess.run(["git", "-C", str(root), *args], check=True, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return result.stdout.decode().strip()

    run("init", "--quiet", "--object-format=sha1")
    run("config", "core.autocrlf", "false")
    run("config", "user.name", "V5 fixture")
    run("config", "user.email", "fixture@example.invalid")
    run("config", "commit.gpgsign", "false")
    run("config", "core.hooksPath", str(root.parent / "disabled-hooks"))
    run("add", "--force", ".")
    run("commit", "--quiet", "-m", f"V5 {name} fixture")
    return run("rev-parse", "HEAD")


def _policy(actor, operation, scope):
    permissions = {
        "approve_registry": "reviewer", "approve_source_scope": "reviewer",
        "approve_change": "reviewer", "publish_change": "publisher",
        "publish_source_revision": "publisher", "read_revision": "reader",
        "request_context": "harness", "read_publication_history": "operator",
        "review_change": "operator", "propose_registry": "operator",
        "propose_source_scope": "operator", "read_local_source": "operator",
        "model_egress": "operator", "generate_candidates": "operator",
        "verify_candidates": "operator", "include_registry_revision": "operator",
        "stage_change": "operator", "plan_ingestion": "operator",
        "queue_approved_source": "operator", "run_ingestion": "operator",
        "bind_local_source": "operator", "resume_source_onboarding": "operator",
    }
    if operation.startswith("harness_"):
        return actor == "harness" and scope[1] == "discovery:switch"
    return permissions.get(operation) == actor


def _fake_generate(request):
    evidence = request["source"][0]
    if request["repositoryId"] == "repo:provider":
        return [{"kind": "condition.observed", "repositoryId": request["repositoryId"],
                 "fact": {"handler": "eligible", "condition": "invoked", "outcome": "true"},
                 "evidenceIds": [evidence["evidenceId"]]}]
    if "client.eligible()" not in evidence["text"]:
        return []
    facts = [("call.observed", {"handler": "accounts", "serviceKey": "switch-provider", "method": "POST",
                                "path": "/eligibility", "callSite": "accounts:eligible", "condition": "enabled"})]
    for condition, outcome in [("disabled", "DDA_ONLY"), ("denied", "DDA_ONLY"),
                               ("error", "DDA_ONLY"), ("allowed", "DDA_AND_SDS")]:
        facts.append(("fallback.observed", {"handler": "accounts", "condition": condition, "fallback": outcome}))
    return [{"kind": kind, "repositoryId": request["repositoryId"], "fact": fact,
             "evidenceIds": [evidence["evidenceId"]]} for kind, fact in facts]


def _fake_verify(request):
    text = request["source"][0]["text"]
    candidate = request["candidate"]
    fact = candidate["fact"]
    if candidate["kind"] == "call.observed":
        supported = 'if (!enabled) return "DDA_ONLY";' in text and "client.eligible()" in text
    elif candidate["kind"] == "condition.observed":
        supported = "boolean eligible() { return true; }" in text and fact.get("outcome") == "true"
    else:
        snippets = {
            "disabled": 'if (!enabled) return "DDA_ONLY";',
            "denied": ': "DDA_ONLY";', "allowed": '? "DDA_AND_SDS"',
            "error": 'catch (RuntimeException ex) { return "DDA_ONLY"; }',
        }
        expected = "DDA_AND_SDS" if fact.get("condition") == "allowed" else "DDA_ONLY"
        snippet = snippets.get(fact.get("condition"))
        supported = snippet is not None and snippet in text and fact.get("fallback") == expected
    return {"outcome": "supported" if supported else "insufficient"}


def _observed(graph):
    api = {(item.get("ownerId"), item["properties"]["method"], item["properties"]["path"]): item["id"]
           for item in graph["concepts"].values() if item["kind"] == "APIOperation"}
    calls = [edge for edge in graph["assertions"].values() if edge["type"] == "INVOKES"]
    branches = {(item["properties"]["condition"], item["properties"]["outcome"])
                for item in graph["concepts"].values() if item["kind"] == "BusinessRule"
                and item["contributionId"] == "repo:consumer"}
    declarations = graph["engineering"].get("repo:consumer", [])
    by_kind = {}
    for item in declarations:
        by_kind.setdefault(item["kind"], []).append(item)
    checks = {
        "F01": ("app:consumer", "GET", "/accounts") in api,
        "F02": len(calls) == 1 and calls[0].get("properties", {}).get("condition") == "enabled",
        "F03": any(item["kind"] == "ExternalReference"
                   and item["properties"] == {"method": "POST", "path": "/eligibility", "version": "",
                                              "serviceKey": "switch-provider"}
                   for item in graph["concepts"].values()),
        "F04": branches == {("disabled", "DDA_ONLY"), ("denied", "DDA_ONLY"), ("error", "DDA_ONLY"),
                            ("allowed", "DDA_AND_SDS")},
        "F05": ("app:provider", "POST", "/eligibility") in api
        and any(item.get("properties", {}).get("outcome") == "true" for item in graph["concepts"].values()
                if item["kind"] == "BusinessRule" and item["contributionId"] == "repo:provider"),
        "F06": len(graph["bindings"]) == 1,
        "F07": {item["name"] for item in by_kind.get("config.binding", [])}
        == {"switch.eligibility.enabled", "switch.eligibility.url"}
        and any(item["profile"] == "dev" and item["default"] == "false"
                for item in by_kind.get("config.declared", []) if item["name"] == "switch.eligibility.enabled"),
        "F08": any(item["artifactId"] == "spring-boot-starter-web" and item["declaredVersion"] is None
                   for item in by_kind.get("dependency.maven.declared", [])),
        "F09": any(item["name"] == "package" and item["needs"] == ["test"]
                   for item in by_kind.get("pipeline.job.declared", [])),
        "F10": {item["name"] for item in by_kind.get("build.project-target", [])} == {"build", "test"}
        and any(item["name"] == "@angular/core" and item["range"] == "^17.0.0"
                for item in by_kind.get("dependency.npm.declared", [])),
        "F11": sum(item["type"] == "PARTICIPATES" and item["to"] == "appcode:shared"
                   for item in graph["assertions"].values()) == 2,
    }
    observed = {(group, fact) for group, facts in _CATEGORIES.items() for fact in facts if checks[fact]}
    expected_routes = {("app:consumer", "GET", "/accounts"), ("app:provider", "POST", "/eligibility")}
    for owner, method, path in set(api) - expected_routes:
        observed.add(("interface", f"unexpected route {owner} {method} {path}"))
    if len(calls) > 1:
        observed.add(("behavior", "unexpected invocation"))
    if any(item.get("properties", {}).get("status") in ("PASSED", "FAILED", "passed", "failed")
           for item in graph["concepts"].values() if item["kind"] == "Test"):
        observed.add(("behavior", "unsupported test execution result"))
    return observed


def _source_only(readers, registry):
    """Independent check over the same pinned, redacted source and approved context."""
    consumer, provider = readers["repo:consumer"], readers["repo:provider"]

    def source(path):
        return consumer.read(Locator(path))

    controller = source(ROUTE)
    feign = source(CLIENT)
    pom = source("pom.xml")
    ui_package = json.loads(source("ui/package.json"))
    ui_project = json.loads(source("ui/project.json"))
    workflow = source(".github/workflows/build.yml")
    checks = {
        "F01": '@GetMapping("/accounts") public String accounts()' in controller,
        "F02": controller.index("if (!enabled)") < controller.index("client.eligible()"),
        "F03": 'name="switch-provider"' in feign and '@PostMapping("/eligibility")' in feign,
        "F04": all(snippet in controller for snippet in (
            'if (!enabled) return "DDA_ONLY";', '? "DDA_AND_SDS" : "DDA_ONLY"',
            'catch (RuntimeException ex) { return "DDA_ONLY"; }',
        )),
        "F05": '@PostMapping("/eligibility") public boolean eligible() { return true; }'
        in provider.read(Locator(PROVIDER)),
        "F06": False,  # The source-only run cannot observe how KGE bound the reference.
        "F07": all((
            "${switch.eligibility.enabled:true}" in controller, "${switch.eligibility.url}" in feign,
            "switch.eligibility.enabled=false" in source("src/main/resources/application-dev.properties"),
            "switch.eligibility.timeout=5000" in source("src/main/resources/application.properties"),
            "switch.eligibility.timeout" not in controller + feign,
        )),
        "F08": "<artifactId>spring-boot-starter-web</artifactId></dependency>" in pom
        and "<java.version>21</java.version>" in pom,
        "F09": "  package:\n    needs: test" in workflow,
        "F10": set(ui_project["targets"]) == {"build", "test"}
        and ui_package["dependencies"]["@angular/core"] == "^17.0.0",
        "F11": sum("appcode:shared" in item["appCodeRefs"] for item in registry["discoveries"]) == 2,
    }
    return {(group, fact) for group, facts in _CATEGORIES.items() for fact in facts if checks[fact]}


def evaluate_fixture(workspace):
    begin = perf_counter()
    knowledge = workspace / "knowledge"
    knowledge.mkdir()
    registry_plan = setup(knowledge, {
        "enterpriseId": ENTERPRISE,
        "journeys": [{"id": f"journey:{name}", "name": name, "discoveryRefs": [f"discovery:{name}"]}
                     for name in ("switch", "shared")],
        "discoveries": [{"id": f"discovery:{name}", "name": name, "appCodeRefs": ["appcode:shared"]}
                        for name in ("switch", "shared")],
        "appCodes": [{"id": "appcode:shared", "code": "001"}],
        "applications": [{"id": f"app:{name}", "name": name, "appCodeId": "appcode:shared"}
                         for name in ("consumer", "provider")],
        "repositories": [{"id": f"repo:{name}", "name": name, "appCodeId": "appcode:shared"}
                         for name in ("consumer", "provider")],
        "providerMappings": [{"serviceKey": "switch-provider", "applicationId": "app:provider"}],
        "modules": [{"id": f"module:{name}", "name": name, "applicationId": f"app:{name}",
                     "repositoryId": f"repo:{name}", "sourcePath": "."} for name in ("consumer", "provider")],
    }, actor="operator", policy=_policy)
    registry = approve_registry(knowledge, registry_plan, registry_plan["digest"], actor="reviewer", policy=_policy)
    onboarding = SourceOnboarding(knowledge, workspace / "machine-state", ENTERPRISE)
    approvals, scopes, readers = [], {}, {}
    for name in ("consumer", "provider"):
        root = workspace / name
        commit = _fixture_git(root, name)
        repository_id = f"repo:{name}"
        requested = propose_source_scope(knowledge, ENTERPRISE, repository_id, commit,
                                          actor="operator", policy=_policy)
        onboarding.bind(LocalBinding(repository_id, root), actor="operator", policy=_policy)
        approvals.append(onboarding.approve(requested, requested["digest"], actor="reviewer", policy=_policy))
        scope, binding = onboarding.resume(approvals[-1], actor="operator", policy=_policy)
        scopes[repository_id] = scope
        reader = SnapshotReader(knowledge, scope, binding,
                                actor="operator", policy=_policy)
        readers[repository_id] = reader
    store = RevisionStore(workspace / "runtime", ENTERPRISE)
    queue = IngestionQueue(workspace / "queue", knowledge, ENTERPRISE, store)
    runtime = IngestionRuntime(onboarding, queue, store)
    plan = runtime.create(approvals, actor="operator", policy=_policy)
    consumer_only = None

    def review_source(reader):
        path = ROUTE if reader.inventory["repositoryId"] == "repo:consumer" else PROVIDER
        return run_roles(reader, [Locator(path)],
                         RoleAdapter("fixture-generator", "fake", _fake_generate),
                         RoleAdapter("fixture-verifier", "fake", _fake_verify),
                         actor="operator", policy=_policy)

    for next_repository in ("repo:consumer", "repo:provider"):
        runtime = IngestionRuntime(SourceOnboarding(knowledge, workspace / "machine-state", ENTERPRISE), queue, store)
        checkpoint = runtime.run_next(plan["id"], approvals, actor="operator", policy=_policy,
                                      review_source=review_source)
        pending = next(item for item in checkpoint["jobs"] if item["state"] == "AWAITING_APPROVAL")
        assert pending["repositoryId"] == next_repository
        proposal = store.review(pending["proposalId"], actor="operator", policy=_policy)
        store.approve(proposal["id"], proposal["digest"], actor="reviewer", policy=_policy)
        store.publish(proposal["id"], actor="publisher", policy=_policy)
        if consumer_only is None:
            consumer_only = store.published(actor="reader", policy=_policy)
    graph = store.published(actor="reader", policy=_policy)
    prepared = proposal["contributions"]
    reversed_stage = stage_contribution(registry, {"repo:provider": prepared["repo:provider"]},
                                        prepared["repo:consumer"])
    query = GraphQuery(graph, allowed=lambda *_: True)
    consumer = query.discover("/accounts", kind="APIOperation")["items"][0]["id"]
    provider = query.discover("/eligibility", kind="APIOperation")["items"][0]["id"]
    context = HarnessContext(store, workspace / "intake", service_actor="reader", service_policy=_policy)
    resolved = context.resolve(ContextRequest("discovery:switch", (consumer,), provider, ("INVOKES",)),
                               actor="harness", policy=_policy, budget=ContextBudget(TraversalBudget(depth=5)))
    evidence_checks = []
    for evidence in graph["evidence"].values():
        source = readers[evidence["repositoryId"]].read(Locator(evidence["path"]))
        evidence_checks.append(hashlib.sha256(source.encode("utf-8")).hexdigest() == evidence["contentDigest"])
    fixture_facts = {item["id"] for item in json.loads((FIXTURE / "expected.json").read_text(encoding="utf-8"))
                     ["criticalFacts"]}
    expected = {(group, fact) for group, cases in _CATEGORIES.items() for fact in cases if fact in fixture_facts}
    report = score_cases(expected, _observed(graph), evidence_checked=evidence_checks,
                         context_bytes=len(canonical_json(resolved).encode("utf-8")),
                         duration_ms=round((perf_counter() - begin) * 1000, 2))
    report.update(revision=graph["revision"], commits={key: value.commit for key, value in scopes.items()},
                  taskOutcome=resolved["outcome"], consumerFirstUnresolved=not consumer_only["bindings"],
                  graphOrderEquivalent=compile_graph(reversed_stage["model"]) == graph,
                  graph=graph, context=resolved)
    source_started = perf_counter()
    source_facts = _source_only(readers, registry)
    report["sourceOnly"] = score_cases(expected, source_facts,
                                       duration_ms=round((perf_counter() - source_started) * 1000, 2))
    return report


class EndToEndTests(unittest.TestCase):
    def test_consumer_provider_publication_and_harness_fixture(self):
        with tempfile.TemporaryDirectory() as directory:
            result = evaluate_fixture(Path(directory).resolve())
        self.assertTrue(result["consumerFirstUnresolved"])
        self.assertTrue(result["graphOrderEquivalent"])
        self.assertEqual(result["taskOutcome"], "proceed")
        self.assertEqual(result["evidence"]["accuracy"], 1.0)
        self.assertTrue(all(row["recall"] == 1.0 and row["precision"] == 1.0
                            for row in result["facts"].values()), result["facts"])
        self.assertEqual(len(result["context"]["paths"]), 1)

    def test_benchmark_penalizes_unexpected_route_alongside_expected_facts(self):
        graph = {"concepts": {
            "api:extra": {"id": "api:extra", "kind": "APIOperation", "ownerId": "app:provider",
                          "properties": {"method": "GET", "path": "/invented"}}
        }, "assertions": {}, "engineering": {}, "bindings": {}}
        observed = _observed(graph)
        score = score_cases({("interface", "F01")}, observed)
        self.assertEqual(score["facts"]["interface"]["precision"], 0.0)
        self.assertEqual(score["facts"]["interface"]["unexpected"],
                         ["unexpected route app:provider GET /invented"])
