from pathlib import Path
import tempfile
import unittest

from kge_v5.compiler import canonical_json, compile_graph
from kge_v5.context import ContextBudget, ContextRequest, HarnessContext
from kge_v5.query import TraversalBudget
from kge_v5.registry import RegistryError
from test_compiler import CompilerFixture


class ReadOnlyStore:
    enterprise = "enterprise:fixture"

    def __init__(self, graph):
        self.graph = graph
        self.reads = []

    def published(self, *, actor, policy):
        if not policy(actor, "read_revision", self.enterprise):
            raise RegistryError("ACCESS_DENIED")
        self.reads.append(actor)
        return self.graph


class ContextTests(CompilerFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.store = ReadOnlyStore(self.graph)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.intake = Path(directory.name) / "intake"
        self.service = HarnessContext(self.store, self.intake, service_actor="service",
                                      service_policy=lambda actor, op, _: actor == "service" and op == "read_revision")
        operations = {item["properties"].get("path"): item["id"] for item in self.graph["concepts"].values()
                      if item["kind"] == "APIOperation"}
        self.consumer = operations["/accounts"]
        self.provider = operations["/eligibility"]
        self.request = ContextRequest("discovery:one", (self.consumer,), self.provider, ("INVOKES",))

    def allowed(self, actor, operation, scope):
        if actor != "harness":
            return False
        if operation in {"request_context", "request_knowledge_update"}:
            return scope[:2] == (self.store.enterprise, "discovery:one")
        return operation.startswith("harness_") and scope[1] == "discovery:one"

    def test_context_returns_actual_path_and_evidence_from_pinned_scope(self):
        result = self.service.resolve(self.request, actor="harness", policy=self.allowed,
                                      budget=ContextBudget(TraversalBudget(depth=5), 12000))
        self.assertEqual(result["outcome"], "proceed")
        self.assertEqual(result["paths"][0]["nodeIds"][::2], [self.consumer, self.provider])
        self.assertIn("ev:consumer", {item["id"] for item in result["evidence"]})
        self.assertIn("untrusted data", result["trustBoundary"])
        self.assertEqual(self.store.reads, ["service"])

    def test_required_invocation_without_own_evidence_blocks(self):
        for edge in self.model["assertions"].values():
            if edge["type"] == "INVOKES":
                edge["evidenceIds"] = []
        self.store.graph = compile_graph(self.model)
        result = self.service.resolve(self.request, actor="harness", policy=self.allowed)
        self.assertEqual(result["outcome"], "blocked")
        self.assertEqual(result["reasons"], ["critical_knowledge_unavailable"])

    def test_hidden_endpoint_matches_unknown_and_raw_export_stays_denied(self):
        def hidden(actor, operation, scope):
            return self.allowed(actor, operation, scope) and not (
                operation == "harness_concept" and scope[-1] == self.provider)

        denied = self.service.resolve(self.request, actor="harness", policy=hidden)
        missing = self.service.resolve(
            ContextRequest("discovery:one", (self.consumer,), "api:absent"),
            actor="harness", policy=self.allowed,
        )
        self.assertEqual(denied, missing)
        self.assertNotIn(self.provider, repr(denied))
        with self.assertRaisesRegex(RegistryError, "^ACCESS_DENIED$"):
            self.store.published(actor="harness", policy=self.allowed)

    def test_context_respects_byte_and_traversal_budgets(self):
        result = self.service.resolve(self.request, actor="harness", policy=self.allowed,
                                      budget=ContextBudget(TraversalBudget(work=1), 512))
        self.assertEqual(result["outcome"], "blocked")
        self.assertLessEqual(len(canonical_json(result)), 512)

    def test_partial_coverage_cannot_substitute_for_missing_evidence(self):
        self.model["coverage"]["repo:consumer"] = "partial"
        self.model["coverageReports"] = {"repo:consumer": {
            "schemaVersion": 1, "state": "partial", "reasons": ["FILE_BUDGET"], "diagnostics": [],
        }}
        self.store.graph = compile_graph(self.model)
        broad = ContextRequest("discovery:one", (self.consumer,))
        outcome = self.service.resolve(broad, actor="harness", policy=self.allowed)
        self.assertEqual(outcome["outcome"], "expand")
        self.assertIn("coverage_incomplete", outcome["reasons"])
        self.assertEqual(outcome["coverage"][0]["reasons"], ["FILE_BUDGET"])

        def hide_coverage(actor, operation, scope):
            return self.allowed(actor, operation, scope) and operation != "harness_coverage"

        hidden = self.service.resolve(broad, actor="harness", policy=hide_coverage)
        self.assertNotIn("coverage", hidden)
        self.assertNotIn("coverage_incomplete", hidden["reasons"])
        outcome = self.service.resolve(self.request, actor="harness", policy=self.allowed)
        self.assertEqual(outcome["outcome"], "proceed")
        self.assertIn("coverage_incomplete", outcome["reasons"])

        required = ContextRequest("discovery:one", (self.consumer,), self.provider, ("HAS_FALLBACK",))
        unsupported = self.service.resolve(required, actor="harness", policy=self.allowed)
        self.assertEqual(unsupported["outcome"], "blocked")
        self.assertEqual(unsupported["reasons"], ["critical_knowledge_unavailable", "coverage_incomplete"])

    def test_update_requests_are_idempotent_and_never_supply_access(self):
        request = self.service.request_update("discovery:one", "onboarding",
                                              actor="harness", policy=self.allowed)
        self.assertEqual(self.service.request_update("discovery:one", "onboarding",
                                                     actor="harness", policy=self.allowed), request)
        self.assertEqual(request["status"], "REQUESTED")
        self.assertEqual(len(list(self.intake.glob("*.json"))), 1)
        with self.assertRaisesRegex(RegistryError, "^ACCESS_DENIED$"):
            self.service.request_update("discovery:two", "onboarding",
                                        actor="harness", policy=self.allowed)
        self.assertEqual(self.store.reads, [])
