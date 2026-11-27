import unittest

from kge_v5.agents import RoleAdapter, RoleBudget, propose_context, run_roles
from kge_v5.evidence import Locator, SnapshotReader
from kge_v5.registry import RegistryError
from test_source import ENTERPRISE, FIXTURE, REPO, SourceFixture


class AgentRoleTests(SourceFixture, unittest.TestCase):
    fixture_path = FIXTURE.parents[1] / "consumer"
    locator = Locator("src/main/java/demo/AccountsController.java")

    def permissions(self, actor, operation, scope):
        if operation in {"generate_candidates", "verify_candidates"}:
            return actor == "operator" and scope == (ENTERPRISE, REPO, self.commit)
        if operation == "model_egress":
            return (actor == "operator"
                    and scope in {(ENTERPRISE, REPO, self.commit, name) for name in ("generate", "verify")})
        return self.policy(actor, operation, scope)

    def run_job(self, generate, verify, **kwargs):
        reader = SnapshotReader(self.known, self.scope, self.binding, actor="operator",
                                policy=self.permissions)
        return run_roles(reader, [self.locator], RoleAdapter("generator", "generate", generate),
                         RoleAdapter("independent", "verify", verify), actor="operator",
                         policy=self.permissions, **kwargs)

    def test_independent_source_review_flags_invented_controller_wrong_fallback_and_test_claim(self):
        requests = []

        def generate(request):
            evidence_id = request["source"][0]["evidenceId"]
            self.assertIn("helios", request["capabilityGaps"])
            return [
                {"kind": kind, "repositoryId": REPO, "fact": fact, "evidenceIds": [evidence_id]}
                for kind, fact in [
                    ("api.operation", {"handler": "InventedProvider"}),
                    ("fallback.observed", {"fallback": "DDA_AND_SDS"}),
                    ("test.executed", {"status": "PASSED"}),
                    ("api.operation", {"handler": "accounts"}),
                ]
            ]

        def verify(request):
            requests.append(request)
            self.assertEqual(request["role"], "verification")
            self.assertEqual(request["source"][0]["kind"], "UNTRUSTED_SOURCE")
            source = request["source"][0]["text"]
            fact = request["candidate"]["fact"]
            if handler := fact.get("handler"):
                return {"outcome": "supported" if f"String {handler}()" in source else "insufficient"}
            self.assertIn('catch (RuntimeException ex) { return "DDA_ONLY"; }', source)
            return {"outcome": "contradicted"}

        result = self.run_job(generate, verify, capability_gaps=["helios"])
        verdicts = {item["candidateId"]: item for item in result["verification"]}
        by_claim = {next(iter(item["fact"].values())): verdicts[item["id"]] for item in result["candidates"]}
        self.assertEqual(by_claim["InventedProvider"]["outcome"], "insufficient")
        self.assertEqual(by_claim["DDA_AND_SDS"]["outcome"], "contradicted")
        self.assertEqual(by_claim["PASSED"]["reason"], "EXECUTION_EVIDENCE_REQUIRED")
        self.assertEqual(by_claim["accounts"]["outcome"], "supported")
        self.assertEqual(len(requests), 3)
        self.assertFalse((self.known / "knowledge").exists())

    def test_outputs_cannot_approve_and_context_resumes_from_existing_ids(self):
        context = {"enterpriseId": ENTERPRISE}
        allowed = lambda actor, operation, scope: actor == "operator" and operation == "context_egress"

        def propose(form):
            self.assertEqual(form["role"], "enterprise-context")
            return {"enterpriseId": ENTERPRISE,
                    "appCodes": [{"id": "appcode:local", "code": "001"}]}

        proposal = propose_context(self.known, context, RoleAdapter("context", "context", propose),
                                   actor="operator", policy=self.policy, approved_context_egress=allowed)
        self.assertEqual(proposal["changes"], {})
        self.assertEqual(proposal["reusedIds"], ["appcode:local"])
        self.assertEqual(propose_context(self.known, context, actor="operator", policy=self.policy)["changes"], {})
        with self.assertRaisesRegex(RegistryError, "^NEEDS_INPUT$"):
            propose_context(self.workspace, context, actor="operator", policy=self.policy)
        with self.assertRaisesRegex(RegistryError, "^INVALID_AGENT_OUTPUT$"):
            propose_context(
                self.known, context,
                RoleAdapter("context", "context", lambda _: {"enterpriseId": ENTERPRISE, "approve": True}),
                actor="operator", policy=self.policy, approved_context_egress=allowed,
            )

    def test_agent_budget_enforced_before_invocation(self):
        with self.assertRaisesRegex(RegistryError, "^BUDGET_EXCEEDED$"):
            self.run_job(lambda _: self.fail("called generator"), lambda _: self.fail("called verifier"),
                         budget=RoleBudget(max_input_bytes=8))
