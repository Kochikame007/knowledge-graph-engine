"""Aster unfamiliar-framework qualification through the guided lifecycle and publication store."""

from collections import Counter
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from time import perf_counter
import unittest
from unittest.mock import patch

from kge_v5.__main__ import parser
from kge_v5.acquisition.adaptive import AdaptiveReply
from kge_v5.agents import RoleAdapter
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
from test_adaptive_verification import candidate
from test_source import git


FIXTURE = Path(__file__).resolve().parents[2] / "KGE-implementation-pack-v5/KGE-implementation-pack-v5/fixtures/adaptive-aster"
ENTERPRISE = "enterprise:aster-fixture"
PROVIDER, CONSUMER = "repo:aster-provider", "repo:aster-consumer"
AUTH = {"actor": "operator"}
POLICY_VERSION = "scripted-policy-1"


class AdaptiveGuidedTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.workspace = self.root / "knowledge"
        self.workspace.mkdir()
        self.allow_egress = True
        self.transcript = []
        self.paths = {PROVIDER: "provider", CONSUMER: "consumer"}
        self.checkout = {repo: self.root / name for repo, name in self.paths.items()}
        self.pins, self.approvals = {}, {}
        self.auth = {**AUTH, "policy": self.policy}
        startup = setup(self.workspace, {"enterpriseId": ENTERPRISE,
                         "repositories": [{"id": repo, "name": name} for repo, name in self.paths.items()],
                         "providerMappings": [{"serviceKey": key, "protocol": "rpc", "namespace": "aster.runtime",
                                              "repositoryId": repo} for key, repo in (
                             ("quote-live", PROVIDER), ("quote-ambiguous", PROVIDER), ("quote-ambiguous", CONSUMER))]},
                        **self.auth)
        approve_registry(self.workspace, startup, startup["digest"], actor="reviewer", policy=self.policy)
        self.reopen()
        for repo, name in self.paths.items():
            path = self.checkout[repo]
            shutil.copytree(FIXTURE / name, path)
            for source in path.iterdir():
                source.write_bytes(source.read_bytes().replace(b"\r\n", b"\n"))
            git(path, "init", "--quiet", "--object-format=sha1")
            for setting, value in (("core.autocrlf", "false"), ("user.name", "Aster fixtures"),
                                   ("user.email", "fixtures@example.invalid"), ("commit.gpgsign", "false"),
                                   ("core.hooksPath", str(self.root / "disabled-hooks"))):
                git(path, "config", setting, value)
            git(path, "add", ".")
            self.commit(repo, "Aster qualification fixture")
            self.onboarding.bind(LocalBinding(repo, path), **self.auth)
            self.approve_source(repo)

    def reopen(self, identity="scripted-planner"):
        self.store = RevisionStore(self.root / "publication", ENTERPRISE)
        self.queue = IngestionQueue(self.root / "queue", self.workspace, ENTERPRISE, self.store)
        self.onboarding = SourceOnboarding(self.workspace, self.root / "source", ENTERPRISE)
        self.guided = GuidedSessions(self.root / "guided", self.workspace, ENTERPRISE, self.queue)
        factory = AdapterFactory({"fixture": {"generation": lambda: RoleAdapter(identity, "scripted", self.plan)}})
        self.runtime = IngestionRuntime(self.onboarding, self.queue, self.store, adapter_factory=factory,
                                        assessment_batch_size=1)

    def policy(self, actor, operation, scope):
        if operation in {"approve_registry", "approve_source_scope", "approve_change"}:
            return actor == "reviewer"
        if operation in {"publish_change", "publish_source_revision"}:
            return actor == "publisher"
        if operation == "read_revision":
            return actor == "reader"
        if operation == "model_egress":
            return actor == "operator" and self.allow_egress and scope[-1] == "scripted"
        return actor == "operator"

    def commit(self, repo, label):
        with patch.dict(os.environ, {"GIT_AUTHOR_DATE": "2026-11-28T05:00:00Z",
                                     "GIT_COMMITTER_DATE": "2026-11-28T05:00:00Z"}):
            git(self.checkout[repo], "commit", "--quiet", "--allow-empty", "-m", label)
        self.pins[repo] = git(self.checkout[repo], "rev-parse", "HEAD")

    def approve_source(self, repo):
        proposal = propose_source_scope(self.workspace, ENTERPRISE, repo, self.pins[repo], **self.auth)
        self.approvals[repo] = self.onboarding.approve(proposal, proposal["digest"], actor="reviewer", policy=self.policy)

    def plan(self, request):
        requirement, feedback = request["requirement"], request["feedback"]
        category = requirement["category"]
        path = next(path for path in requirement["samplePaths"] if path.endswith(".aster") and path != "boot.aster")
        response = {"requirementId": requirement["requirementId"], "status": "CONTINUE", "actions": []}
        if category == "verification":
            response["status"] = "UNSUPPORTED"
        elif not feedback:
            response["actions"] = [action("read", path=path, startLine=1, endLine=1)]
        elif len(feedback) == 1:
            name = feedback[0]["result"]["text"].split()[1]
            response["actions"] = [action("search", path="boot.aster", literal=name, wholeToken=True)]
        elif len(feedback) == 2:
            registration_path = feedback[-1]["result"]["matches"][0]["text"].split()[1]
            response["actions"] = [action("read", path=registration_path),
                                  action("read", path=path, startLine=2, endLine=2)]
            if category == "api":
                response["actions"] += [action("read", path=path, startLine=3, endLine=3)]
        else:
            sources = [item["result"] for item in feedback[2:]]
            registration_doc, occurrence, *lookalike = sources
            declarations = json.loads(registration_doc["text"])
            drafts = [candidate(item["kind"], item["attributes"], registration_doc) for item in declarations["declarations"]]
            for row in declarations["registrations"]:
                drafts.append(candidate(row["kind"], row["attributes"], registration_doc, occurrence, anchor=occurrence))
                for false_site in lookalike:
                    drafts.append(candidate(row["kind"], row["attributes"], registration_doc, false_site, anchor=false_site))
            response.update(status="SUBMIT", candidates=drafts)
        self.transcript.append({"scopeId": requirement["scopeId"], "category": category, "feedbackCount": len(feedback),
                                "actions": response["actions"], "status": response["status"], "reportedTokens": 11})
        return AdaptiveReply(response, 11)

    def start(self, repos=(CONSUMER, PROVIDER), requirements=None):
        parsed = parser().parse_args(["--workspace", str(self.workspace), "--host-config", str(self.root / "host.json"),
                                      "guide", "start", "--mode", "adaptive"])
        self.assertEqual(parsed.mode, "adaptive")
        requirements = requirements if requirements is not None else [
            {"repositoryId": repo, "category": "api" if repo == PROVIDER else "resolution"} for repo in repos] + [
                {"repositoryId": repo, "category": "verification", "required": False} for repo in repos] + [
                {"repositoryId": repo, "category": "api", "format": ".catalog", "required": False} for repo in repos]
        return self.guided.save({"sources": [{"location": str(self.checkout[repo]), "repositoryId": repo} for repo in repos],
                                 "mode": "adaptive", "profile": "fixture", "knowledgeRequirements": requirements,
                                 "objective": "Describe the Aster interface and its consumer"}, **self.auth)

    def prepare(self, session, repos):
        for _ in repos:
            checked = preflight(session, [self.approvals[repo] for repo in repos], self.runtime,
                                policy_version=POLICY_VERSION, **self.auth)
            session = self.guided.save_readiness(session, checked, **self.auth)
        self.assertTrue(checked["readyForGeneration"], checked["checks"])
        return session, checked

    def step(self, session, ready, repo):
        return self.guided.run(session, ready["planDigest"], self.runtime, repository=repo,
                               policy_version=POLICY_VERSION, **self.auth)

    def publish(self, staged):
        proposal = self.store.review(staged["proposalId"], **self.auth)
        with self.assertRaisesRegex(RegistryError, "APPROVAL_REQUIRED"):
            self.store.publish(proposal["id"], actor="publisher", policy=self.policy)
        self.store.approve(proposal["id"], proposal["digest"], actor="reviewer", policy=self.policy)
        activated = self.store.publish(proposal["id"], actor="publisher", policy=self.policy)
        return activated, self.store.published(actor="reader", policy=self.policy)

    def interrupt_after_read(self, session, ready, repo):
        saved = self.queue._save_guided

        def interrupt(record):
            persisted = saved(record)
            scopes = record.get("adaptiveCheckpoints", {}).get(repo, {}).get("scopes", {})
            if any(step["result"]["status"] == "OK" for state in scopes.values() for step in state["results"]):
                raise KeyboardInterrupt
            return persisted

        with patch.object(self.queue, "_save_guided", side_effect=interrupt), self.assertRaises(KeyboardInterrupt):
            self.step(session, ready, repo)

    def test_unfamiliar_framework_publication_recovery_and_historical_revision(self):
        started = perf_counter()
        self.assertFalse(MECHANISMS.declarations_for(Path("service.aster")))
        session, ready = self.prepare(self.start(), (CONSUMER, PROVIDER))
        self.assertEqual((ready["assessment"]["batchCount"], ready["assessment"]["assessed"]), (2, 2))
        self.assertEqual(self.transcript, [])
        self.interrupt_after_read(session, ready, CONSUMER)
        self.assertEqual(sum(item["category"] == "resolution" for item in self.transcript), 1)
        self.reopen()
        current = self.guided.read(session["id"], **self.auth)
        self.assertNotIn("adaptiveCheckpoints", self.guided.status(current))
        self.step(current, ready, CONSUMER)
        after_consumer = self.guided.read(session["id"], **self.auth)
        self.assertEqual(sum(item["category"] == "resolution" for item in self.transcript), 4)
        self.assertIsNone(self.store.published(actor="reader", policy=self.policy))
        staged = self.step(after_consumer, ready, PROVIDER)
        self.assertEqual(staged["state"], "AWAITING_APPROVAL")
        current = self.guided.read(session["id"], **self.auth)
        inspected = self.guided.assess(current, self.runtime, policy_version=POLICY_VERSION, **self.auth)
        self.assertEqual({row["status"] for row in inspected["requirements"]}, {
            "VERIFIED_AWAITING_PUBLICATION", "UNSUPPORTED_INTERPRETATION", "SOURCE_NOT_OBSERVED"})
        self.assertTrue(all(row["observation"] != "VERIFIED_POSITIVE" for row in inspected["requirements"]))
        activated, graph = self.publish(staged)
        self.assertEqual(Counter(node["kind"] for node in graph["concepts"].values()), {
            "Repository": 2, "InterfaceContract": 1, "InterfaceOperation": 1, "CodeSymbol": 2,
            "Invocation": 1, "ExternalReference": 2})
        symbols = {node["properties"]["symbol"]: node for node in graph["concepts"].values() if node["kind"] == "CodeSymbol"}
        self.assertEqual(set(symbols), {"resolve_total", "call_quote"})
        implementation, = [item for item in graph["assertions"].values() if item["type"] == "IMPLEMENTS_OPERATION"]
        self.assertEqual(implementation["from"], symbols["resolve_total"]["id"])
        self.assertEqual({(graph["evidence"][key]["path"], graph["evidence"][key]["startLine"])
                          for key in implementation["evidenceIds"]}, {("registers.json", None), ("service.aster", 2)})
        binding, = graph["bindings"].values()
        self.assertEqual({graph["evidence"][key]["repositoryId"] for key in binding["evidenceIds"]}, {CONSUMER, PROVIDER})
        ambiguous, = graph["unresolvedReferences"]
        self.assertEqual(ambiguous["state"], "ambiguous")
        self.assertEqual(graph["concepts"][ambiguous["referenceId"]]["properties"]["serviceKey"], "quote-ambiguous")
        final = self.guided.assess(current, self.runtime, policy_version=POLICY_VERSION, **self.auth)
        self.assertEqual(final["publication"]["revision"], activated["revision"])
        self.assertEqual(final["verifiedPositiveScopes"], 4)
        self.assertEqual(next(row for row in final["requirements"] if row["category"] == "resolution")[
            "unresolvedReferences"], {"ambiguous": 1})
        self.assertTrue(any(row["status"] == "PARTIAL" and row["adaptive"]["status"] == "UNSUPPORTED_INTERPRETATION"
                            for row in final["requirements"]))
        self.assertEqual(final["completeness"], "PARTIAL")
        metrics = {repo: data["checkpoint"]["adaptive"] for repo, data in current["completed"].items()}
        self.assertEqual(sum(data["metrics"]["reportedTokens"] for data in metrics.values()), 110)
        original_pins = dict(self.pins)
        self.commit(PROVIDER, "Publish the same fixture at a new source pin")
        self.approve_source(PROVIDER)
        next_session, next_ready = self.prepare(self.start((PROVIDER,)), (PROVIDER,))
        next_staged = self.step(next_session, next_ready, PROVIDER)
        next_active, _ = self.publish(next_staged)
        self.assertNotEqual(next_active["revision"], activated["revision"])
        self.assertEqual(self.store._graph(activated["revision"]), graph)
        if target := os.environ.get("KGE_AR04_V1_EVIDENCE"):
            Path(target).write_text(json.dumps({"elapsedMs": round((perf_counter() - started) * 1000, 2),
                "sourcePins": original_pins,
                "nextSourcePin": self.pins[PROVIDER], "revisions": [activated["revision"], next_active["revision"]],
                "readiness": ready["assessment"], "report": metrics, "publishedAssessment": final,
                "graphCounts": dict(Counter(node["kind"] for node in graph["concepts"].values())),
                "relationshipCounts": dict(Counter(item["type"] for item in graph["assertions"].values())),
                "governance": {"historicalReadable": True, "recovered": True, "sourceRepositoriesInBinding": sorted({
                    graph["evidence"][key]["repositoryId"] for key in binding["evidenceIds"]}),
                    "bindingCount": len(graph["bindings"]), "ambiguousReferences": 1, "approvalRequired": True},
                "scriptedTranscript": self.transcript}, sort_keys=True, indent=2) + "\n", encoding="utf-8")

    def test_preflight_requires_reviewed_intent_and_approved_egress_for_whole_scope(self):
        without_intent = self.start((PROVIDER,), [])
        missing_intent = preflight(without_intent, [self.approvals[PROVIDER]], self.runtime,
                                   policy_version=POLICY_VERSION, **self.auth)
        self.assertFalse(missing_intent["readyForGeneration"])
        self.assertIn("REVIEWED_ACQUISITION_REQUIRED", [row.get("reason") for row in missing_intent["checks"]])
        session = self.start()
        missing = preflight(session, [self.approvals[PROVIDER]], self.runtime, policy_version=POLICY_VERSION, **self.auth)
        self.assertFalse(missing["readyForGeneration"])
        self.assertIn("SOURCE_SCOPE_REQUIRED", [row.get("reason") for row in missing["checks"]])
        self.allow_egress = False
        revoked = preflight(session, list(self.approvals.values()), self.runtime, policy_version=POLICY_VERSION, **self.auth)
        self.assertFalse(revoked["readyForGeneration"])
        self.assertIn("MODEL_EGRESS_DENIED", [row.get("reason") for row in revoked["checks"]])
        self.assertEqual(self.transcript, [])

    def test_changed_source_model_and_policy_fail_closed_on_recovery(self):
        for alteration in ("source", "model", "policy", "mechanisms"):
            with self.subTest(alteration=alteration):
                session, ready = self.prepare(self.start((PROVIDER,)), (PROVIDER,))
                self.interrupt_after_read(session, ready, PROVIDER)
                previous_calls = len(self.transcript)
                if alteration == "source":
                    self.commit(PROVIDER, "Change source during the interrupted run")
                    self.approve_source(PROVIDER)
                self.reopen(identity="changed-planner" if alteration == "model" else "scripted-planner")
                self.allow_egress = alteration != "policy"
                current = self.guided.read(session["id"], **self.auth)
                changed_contract = (patch("kge_v5.orchestration.lifecycle.mechanism_fingerprint", return_value="changed")
                                    if alteration == "mechanisms" else patch.object(self, "allow_egress", self.allow_egress))
                with changed_contract, self.assertRaisesRegex(RegistryError, "PLAN_STALE"):
                    self.step(current, ready, PROVIDER)
                self.assertEqual(len(self.transcript), previous_calls)
                self.allow_egress = True
