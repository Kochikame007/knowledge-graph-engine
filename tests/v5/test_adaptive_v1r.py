"""Scripted qualification through guided publication with independent verifier sessions."""

from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
import unittest
from unittest.mock import patch

from kge_v5.acquisition.adaptive import AdaptiveReply
from kge_v5.agents import RoleAdapter
from kge_v5.cli_host import LocalHost
from kge_v5.execution import AdapterFactory
from kge_v5.orchestration.lifecycle import GuidedSessions, preflight
from kge_v5.acquisition.mechanism_catalog import MECHANISMS
from kge_v5.sources.onboarding import SourceOnboarding
from kge_v5.graph.publication import RevisionStore
from kge_v5.orchestration.queue import IngestionQueue
from kge_v5.sources.registry import RegistryError, approve_registry, setup
from kge_v5.orchestration.runtime import IngestionRuntime
from kge_v5.sources.source import LocalBinding, propose_source_scope
from test_adaptive_planning import action
from test_adaptive_source_witness import FIXTURE
from test_adaptive_verification import candidate
from test_source import git


ENTERPRISE, REPO = "enterprise:v1r-fixture", "repo:v1r-source"
POLICY = "v1r-test-policy"


def named(namespace, name, **fields):
    return {"namespace": namespace, "name": name, "version": "", **fields}


def expected_operation(namespace, name, operation, request, response):
    return named(namespace, name, operation=operation, request={"name": request, "version": ""},
                 response={"name": response, "version": ""})


EXPECTED = {
    "protobuf": {("interface", "Inventory"), ("interface", "Health"), ("schema", "StockRequest"),
                 ("schema", "StockResult"), ("operation", "Inventory.Lookup"), ("operation", "Health.Check"),
                 ("request", "Inventory.Lookup:StockRequest"), ("response", "Inventory.Lookup:StockResult"),
                 ("request", "Health.Check:StockRequest"), ("response", "Health.Check:StockResult")},
    "framework": {("interface", "Panel"), ("schema", "Input"), ("schema", "Output"),
                   ("operation", "Panel.Open"), ("operation", "Panel.Close"),
                   ("request", "Panel.Open:Input"), ("response", "Panel.Open:Output"),
                   ("request", "Panel.Close:Input"), ("response", "Panel.Close:Output"),
                   ("implementation", "Native.Open:Panel.Open")},
}


def observed_knowledge(graph):
    nodes = graph["concepts"]
    observed = set()

    def operation(node):
        return nodes[node["ownerId"]]["name"] + "." + node["properties"]["operation"]

    for node in nodes.values():
        if node["kind"] == "InterfaceContract":
            observed.add(("interface", node["name"]))
        elif node["kind"] == "DataContract":
            observed.add(("schema", node["name"]))
        elif node["kind"] == "InterfaceOperation":
            observed.add(("operation", operation(node)))
    for edge in graph["assertions"].values():
        left, right = nodes[edge["from"]], nodes[edge["to"]]
        if edge["type"] in {"REQUEST_SCHEMA", "RESPONSE_SCHEMA"}:
            observed.add((edge["type"].split("_")[0].lower(), operation(left) + ":" + right["name"]))
        elif edge["type"] == "IMPLEMENTS_OPERATION":
            observed.add(("implementation", left["properties"]["symbol"] + ":" + operation(right)))
        elif edge["type"] in {"INVOKES", "CALLS"}:
            observed.add(("unjustified-runtime-relationship", edge["id"]))
    return observed


class NativeGuidedTests(unittest.TestCase):
    def policy(self, actor, operation, scope):
        if operation in {"approve_registry", "approve_source_scope", "approve_change"}:
            return actor == "reviewer"
        if operation in {"publish_change", "publish_source_revision"}:
            return actor == "publisher"
        if operation == "read_revision":
            return actor == "reader"
        if operation == "model_egress":
            return actor == "operator" and (scope[-1] == "generation" or self.verifier_egress)
        return actor == "operator"

    def pin(self, label):
        with patch.dict(os.environ, {"GIT_AUTHOR_DATE": "2026-11-28T12:00:00Z",
                                     "GIT_COMMITTER_DATE": "2026-11-28T12:00:00Z"}):
            git(self.source, "commit", "--quiet", "--allow-empty", "-m", label)
        self.source_pin = git(self.source, "rev-parse", "HEAD")
        proposal = propose_source_scope(self.workspace, ENTERPRISE, REPO, self.source_pin, **self.auth)
        self.approval = self.onboarding.approve(proposal, proposal["digest"], actor="reviewer", policy=self.policy)

    def prepare(self, scenario):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.workspace = self.root / "knowledge"
        self.workspace.mkdir()
        self.source = self.root / "source"
        self.source.mkdir()
        self.scenario = scenario
        self.verifier_egress = True
        self.calls = []
        self.exhaust_verifier = False
        self.forge_witnesses = False
        self.auth = {"actor": "operator", "policy": self.policy}
        registry = setup(self.workspace, {"enterpriseId": ENTERPRISE, "repositories": [{"id": REPO, "name": scenario}]},
                         **self.auth)
        approve_registry(self.workspace, registry, registry["digest"], actor="reviewer", policy=self.policy)
        self.reopen()
        for original in (FIXTURE / scenario).iterdir():
            (self.source / original.name).write_bytes(original.read_bytes().replace(b"\r\n", b"\n"))
        git(self.source, "init", "--quiet", "--object-format=sha1")
        for setting, value in (("core.autocrlf", "false"), ("user.name", "V1R fixture"),
                               ("user.email", "fixture@example.invalid"), ("commit.gpgsign", "false"),
                               ("core.hooksPath", str(self.root / "disabled-hooks"))):
            git(self.source, "config", setting, value)
        git(self.source, "add", ".")
        self.onboarding.bind(LocalBinding(REPO, self.source), **self.auth)
        self.pin("Pin V1R source fixture")

    def reopen(self, *, model=True, verifier_version="1", same_destination=False):
        self.store = RevisionStore(self.root / "published", ENTERPRISE)
        self.queue = IngestionQueue(self.root / "queue", self.workspace, ENTERPRISE, self.store)
        self.onboarding = SourceOnboarding(self.workspace, self.root / "sources", ENTERPRISE)
        self.guided = GuidedSessions(self.root / "sessions", self.workspace, ENTERPRISE, self.queue)
        roles = {"generation": lambda: RoleAdapter("fixture-acquirer", "generation", self.planner)}
        if model:
            roles["verification"] = lambda: RoleAdapter("fixture-verifier", "generation" if same_destination
                                                        else "verification", self.verifier, verifier_version)
        self.runtime = IngestionRuntime(self.onboarding, self.queue, self.store,
                                        adapter_factory=AdapterFactory({"fixture": roles}))

    def preflight(self):
        session = self.guided.save({"mode": "adaptive", "profile": "fixture", "objective": "Read static contracts",
                                    "sources": [{"location": str(self.source), "repositoryId": REPO}],
                                    "knowledgeRequirements": [{"category": "api", "repositoryId": REPO}]}, **self.auth)
        ready = preflight(session, [self.approval], self.runtime, policy_version=POLICY, **self.auth)
        return self.guided.save_readiness(session, ready, **self.auth), ready

    def run_step(self, session, ready):
        return self.guided.run(session, ready["planDigest"], self.runtime, policy_version=POLICY, **self.auth)

    def planner(self, request):
        self.assertEqual(request["role"], "adaptive-planner")
        return self.respond(request, "candidates")

    def verifier(self, request):
        self.assertEqual(request["role"], "adaptive-verifier")
        self.assertEqual(set(request), {"role", "version", "requirement", "tools", "semanticKinds", "planFields",
                                        "instructions", "feedback", "remaining"})
        self.assertTrue({"observation", "verified"}.isdisjoint(item["id"] for item in request["tools"]))
        self.assertNotIn("candidates", request["planFields"])
        self.assertNotIn("objective", request["requirement"])
        return self.respond(request, "witnesses")

    def respond(self, request, field):
        feedback = request["feedback"]
        response = {"requirementId": request["requirement"]["requirementId"], "status": "CONTINUE", "actions": []}
        if self.exhaust_verifier and field == "witnesses":
            response["actions"] = [action("list")]
            tokens = 25000
        else:
            tokens = 17
            if not feedback:
                response["actions"] = [action("list")]
            elif len(feedback) == 1:
                response["actions"] = [action("read", path=item["path"]) for item in feedback[0]["result"]["paths"]]
            else:
                full = {row["action"]["args"]["path"]: row["result"] for row in feedback[1:]
                        if "startLine" not in row["action"]["args"]}
                if self.scenario == "framework" and len(full) + 1 == len(feedback):
                    text = full["components.forge"]["text"]
                    response["actions"] = [action("read", path="components.forge", startLine=index, endLine=index)
                                          for index, line in enumerate(text.splitlines(), 1) if "method Open" in line]
                else:
                    drafts = self.protobuf(full) if self.scenario == "protobuf" else self.framework(full, feedback)
                    if field == "witnesses" and self.forge_witnesses:
                        drafts = [{**drafts[0], "observationIds": ["observation:" + "0" * 64]},
                                  {**drafts[0], "kind": "runtime-deployment"}]
                    # Both roles agree on some insufficient claims. The host still checks source structure.
                    response.update(status="SUBMIT", **{field: drafts})
        self.calls.append({"role": request["role"], "actions": response["actions"], "status": response["status"],
                           "reportedTokens": tokens})
        return AdaptiveReply(response, tokens)

    @staticmethod
    def protobuf(full):
        main, types = full["catalog.proto"], full["types.proto"]
        space = next(line.split()[1].strip(";") for line in main["text"].splitlines() if line.startswith("package "))
        return [*(candidate("interface", named(space, service), main)
                  for service in ("Inventory", "Health", "Colliding")),
                *(candidate("schema", named(space, schema), types) for schema in ("StockRequest", "StockResult")),
                *(candidate("operation", expected_operation(space, service, method, req, "StockResult"),
                            main, types, anchor=main) for service, method, req in (
                                ("Inventory", "Lookup", "StockRequest"), ("Health", "Check", "StockRequest"),
                                ("Inventory", "Missing", "MissingRequest")))]

    @staticmethod
    def framework(full, feedback):
        interface, code = full["panel.forge"], full["components.forge"]
        space = next(line.split()[1].strip(";") for line in code["text"].splitlines() if line.startswith("namespace "))
        sites = [row["result"] for row in feedback if "startLine" in row["action"]["args"]]
        return [candidate("interface", named(space, "Panel"), interface),
                candidate("interface", named(space, "Spoof"), interface),
                *(candidate("schema", named(space, name), interface) for name in ("Input", "Output")),
                *(candidate("operation", expected_operation(space, "Panel", method, "Input", "Output"), interface)
                  for method in ("Open", "Close")),
                *(candidate("implementation", named(space, "Panel", operation="Open", symbol=symbol), interface,
                            code, site, anchor=site) for symbol, site in zip(("Native.Open", "Lookalike.Open"), sites))]

    def test_unfamiliar_fixtures_publish_only_supported_native_witnesses(self):
        reports = {}
        for scenario in ("protobuf", "framework"):
            with self.subTest(scenario=scenario):
                started = perf_counter()
                self.prepare(scenario)
                self.assertFalse(any(MECHANISMS.declarations_for(path) for path in self.source.iterdir() if path.is_file()))
                session, ready = self.preflight()
                self.assertTrue(ready["readyForGeneration"], ready["checks"])
                staged = self.run_step(session, ready)
                self.assertEqual(staged["state"], "AWAITING_APPROVAL")
                proposal = self.store.review(staged["proposalId"], **self.auth)
                with self.assertRaisesRegex(RegistryError, "APPROVAL_REQUIRED"):
                    self.store.publish(proposal["id"], actor="publisher", policy=self.policy)
                self.store.approve(proposal["id"], proposal["digest"], actor="reviewer", policy=self.policy)
                active = self.store.publish(proposal["id"], actor="publisher", policy=self.policy)
                graph = self.store.published(actor="reader", policy=self.policy)
                actual = observed_knowledge(graph)
                self.assertEqual(actual, EXPECTED[scenario])
                contribution = proposal["contributions"][REPO]
                report = contribution["adaptiveAssessment"]
                self.assertGreater(report["independentVerification"]["metrics"]["modelCalls"], 0)
                self.assertGreater(report["independentVerification"]["metrics"]["sourceReads"], 0)
                self.assertIn("verificationProvenance", contribution["semanticReview"])
                self.assertTrue(contribution["semanticReview"]["verificationProvenance"]["witnessStrategies"])
                tampered = deepcopy(contribution["semanticReview"])
                tampered["verificationProvenance"]["independentRole"][1] = "tampered"
                with self.assertRaisesRegex(RegistryError, "VERIFICATION_MISMATCH"):
                    self.store.verification_ledger.check_semantic_review(tampered, REPO, contribution["snapshotId"])
                self.assertEqual({reason["reason"] for row in report["requirements"]
                                  for reason in row["independentWitnesses"]["rejections"]},
                                 {"AMBIGUOUS_DECLARATION", "MISSING_TYPE_DEFINITION"} if scenario == "protobuf"
                                 else {"DECLARATION_NOT_OBSERVED", "IMPLEMENTATION_BINDING_UNESTABLISHED"})
                counts = Counter(item["outcome"] for item in contribution["semanticReview"]["candidates"])
                self.assertGreater(counts["insufficient"], 0)
                reports[scenario] = {"pin": self.source_pin, "publishedRevision": active["revision"],
                                     "expected": sorted(EXPECTED[scenario]), "observed": sorted(actual),
                                     "precision": len(actual & EXPECTED[scenario]) / len(actual),
                                     "recall": len(actual & EXPECTED[scenario]) / len(EXPECTED[scenario]),
                                     "outcomes": counts, "assessment": report, "actions": self.calls,
                                     "elapsedMs": round((perf_counter() - started) * 1000, 2)}
        if target := os.environ.get("KGE_AR04_V1R_EVIDENCE"):
            Path(target).write_text(json.dumps(reports, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def test_verifier_egress_independence_and_static_only_capability(self):
        self.prepare("protobuf")
        self.verifier_egress = False
        _, denied = self.preflight()
        self.assertFalse(denied["readyForGeneration"])
        self.assertIn("VERIFICATION_EGRESS_DENIED", [item.get("reason") for item in denied["checks"]])
        self.reopen(same_destination=True)
        _, shared = self.preflight()
        self.assertFalse(shared["readyForGeneration"])
        self.assertIn("INDEPENDENT_VERIFICATION_REQUIRED", [item.get("reason") for item in shared["checks"]])
        self.assertEqual(self.calls, [])
        self.reopen(model=False)
        session, ready = self.preflight()
        staged = self.run_step(session, ready)
        report = staged["completed"][REPO]["adaptive"]
        self.assertEqual(report["requirements"][0]["status"], "INSUFFICIENT_VERIFICATION_CAPABILITY")
        self.assertTrue(all(item["role"] == "adaptive-planner" for item in self.calls))

    def test_budget_exhaustion_withholds_agreed_candidates(self):
        self.prepare("protobuf")
        self.exhaust_verifier = True
        session, ready = self.preflight()
        staged = self.run_step(session, ready)
        report = staged["completed"][REPO]["adaptive"]
        self.assertEqual(report["requirements"][0]["status"], "DEFERRED")
        self.assertEqual(report["independentVerification"]["metrics"]["toolCalls"], 0)
        self.assertEqual(report["independentVerification"]["metrics"]["reportedTokens"], 25000)

    def test_fabricated_witness_and_runtime_claim_cannot_issue_support(self):
        self.prepare("protobuf")
        self.forge_witnesses = True
        session, ready = self.preflight()
        staged = self.run_step(session, ready)
        row, = staged["completed"][REPO]["adaptive"]["requirements"]
        self.assertEqual(row["status"], "INSUFFICIENT_EVIDENCE")
        self.assertEqual(row["supported"], 0)
        self.assertEqual({item["reason"] for item in row["independentWitnesses"]["rejections"]},
                         {"SEMANTIC_OBSERVATION_UNAVAILABLE", "UNSUPPORTED_SEMANTIC_CANDIDATE"})

    def test_verification_restart_and_stale_pin_or_profile(self):
        for change in ("none", "pin", "role", "egress"):
            with self.subTest(change=change):
                self.prepare("protobuf")
                session, ready = self.preflight()
                save = self.queue._save_guided

                def interrupt(record):
                    persisted = save(record)
                    scopes = record.get("adaptiveCheckpoints", {}).get(REPO, {}).get("verificationScopes", {})
                    if any(step["result"]["status"] == "OK" for scope in scopes.values() for step in scope["results"]):
                        raise KeyboardInterrupt
                    return persisted

                with patch.object(self.queue, "_save_guided", side_effect=interrupt), self.assertRaises(KeyboardInterrupt):
                    self.run_step(session, ready)
                before = Counter(item["role"] for item in self.calls)
                if change == "pin":
                    self.pin("Change pin during verification")
                self.reopen(verifier_version="2" if change == "role" else "1")
                if change == "egress":
                    self.verifier_egress = False
                reopened = self.guided.read(session["id"], **self.auth)
                if change == "none":
                    result = self.run_step(reopened, ready)
                    self.assertEqual(result["state"], "AWAITING_APPROVAL")
                    after = Counter(item["role"] for item in self.calls)
                    self.assertEqual(after["adaptive-planner"], before["adaptive-planner"])
                    self.assertEqual((before["adaptive-verifier"], after["adaptive-verifier"]), (1, 3))
                else:
                    with self.assertRaisesRegex(RegistryError, "PLAN_STALE"):
                        self.run_step(reopened, ready)
                    self.assertEqual(Counter(item["role"] for item in self.calls), before)

    def test_http_gateway_usage_is_separate_from_the_plan(self):
        host = LocalHost.__new__(LocalHost)
        host.config = {"models": {"fixture": {"verification": {"url": "https://fixture.invalid/verify",
                                                               "identity": "fixture-verifier", "version": "1",
                                                               "destination": "verification"}}}}
        role = host.adapter_factory().role("fixture", "verification")
        plan = {"reportedTokens": 999, "witnesses": []}
        with patch("kge_v5.cli_host._transport", return_value=(200, plan, "23")) as transport:
            reply = role.run({"role": "adaptive-verifier"})
        self.assertEqual(reply, AdaptiveReply(plan, 23))
        self.assertEqual(transport.call_args.kwargs, {"response_header": "X-KGE-Total-Tokens"})

    def test_trusted_host_provider_composes_both_independent_guided_roles(self):
        self.prepare("protobuf")
        token = "test-access-token" * 3
        config = {"enterpriseId": ENTERPRISE, "workspace": str(self.workspace),
                  "stateDirectory": str(self.root / "host-state"),
                  "principals": {"operator": {"tokenSha256": sha256(token.encode()).hexdigest()}},
                  "models": {"fixture": {
                      "generation": {"type": "in-process", "slot": "generation"},
                      "verification": {"type": "in-process", "slot": "verification"},
                  }}}
        callbacks = {"generation": self.planner, "verification": self.verifier}

        def build(settings):
            if settings.keys() != {"type", "slot"} or settings["slot"] not in callbacks:
                raise RegistryError("INVALID_HOST_CONFIG")
            slot = settings["slot"]
            return RoleAdapter(f"in-process-{slot}", slot, callbacks[slot])

        with patch.dict(os.environ, {"KGE_ACCESS_TOKEN": token}):
            with self.assertRaisesRegex(RegistryError, "INVALID_HOST_CONFIG"):
                LocalHost(config, self.workspace, model_providers={"ollama": build})
            config_only = LocalHost({**config, "modelProviders": {"in-process": "tests.v5"}}, self.workspace)
            with self.assertRaisesRegex(RegistryError, "MODEL_ADAPTER_UNAVAILABLE"):
                config_only.adapter_factory().role("fixture", "generation")
            host = LocalHost(config, self.workspace, model_providers={"in-process": build})

        self.runtime.adapter_factory = host.adapter_factory()
        self.verifier_egress = False
        _, denied = self.preflight()
        self.assertFalse(denied["readyForGeneration"])
        self.assertIn("VERIFICATION_EGRESS_DENIED", [item.get("reason") for item in denied["checks"]])
        self.assertEqual(self.calls, [])
        self.verifier_egress = True
        session, ready = self.preflight()
        self.assertTrue(ready["readyForGeneration"], ready["checks"])
        staged = self.run_step(session, ready)
        self.assertEqual(staged["state"], "AWAITING_APPROVAL")
        self.assertEqual({item["role"] for item in self.calls}, {"adaptive-planner", "adaptive-verifier"})
        self.assertTrue(all(item["reportedTokens"] == 17 for item in self.calls))
        proposal = self.store.review(staged["proposalId"], **self.auth)
        with self.assertRaisesRegex(RegistryError, "APPROVAL_REQUIRED"):
            self.store.publish(proposal["id"], actor="publisher", policy=self.policy)
        self.store.approve(proposal["id"], proposal["digest"], actor="reviewer", policy=self.policy)
        self.store.publish(proposal["id"], actor="publisher", policy=self.policy)
        self.assertEqual(observed_knowledge(self.store.published(actor="reader", policy=self.policy)),
                         EXPECTED["protobuf"])
