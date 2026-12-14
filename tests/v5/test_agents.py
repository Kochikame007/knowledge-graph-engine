from copy import deepcopy
import unittest

from kge_v5.agents import RoleAdapter, RoleBudget, propose_context, run_roles
from kge_v5.sources.evidence import Locator, SnapshotReader
from kge_v5.acquisition.extraction import extract_snapshot
from kge_v5.orchestration.freshness import stage_refresh
from kge_v5.acquisition.mechanism_catalog import MECHANISMS
from kge_v5.acquisition.mechanisms import Adapter, MechanismRegistry
from kge_v5.graph.reconcile import prepare_contribution
from kge_v5.sources.registry import RegistryError
from kge_v5.proof.verification import VerificationLedger
from test_source import ENTERPRISE, FIXTURE, REPO, SourceFixture, git
from verification_fixture import observation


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

    def reader(self):
        return SnapshotReader(self.known, self.scope, self.binding, actor="operator", policy=self.permissions)

    def run_job(self, generate, verify, **kwargs):
        return run_roles(self.reader(), [self.locator], RoleAdapter("generator", "generate", generate),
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
                    ("api.operation", {"handler": "InventedProvider", "method": "GET", "path": "/invented"}),
                    ("fallback.observed", {"handler": "accounts", "condition": "error", "fallback": "DDA_AND_SDS"}),
                    ("test.executed", {"status": "PASSED"}),
                    ("api.operation", {"handler": "accounts", "method": "GET", "path": "/accounts"}),
                ]
            ]

        def verify(request):
            requests.append(request)
            self.assertEqual(request["role"], "verification")
            self.assertEqual(request["source"][0]["kind"], "UNTRUSTED_SOURCE")
            self.assertEqual(set(request), {"role", "repositoryId", "source"})
            source = request["source"][0]
            return {"observations": [
                observation(source, "api.operation", {"handler": "accounts", "method": "GET", "path": "/accounts"},
                            '@GetMapping("/accounts")'),
                observation(source, "fallback.observed",
                            {"handler": "accounts", "condition": "error", "fallback": "DDA_ONLY"},
                            '@GetMapping("/accounts")', 'catch (RuntimeException ex)'),
                observation(source, "api.operation",
                            {"handler": "InventedProvider", "method": "GET", "path": "/invented"},
                            "package demo"),
            ]}

        ledger = VerificationLedger(self.workspace / "verification", ENTERPRISE)
        result = self.run_job(generate, verify, capability_gaps=["helios"], ledger=ledger)
        verdicts = {item["candidateId"]: item for item in result["verification"]}
        by_claim = {item["fact"].get("path") or item["fact"].get("fallback") or item["fact"]["status"]:
                    verdicts[item["id"]] for item in result["candidates"]}
        self.assertEqual(by_claim["/invented"]["reason"], "SOURCE_CHECK_INSUFFICIENT")
        self.assertEqual(by_claim["DDA_AND_SDS"]["outcome"], "insufficient")
        self.assertEqual(by_claim["PASSED"]["reason"], "EXECUTION_EVIDENCE_REQUIRED")
        self.assertEqual(by_claim["/accounts"]["outcome"], "supported")
        acquisition = result["acquisitionObservations"]
        source_id, = acquisition["records"]
        source = acquisition["records"][source_id]
        self.assertEqual(source["kind"], "source.fragment")
        self.assertEqual(source["evidenceIds"], list(result["evidence"]))
        self.assertEqual(set(acquisition["candidateLinks"]), {item["id"] for item in result["candidates"]})
        self.assertTrue(all(link == {"observationIds": [source_id], "origin": "MODEL_ASSISTED"}
                            for link in acquisition["candidateLinks"].values()))
        self.assertEqual(len(requests), 1)
        reopened = VerificationLedger(ledger.directory, ENTERPRISE)
        receipt = reopened.check_review(result, REPO, self.reader().snapshot_id)
        self.assertNotEqual(receipt["generatorIdentity"], receipt["verifierIdentity"])
        self.assertEqual(receipt["commit"], self.commit)
        extraction = extract_snapshot(self.reader(), ledger=ledger)
        contribution = prepare_contribution(REPO, "app:local", extraction, reviewed=result, ledger=reopened)
        reopened.check_contribution(contribution)
        self.assertEqual(contribution["verificationAudit"], [result])
        self.assertTrue(any(item["properties"].get("path") == "/accounts" for item in contribution["concepts"]))
        self.assertFalse(any(item["properties"].get("path") == "/invented" for item in contribution["concepts"]))
        for key in ("fact", "evidence", "repositoryId", "snapshotId", "receiptId", "acquisitionObservations"):
            with self.subTest(key=key):
                altered = deepcopy(result)
                if key == "fact":
                    altered["candidates"][0]["fact"]["handler"] = "replacement"
                elif key == "evidence":
                    next(iter(altered["evidence"].values()))["contentDigest"] = "0" * 64
                else:
                    altered[key] = "replacement"
                with self.assertRaisesRegex(RegistryError, "^VERIFICATION_(MISMATCH|REQUIRED)$"):
                    prepare_contribution(REPO, "app:local", extraction, reviewed=altered, ledger=reopened)
        self.check_refresh(contribution, result, reopened)
        self.assertFalse((self.known / "knowledge").exists())

    def test_model_cannot_submit_an_observation_as_a_semantic_candidate(self):
        def generate(request):
            return [{"kind": "source.callable", "fact": {"subject": "accounts"}, "repositoryId": REPO,
                     "evidenceIds": [request["source"][0]["evidenceId"]]}]

        with self.assertRaisesRegex(RegistryError, "INVALID_AGENT_OUTPUT"):
            self.run_job(generate, lambda _: self.fail("unsupported candidate reached the verifier"))

    def check_refresh(self, contribution, reviewed, ledger):
        target = self.root / self.locator.path
        target.write_text(target.read_text(encoding="utf-8").replace('"/accounts"', '"/replacement"'),
                          encoding="utf-8")
        git(self.root, "add", self.locator.path)
        git(self.root, "commit", "--quiet", "-m", "Move fixture route")
        self.commit = git(self.root, "rev-parse", "HEAD")
        self.scope = self.approve(self.commit)
        reader = self.reader()
        registry = {"enterpriseId": ENTERPRISE, "applications": [{"id": "app:local", "appCodeId": "appcode:local"}],
                    "appCodes": [{"id": "appcode:local"}], "repositories": [{"id": REPO, "appCodeId": "appcode:local"}]}
        refresh = {"repositoryId": REPO, "toCommit": self.commit, "truncated": False,
                   "changes": [{"status": "M", "path": self.locator.path}]}
        stage = stage_refresh(registry, {REPO: contribution}, reader, refresh, "app:local", ledger=ledger)
        refreshed = stage["contributions"][REPO]
        ledger.check_contribution(refreshed)
        self.assertEqual(refreshed["verificationAudit"], [reviewed])
        self.assertEqual(len(refreshed["extractionReceipts"]), 2)
        self.assertFalse(any(item["properties"].get("path") == "/accounts" for item in refreshed["concepts"]))
        self.assertTrue(any(item["properties"].get("path") == "/replacement" for item in refreshed["concepts"]))
        with self.assertRaisesRegex(RegistryError, "^VERIFICATION_MISMATCH$"):
            prepare_contribution(REPO, "app:local", extract_snapshot(reader, ledger=ledger),
                                 reviewed=reviewed, ledger=ledger)

    def test_shared_generator_and_verifier_identity_is_rejected(self):
        first = RoleAdapter("shared", "generate", lambda _: self.fail("generator invoked"))
        second = RoleAdapter("shared", "verify", lambda _: self.fail("verifier invoked"), version="2")
        with self.assertRaisesRegex(RegistryError, "^INDEPENDENT_VERIFICATION_REQUIRED$"):
            run_roles(self.reader(), [self.locator], first, second, actor="operator", policy=self.permissions)

    def test_verified_source_test_declaration_does_not_assert_execution(self):
        relative = "test_fixture.py"
        (self.root / relative).write_text("def test_declared():\n    pass\n", encoding="utf-8")
        git(self.root, "add", relative)
        git(self.root, "commit", "--quiet", "-m", "Add fixture test declaration")
        self.commit = git(self.root, "rev-parse", "HEAD")
        self.scope = self.approve(self.commit)
        self.locator = Locator(relative, 1, 1)
        ledger = VerificationLedger(self.workspace / "verification", ENTERPRISE)

        def generate(request):
            return [{"kind": "test.declared", "repositoryId": REPO, "fact": {"symbol": "test_declared"},
                     "evidenceIds": [request["source"][0]["evidenceId"]]}]

        def verify(request):
            return {"observations": [observation(request["source"][0], "test.declared",
                                                 {"symbol": "test_declared"}, "def test_declared")]}

        reviewed = self.run_job(generate, verify, ledger=ledger)
        def capture(_, text):
            self.assertEqual(text.splitlines()[0], "def test_declared():")
            return [{"kind": "source.fragment", "subject": "cited-fragment", "attributes": {},
                     "sourceSpans": [[1, 1]]}]

        producers = tuple(Adapter(identity, "1", lambda path: path.name == relative, capture, strategy=strategy)
                          for identity, strategy in (("fixture-native", "DETERMINISTIC"),
                                                     ("fixture-generic", "GENERIC_SOURCE"),
                                                     ("fixture-pattern", "DECLARATIVE_PATTERN")))
        mechanisms = MechanismRegistry((*MECHANISMS.declarations, *producers), MECHANISMS.correlators)
        extraction = extract_snapshot(self.reader(), paths=[relative], mechanisms=mechanisms, ledger=ledger)
        premise, = reviewed["acquisitionObservations"]["records"]
        shared = extraction["acquisitionObservations"]["records"][premise]
        self.assertEqual(len(shared["producers"]), 3)
        claim, = reviewed["candidates"]
        self.assertEqual(reviewed["acquisitionObservations"]["candidateLinks"][claim["id"]]["observationIds"], [premise])
        self.assertEqual(shared["evidenceIds"], claim["evidenceIds"])
        contribution = prepare_contribution(REPO, "app:local", extraction, reviewed=reviewed, ledger=ledger)
        declaration, = [item for item in contribution["concepts"] if item["kind"] == "Test"]
        self.assertEqual(declaration["properties"], {"symbol": "test_declared", "status": "declared"})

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
