"""Offline proof controls and opt-in replay of the exact Petclinic source pair."""

from hashlib import sha256
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import time
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from kge_v5.__main__ import Commands, parser
from kge_v5.cli_host import LocalHost
from kge_v5.acquisition.adaptive import AdaptiveBudget, run_investigation
from kge_v5.acquisition.investigation import InvestigationTools
from kge_v5.graph.compiler import compile_graph
from kge_v5.graph.explorer import explorer_payload
from kge_v5.graph.ontology import ModelError
from kge_v5.graph.publication import RevisionStore
from kge_v5.graph.query import GraphQuery, TraversalBudget
from kge_v5.graph.reconcile import prepare_contribution, reconcile
from kge_v5.orchestration.lifecycle import GuidedSessions, preflight
from kge_v5.sources.onboarding import SourceOnboarding
from kge_v5.proof.angular_http_caller import enumerate_get_occurrences, prove_get_method, prove_get_occurrence
from kge_v5.proof.guided_http import (_angular_selection, admit_angular_caller, admit_angular_native_selection,
                                      approve_angular_native_selection, check_relevance_dispatch, prepare_angular_native_selection)
from kge_v5.proof.verification import VerificationLedger
from kge_v5.providers.local_http_prompt import MODEL_DIGEST, PETCLINIC_HTTP_METHODS, compact_messages, prompt_bound
from kge_v5.providers.local_http_qualification import AngularLocalHttpQualification, MODEL, PETCLINIC_OBJECTIVE
from kge_v5.providers.local_http_qualification import LocalHttpAttempts
from kge_v5.providers.local_http_qualification import PetclinicRelevance, relevance_occurrences
from kge_v5.providers.model_ollama import OllamaProvider
from kge_v5.orchestration.queue import IngestionQueue
from kge_v5.sources.registry import RegistryError, _digest, _load, approve_registry, setup
from kge_v5.orchestration.runtime import IngestionRuntime
from kge_v5.sources.evidence import Locator, SnapshotReader
from kge_v5.sources.source import LocalBinding, propose_source_scope
from test_source import git


class AngularCallerProofTests(TestCase):
    service = """import { Injectable, inject } from '@angular/core';
import { environment } from '../environments/environment';
import { HttpClient } from '@angular/common/http';
export class BookService {
  private http = inject(HttpClient);
  base = environment.api + 'books';
  find(book: number): Observable<Book> {
    return this.http
      .get<Book>(this.base + '/' + book);
  }
}
"""

    def test_direct_named_method_and_only_its_actual_return(self):
        path = "src/book.service.ts"
        prove = lambda source: prove_get_method(path, source, "/books/{book}")
        self.assertEqual(prove(self.service), ("BookService.find", (7, 9), (8, 9)))
        variants = (
            self.service.replace("return this", "return\n    this"),
            self.service.replace(".get<Book>", ".put<Book>"),
            self.service.replace("return this", "return wrapper(() => this").replace("book);", "book));"),
            self.service.replace("  find(book", "  constructor() { this.http = substitute; }\n  find(book"),
            self.service.replace("@angular/core", "./lookalike"),
            self.service.replace("  find(book", "  *find(book"),
            self.service.replace("export class BookService {", "export class BookService {}\nclass Other {"),
            self.service.replace("  find(book", "  distraction = `value`;\n  find(book"),
        )
        for variant in variants:
            with self.subTest(source=variant):
                self.assertIsNone(prove(variant))

    def test_selected_occurrence_derives_route_and_owner_for_renamed_source(self):
        path = "src/book.service.ts"
        self.assertEqual(prove_get_occurrence(path, self.service, (8, 9)),
                         ("/books/{book}", "BookService.find", (7, 9), (8, 9)))
        renamed = (self.service.replace("BookService", "LibraryService").replace("find(", "getCopy(")
                   .replace("'books'", "'copies'").replace("book", "copy"))
        self.assertEqual(prove_get_occurrence(path, renamed, (8, 9)),
                         ("/copies/{copy}", "LibraryService.getCopy", (7, 9), (8, 9)))
        self.assertIsNone(prove_get_occurrence(path, self.service, (9, 9)))
        same_route = self.service.replace("  find(book", "  duplicate(book: number): Observable<Book> {\n"
                                         "    return this.http.get<Book>(this.base + '/' + book);\n  }\n  find(book")
        self.assertIsNone(prove_get_occurrence(path, same_route, (11, 12)))
        different_method = self.service.replace(".get<Book>", ".put<Book>")
        self.assertIsNone(prove_get_occurrence(path, different_method, (8, 9)))

    def test_enumeration_preserves_supported_choices_and_omits_a_nearby_unproved_call(self):
        source = ("\n\n" + self.service.replace("BookService", "LibraryService")
                  .replace("'books'", "'copies'").replace("find(", "getCopy("))
        nearby = ("  other = environment.api + 'loans';\n"
                  "  loan(book: number): Observable<Book> {\n"
                  "    return this.http.get<Book>(this.other + '/' + book);\n"
                  "  }\n")
        source = source[:source.rindex("}")] + nearby + "}\n"
        pool = enumerate_get_occurrences("src/library.service.ts", source)
        self.assertEqual(pool, (("/copies/{book}", "LibraryService.getCopy", (9, 11), (10, 11)),
                                ("/loans/{book}", "LibraryService.loan", (14, 15), (15, 15))))
        self.assertEqual(enumerate_get_occurrences("src/library.service.ts", source.replace(".get<Book>(this.other",
                         ".put<Book>(this.other")), pool[:1])

    def test_renamed_relevance_fixture_can_distinguish_collection_from_detail(self):
        path = "src/library.service.ts"
        text = self.service.replace("BookService", "LibraryService").replace("'books'", "'volumes'")
        nearby = ("  list(): Observable<Book[]> {\n"
                  "    return this.http.get<Book[]>(this.base);\n"
                  "  }\n")
        text = "\n\n" + text[:text.rindex("}")] + nearby + "}\n"
        choices = relevance_occurrences(path, text)
        self.assertEqual([route for _, route in choices], ["/volumes/{book}", "/volumes"])
        self.assertEqual(prove_get_occurrence(path, text, choices[0][0])[1], "LibraryService.find")
        self.assertIsNone(prove_get_occurrence(path, text, choices[1][0]))
        with self.assertRaisesRegex(RegistryError, "PETCLINIC_RELEVANCE_AMBIGUOUS"):
            relevance_occurrences(path, text[:text.rindex("}")] + nearby + "}\n")

    def test_relevance_renderer_preserves_reviewed_goal_with_reversed_call_order(self):
        options = {key: {"route": route, "claim": {"attributes": {"firstLine": line, "lastLine": line}}}
                   for key, route, line in (("first", "/copies/{code}", 7), ("second", "/loans/{code}", 12))}
        goals = ("Which request retrieves an individual copy?", "Which request retrieves an individual loan?")
        for role, choices in (("adaptive-planner", options), ("adaptive-verifier", dict(reversed(list(options.items()))))):
            packet = {"role": role, "requirement": {"requirementId": "renamed"}, "feedback": [],
                      "remaining": {"modelCalls": 1, "toolCalls": 0}}
            rendered = []
            for goal in goals:
                packet["requirement"]["objective"] = goal
                rendered.append(compact_messages(packet, candidates=choices)[1]["content"])
            self.assertNotEqual(*rendered)
            for index, message in enumerate(rendered):
                self.assertIn(goals[index], message)
                self.assertNotIn(goals[1 - index], message)
                self.assertNotIn("owner-detail", message)
                self.assertEqual([line.split()[2] for line in message.splitlines() if " GET /" in line],
                                 [row["route"] for row in choices.values()])


class PetclinicFirstReadTests(TestCase):
    def setUp(self):
        roles = tuple((name, "1", "ollama-local:" + name) for name in ("generation", "verification"))
        self.profile = AngularLocalHttpQualification.from_host_profile("enterprise:petclinic-test", roles, {
            "callerRepositoryId": "repo:angular", "providerRepositoryId": "repo:rest", "runId": "run",
            "sessionId": "session", "runtimeDigest": "1" * 64, "deploymentDigest": "2" * 64,
            "expires": int(time()) + 300,
        })
        self.requirement = {"requirementId": "fixture", "category": "call", "readExtents": self.profile.extents()}
        verification = TemporaryDirectory()
        self.addCleanup(verification.cleanup)
        self.ledger = VerificationLedger(verification.name, self.profile.enterprise)
        self.attempts = LocalHttpAttempts(self.profile, {"binding": "job"}, Mock(), "session", 30, Mock(), (),
                                          ledger=self.ledger)
        self.transport = Mock()

    def test_no_partial_feedback_or_wrong_role_at_transport_boundary(self):
        for role, packet_role, code in (("generation", "adaptive-planner", "GUIDED_HTTP_EVIDENCE_MISMATCH"),
                                        ("verification", "adaptive-planner", "INVALID_LOCAL_HTTP_PACKET")):
            request = {"role": packet_role, "requirement": self.requirement, "feedback": [],
                       "remaining": {"modelCalls": 4}}
            with self.subTest(role=role), self.assertRaisesRegex(RegistryError, code):
                self.attempts.invoke(role, request, self.transport, {})
        self.transport.assert_not_called()
        self.assertEqual(self.attempts.report()["attempts"], [])

    def test_relevance_restored_reply_requires_immutable_measured_receipt(self):
        profile = PetclinicRelevance(**vars(self.profile))
        attempts = LocalHttpAttempts(profile, {"binding": "approved-job"}, Mock(), "session", 30, Mock(), (),
                                     ledger=self.ledger)
        envelope = {"dummy": "offline"}
        body = json.dumps(envelope, ensure_ascii=True).encode("ascii")
        row = {"role": "generation", "outcome": "REPLIED", "payloadBytes": len(body),
               "packetDigest": sha256(body).hexdigest(), "reservationDigest": "reservation",
               "reply": {"plan": {"candidates": [{"choice": "first"}]}, "total_tokens": 7,
                         "prompt_tokens": 4, "completion_tokens": 3}}
        row["replyDigest"] = _digest((row["reservationDigest"], row["reply"]))
        row["measuredReplyReceipt"] = self.ledger._record("petclinic-model-reply",
                                                         attempts._measured_reply(row, row["reply"]))
        attempts.record["attempts"].append(row)
        self.assertEqual(attempts.resume("generation", 1, 0, lambda: envelope).plan, row["reply"]["plan"])
        row["reply"]["plan"]["candidates"][0]["choice"] = "other"
        row["replyDigest"] = _digest((row["reservationDigest"], row["reply"]))
        with self.assertRaisesRegex(RegistryError, "LOCAL_HTTP_CHECKPOINT_STALE"):
            attempts.resume("generation", 1, 0, lambda: envelope)

    def test_relevance_packet_rejects_missing_changed_or_sensitive_reviewed_goal(self):
        profile = PetclinicRelevance(**vars(self.profile))
        protected = "isolated-review-protected-value"
        goal = "Which request retrieves an individual copy?"
        attempts = LocalHttpAttempts(profile, {"binding": "approved-job"}, Mock(), "session", 30, Mock(), (protected,),
                                     ledger=self.ledger, approved_objective=goal)
        feedback = [{"result": {"observationId": "observation:" + str(index) * 64}} for index in range(4)]
        for role in ("adaptive-planner", "adaptive-verifier"):
            packet = {"role": role, "requirement": {"requirementId": "fixture"}, "feedback": feedback,
                      "remaining": {"modelCalls": 1}}
            for objective in ({}, {"objective": "Which request retrieves a loan?"}):
                with self.assertRaisesRegex(RegistryError, "PETCLINIC_DISPATCH_STALE"):
                    attempts.envelope({**packet, "requirement": {**packet["requirement"], **objective}})
        attempts.approved_objective = protected
        packet["requirement"]["objective"] = protected
        with self.assertRaisesRegex(RegistryError, "SENSITIVE_INTAKE"):
            attempts.envelope(packet)

    def tools(self, role, execute):
        reader = SimpleNamespace(_scope=SimpleNamespace(enterprise="enterprise:petclinic-test", registry_revision="r"),
                                 snapshot_id="snapshot", _protected_values=(), authorize=Mock())
        return SimpleNamespace(reader=reader, destination="ollama-local:" + role, root=".", excluded_roots=(),
                               allowed_tools=("read",), max_reads=4, max_bytes=9002, validate=Mock(), execute=execute)

    def test_missing_read_and_interrupted_checkpoint_block_dispatch_and_resend(self):
        tools = self.tools("generation", Mock(return_value={"status": "UNAVAILABLE"}))
        snapshots = []
        def run(**changes):
            return run_investigation(self.requirement, tools, self.transport, budget=AdaptiveBudget(tool_calls=4),
                                     http_call="angular", local_attempts=self.attempts,
                                     checkpoint=lambda record: snapshots.append(deepcopy(record)), **changes)
        result = run()
        self.assertEqual(result["reason"], "GUIDED_HTTP_EVIDENCE_MISMATCH")
        interrupted = snapshots[0]
        self.assertEqual(interrupted["results"][0]["result"]["status"], "INTERRUPTED")
        with self.assertRaisesRegex(RegistryError, "LOCAL_HTTP_CHECKPOINT_STALE"):
            run(resume=interrupted)
        with self.assertRaisesRegex(RegistryError, "ADAPTIVE_CHECKPOINT_STALE"):
            run(resume=interrupted, verification=True)
        tools.execute.assert_called_once()
        self.transport.assert_not_called()

    def test_role_revocation_after_checkpoint_prevents_read(self):
        tools = self.tools("verification", Mock())
        self.attempts.authorize.side_effect = [None, RegistryError("VERIFICATION_EGRESS_DENIED")]
        with self.assertRaisesRegex(RegistryError, "VERIFICATION_EGRESS_DENIED"):
            run_investigation(self.requirement, tools, self.transport, budget=AdaptiveBudget(tool_calls=4),
                              http_call="angular", local_attempts=self.attempts, verification=True)
        tools.execute.assert_not_called()
        self.transport.assert_not_called()

    def test_unsupported_is_a_terminal_choice_after_governed_reads(self):
        for role, field in (("generation", "candidates"), ("verification", "witnesses")):
            with self.subTest(role=role):
                tools = self.tools(role, Mock(return_value={"status": "OK", "kind": "UNTRUSTED_SOURCE"}))

                def reply(packet):
                    self.assertEqual(tools.execute.call_count, 4)
                    self.assertEqual(len(packet["feedback"]), 4)
                    self.assertEqual(packet["tools"], [])
                    return {"requirementId": "fixture", "status": "UNSUPPORTED", "actions": [], field: []}

                with patch.object(self.attempts, "finish"):
                    outcome = run_investigation(self.requirement, tools, reply, budget=AdaptiveBudget(tool_calls=4),
                                                http_call="angular", local_attempts=self.attempts,
                                                verification=role == "verification")
                self.assertEqual(outcome["status"], "UNSUPPORTED_INTERPRETATION")
                self.assertEqual(outcome["candidates"], [])

    def test_completed_reads_without_an_attempt_cannot_resume_a_saved_claim(self):
        tools = self.tools("generation", None)

        def execute(*_):
            tools.source_reads += 1
            return {"status": "OK", "kind": "UNTRUSTED_SOURCE"}

        tools.execute = execute
        saved = []

        def checkpoint(record):
            if len(record["results"]) == 4 and record["results"][-1].get("firstReadDigest"):
                saved.append(record)
                raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            run_investigation(self.requirement, tools, self.transport, budget=AdaptiveBudget(tool_calls=4),
                              http_call="angular", local_attempts=self.attempts, checkpoint=checkpoint)
        with self.assertRaisesRegex(RegistryError, "LOCAL_HTTP_CHECKPOINT_STALE"):
            run_investigation(self.requirement, tools, self.transport, budget=AdaptiveBudget(tool_calls=4),
                              http_call="angular", local_attempts=self.attempts,
                              resume={**saved[0], "status": "AWAITING_VERIFICATION"})
        self.transport.assert_not_called()

    def test_measured_reply_receipt_rejects_changed_claims_and_disposition(self):
        for role, field in (("generation", "candidates"), ("verification", "witnesses")):
            with self.subTest(role=role):
                request = self.packet(role)
                packet_map = self.attempts._packet_map(request)
                claim = self.claim(packet_map)
                reply = {"plan": {"requirementId": "fixture", "status": "SUBMIT", "actions": [], field: [claim]},
                         "total_tokens": 24, "prompt_tokens": 19, "completion_tokens": 5}
                encoded = json.dumps(self.attempts.envelope(request), ensure_ascii=True, allow_nan=False).encode("ascii")
                row = {"role": role, "outcome": "REPLIED", "reply": reply,
                       "reportedTokens": 24, "promptTokens": 19, "completionTokens": 5,
                       "handleMapDigest": _digest(packet_map), "packetDigest": sha256(encoded).hexdigest(),
                       "payloadBytes": len(encoded)}
                row["reservationDigest"] = self.attempts._reservation_digest(row)
                row["replyDigest"] = _digest((row["reservationDigest"], reply))
                self.attempts.record["attempts"].append(row)
                terminal = {"binding": role + ":scope", "status": "AWAITING_VERIFICATION",
                            "reason": "PLANNER_SUBMISSION", "candidates": [claim]}
                self.attempts.finish(role, None, terminal=terminal, request=request)
                self.attempts.check_terminal(role, terminal, request)
                self.assertEqual(terminal["candidates"][0]["observationIds"], list(packet_map.values()))
                durable = self.ledger._get("local-http-terminal", row["terminalReceipt"])
                self.assertEqual(durable["rawReply"]["plan"][field], [claim])
                self.assertEqual(durable["handleMap"], packet_map)
                for modified in ({**terminal, "candidates": []}, {**terminal, "status": "DEFERRED"},
                                 {**terminal, "binding": "different-scope"}):
                    with self.assertRaisesRegex(RegistryError, "LOCAL_HTTP_CHECKPOINT_STALE"):
                        self.attempts.check_terminal(role, modified, request)
                stale = {**request, "remaining": {**request["remaining"], "modelCalls": 3}}
                with self.assertRaisesRegex(RegistryError, "LOCAL_HTTP_CHECKPOINT_STALE"):
                    self.attempts.check_terminal(role, terminal, stale)
                self.assertNotIn("reply", self.attempts.report()["attempts"][-1])

    def packet(self, role):
        feedback = [{"result": {"observationId": "observation:" + str(index) * 64, "text": "fixture",
                                 "evidence": extent}} for index, extent in enumerate(self.profile.extents(), 1)]
        return {"role": "adaptive-planner" if role == "generation" else "adaptive-verifier",
                "requirement": self.requirement, "feedback": feedback, "tools": [],
                "semanticKinds": {"angular-http-call": {}}, "remaining": {"modelCalls": 4, "toolCalls": 0}}

    @staticmethod
    def claim(packet_map):
        return {"kind": "angular-http-call", "attributes": {"method": "GET", "firstLine": 2, "lastLine": 3},
                "observationIds": list(packet_map), "anchorObservationId": list(packet_map)[-1]}

    def test_handle_and_method_choices_are_packet_local_and_exact(self):
        request = self.packet("generation")
        current = self.attempts._packet_map(request)
        foreign = self.attempts._packet_map(self.packet("verification"))
        stale = self.attempts._packet_map({**request, "remaining": {**request["remaining"], "modelCalls": 3}})
        schema = self.attempts.envelope(request)["format"]["properties"]["candidates"]["items"]["properties"]
        self.assertEqual(schema["attributes"]["properties"]["method"]["enum"], list(PETCLINIC_HTTP_METHODS))
        self.assertEqual(schema["attributes"]["required"], ["method", "firstLine", "lastLine"])
        self.assertEqual(schema["anchorObservationId"]["enum"], list(current))
        self.assertTrue(set(current).isdisjoint(foreign))
        self.assertTrue(set(current).isdisjoint(stale))
        raw = self.claim(current)
        expected = self.attempts._canonical_claims([raw], current)[0]
        self.assertEqual(expected["observationIds"], list(current.values()))
        self.assertEqual(expected["anchorObservationId"], list(current.values())[-1])
        for modified in ({**raw, "observationIds": list(current)[:3]},
                         {**raw, "observationIds": [next(iter(current))] * 4},
                         {**raw, "observationIds": [*list(current)[:3], "unknown"]},
                         self.claim(foreign), self.claim(stale), expected,
                         {**raw, "anchorObservationId": next(iter(foreign))},
                         {**raw, "attributes": {"method": "GET", "firstLine": 2}},
                         {**raw, "attributes": {"method": "GET", "firstLine": True, "lastLine": 3}},
                         {**raw, "attributes": {"method": "GET", "firstLine": 4, "lastLine": 3}},
                         {**raw, "attributes": {**raw["attributes"], "method": "get"}}):
            with self.assertRaisesRegex(RegistryError, "INVALID_PETCLINIC_RESPONSE"):
                self.attempts._canonical_claims([modified], current)


class PinnedPetclinicTests(TestCase):
    def test_exact_pair_through_offline_guided_publication(self):
        configured = os.environ.get("KGE_PETCLINIC_PINS")
        if not configured:
            self.skipTest("KGE_PETCLINIC_PINS is required for exact offline replay")
        with TemporaryDirectory() as directory:
            self._replay(Path(directory), Path(configured).resolve())

    def test_exact_relevance_pair_uses_reviewed_handle_choices(self):
        configured = os.environ.get("KGE_PETCLINIC_PINS")
        if not configured:
            self.skipTest("KGE_PETCLINIC_PINS is required for exact offline replay")
        with TemporaryDirectory() as directory:
            self._replay(Path(directory), Path(configured).resolve(), relevance=True)

    def _replay(self, root, pins, relevance=False):
        enterprise = "enterprise:petclinic-offline"
        client, server = "repo:angular", "repo:rest"
        commits = {client: "9b5c39c0ec4f04b2ceee40611ccf4a39af46e4fe",
                   server: "3c1dadd3bcc6a1f2280382244d3681e6a23802a1"}
        trees = {client: "71064dff61d6c3e50476b643eca2dd6c37241fb7",
                 server: "c6df6f8e8db23bbf4f06474fb30910d01ff7dd8c"}
        origins = {client: AngularLocalHttpQualification.caller_origin,
                   server: AngularLocalHttpQualification.provider_origin}
        checkouts = {}
        for name, repo in (("angular", client), ("rest", server)):
            checkout = pins / name
            self.assertEqual(git(checkout, "rev-parse", "HEAD"), commits[repo])
            self.assertEqual(git(checkout, "rev-parse", "HEAD^{tree}"), trees[repo])
            self.assertEqual(git(checkout, "status", "--porcelain"), "")
            checkouts[repo] = root / name
            shutil.copytree(checkout, checkouts[repo])
            git(checkouts[repo], "config", "--local", "remote.origin.url", origins[repo])
        workspace = root / "knowledge"
        workspace.mkdir()
        denied = set()

        def policy(actor, operation, scope):
            if isinstance(scope, tuple) and (operation, scope[-1]) in denied:
                return False
            if operation in {"approve_registry", "approve_source_scope", "approve_change",
                             "approve_native_http_selection", "approve_petclinic_dispatch", "review_petclinic_dispatch"}:
                return actor == "reviewer"
            if operation in {"publish_change", "publish_source_revision"}:
                return actor == "publisher"
            if operation == "read_revision":
                return actor == "reader"
            if operation in {"model_egress", "qualify_petclinic_local_http_live"} and scope[1] != client:
                return False
            return actor == "operator"

        operator = {"actor": "operator", "policy": policy}
        review = {"actor": "reviewer", "policy": policy}
        read = {"actor": "reader", "policy": policy}
        service_key = "http-" + sha256(b"http://localhost:9966/petclinic/api/").hexdigest()
        draft = setup(workspace, {"enterpriseId": enterprise,
            "repositories": [{"id": repo, "name": repo} for repo in commits],
            "providerMappings": [{"serviceKey": service_key, "repositoryId": server}]}, **operator)
        approve_registry(workspace, draft, draft["digest"], **review)
        state = root / "cli-review" if relevance else root
        store = RevisionStore(state / ("publication" if relevance else "published"), enterprise)
        queue = IngestionQueue(root / "queue", workspace, enterprise, store)
        onboarding = SourceOnboarding(workspace, root / "sources", enterprise)
        sessions = GuidedSessions(root / "sessions", workspace, enterprise, queue)
        approvals = []
        for repo, commit in commits.items():
            onboarding.bind(LocalBinding(repo, checkouts[repo], origins[repo]), **operator)
            proposal = propose_source_scope(workspace, enterprise, repo, commit, **operator)
            approvals.append(onboarding.approve(proposal, proposal["digest"], **review))
        session = sessions.save({"mode": "adaptive", "profile": "petclinic", "objective": PETCLINIC_OBJECTIVE,
                                 "sources": [{"location": origins[repo], "commit": commit, "repositoryId": repo}
                                             for repo, commit in commits.items()],
                                 "limits": {"timeout": 120}, "knowledgeRequirements": [
                                     {"repositoryId": client, "category": "call", "format": ".ts"}]}, **operator)
        token = "offline-provider-test-token" * 2
        roles = {name: {"type": "ollama", "url": "http://127.0.0.1:11434", "allowLoopbackHttp": True,
                        "localOnly": True, "model": MODEL, "modelDigest": MODEL_DIGEST, "contextTokens": 8192,
                        "timeoutSeconds": 120, "think": False, "identity": name, "version": "1",
                        "destination": f"ollama-local:{name}"} for name in ("generation", "verification")}
        with patch.dict(os.environ, {"KGE_ACCESS_TOKEN": token}):
            host = LocalHost({"enterpriseId": enterprise, "workspace": str(workspace),
                "stateDirectory": str(root / "host"), "principals": {
                    "operator": {"tokenSha256": sha256(token.encode()).hexdigest()}}, "models": {"petclinic": roles},
                "petclinicLocalHttp": {"petclinic": {"callerRepositoryId": client, "providerRepositoryId": server,
                    "runId": "offline-test", "sessionId": session["id"], "runtimeDigest": "1" * 64,
                    "deploymentDigest": "2" * 64, "expires": int(time()) + 900,
                    **({"selectionMode": "relevance"} if relevance else {})}}}, workspace)
        factory = host.adapter_factory()
        runtime = IngestionRuntime(onboarding, queue, store, adapter_factory=factory)
        profile = factory.guided_http_profile("petclinic")
        intake = session["intake"]
        for sources in (intake["sources"][:1], [{**row, "commit": "0" * 40}
                         if row["repositoryId"] == server else row for row in intake["sources"]]):
            with self.assertRaisesRegex(RegistryError, "GUIDED_HTTP_SCOPE_MISMATCH"):
                profile.check_intake({**intake, "sources": sources})
        denied.add(("model_egress", "ollama-local:verification"))
        withheld = preflight(session, approvals, runtime, policy_version="offline", **operator)
        self.assertFalse(withheld["readyForGeneration"])
        self.assertIn("VERIFICATION_EGRESS_DENIED", [item.get("reason") for item in withheld["checks"]])
        denied.clear()
        ready = preflight(session, approvals, runtime, policy_version="offline", **operator)
        self.assertTrue(ready["readyForGeneration"], ready["checks"])
        self.assertEqual([item["repositoryId"] for item in ready["jobs"] if item.get("deterministicHttpProvider")],
                         [server])
        session = sessions.save_readiness(session, ready, **operator)
        calls = []
        captures = os.environ.get("KGE_PETCLINIC_RESPONSE_CAPTURES")
        reads_by_role = {roles[name]["destination"]: [] for name in roles}
        execute = InvestigationTools.execute

        def record_read(tools, name, arguments):
            result = execute(tools, name, arguments)
            self.assertEqual(name, "read")
            reads_by_role[tools.destination].append({"result": result})
            return result

        route, symbol = "/owners/{ownerId}", "OwnerService.getOwnerById"
        handles = {}

        def respond(provider, path, _deadline, payload=None, **options):
            if path == "/api/version":
                return {"version": "0.40.16"}
            if path == "/api/status":
                return {"cloud": {"disabled": True}}
            if path == "/api/tags":
                return {"models": [{"model": MODEL, "digest": MODEL_DIGEST}]}
            self.assertEqual(path, "/api/chat")
            options["authorize"]()
            schema = payload["format"]
            field = "candidates" if "candidates" in schema["required"] else "witnesses"
            text = payload["messages"][1]["content"]
            if relevance:
                prefix = "g" if field == "candidates" else "v"
                self.assertIn("Remaining calls 1", text)
                offered = dict(re.findall(r"(?m)^([gv][0-9a-f]{24}-[1-8]) GET (\S+) lines ", text))
                self.assertEqual(list(offered.values()), ["/owners", route])
                self.assertEqual(schema["properties"][field]["items"]["properties"]["choice"]["enum"], list(offered))
                self.assertTrue(all(key.startswith(prefix) for key in offered))
                self.assertNotIn("OwnerRestControllerV1", text)
                self.assertIn(f"Reviewed objective: {json.dumps(PETCLINIC_OBJECTIVE)}", text)
                self.assertNotIn("Angular owner-detail request", text)
                self.assertEqual(len(reads_by_role[provider.destination]), 4)
                self.assertNotIn(reads_by_role[provider.destination][0]["result"]["observationId"], text)
                handles[field] = offered
                calls.append((field, prompt_bound(payload), len(json.dumps(payload, ensure_ascii=True).encode("ascii"))))
                plan = {"requirementId": schema["properties"]["requirementId"]["const"], "actions": [],
                        "status": "SUBMIT", field: [{"choice": next(key for key, value in offered.items() if value == route)}]}
                return {"done": True, "model": MODEL, "message": {"role": "assistant", "content": json.dumps(plan)},
                        "prompt_eval_count": 40, "eval_count": 20}
            self.assertNotIn(PETCLINIC_OBJECTIVE, text)
            self.assertIn("local Angular owner-detail HTTP call", text)
            self.assertNotIn("…", text)
            self.assertNotIn(route, text)
            self.assertNotIn("OwnerRestControllerV1", text)
            self.assertNotIn(symbol, text)
            calls.append((field, prompt_bound(payload), len(json.dumps(payload, ensure_ascii=True).encode("ascii"))))
            reads = re.findall(r"(?m)^Excerpt ([gv][0-9a-f]{12}-[1-4]) (\S+) ", text)
            plan = {"requirementId": schema["properties"]["requirementId"]["const"], "actions": [], field: []}
            self.assertEqual(schema["properties"]["actions"]["maxItems"], 0)
            self.assertEqual(len(reads), 4)
            choices = schema["properties"][field]["items"]["properties"]
            self.assertEqual([key for key, _ in reads], choices["anchorObservationId"]["enum"])
            self.assertEqual(len(reads_by_role[provider.destination]), 4)
            self.assertNotIn(reads_by_role[provider.destination][0]["result"]["observationId"], text)
            plan.update(status="SUBMIT")
            capture_claim = {"kind": "angular-http-call", "attributes": {"method": "GET", "firstLine": 30,
                    "lastLine": 31}, "observationIds": [key for key, _ in reads],
                    "anchorObservationId": next(key for key, file in reads if file == profile.caller_path)}
            if captures:
                # Historical replies remain unchanged. The scripted reply selects an occurrence independently.
                ordinal = 1 if field == "candidates" else 2
                original = json.loads((Path(captures) / f"chat-{ordinal}-result.json").read_bytes())
                original_plan = json.loads(original["reply"]["message"]["content"])
                submitted, = original_plan[field]
                self.assertEqual(original_plan["status"], "SUBMIT")
                self.assertEqual(original_plan["actions"], [])
                with self.assertRaisesRegex(RegistryError, "INVALID_PETCLINIC_RESPONSE"):
                    LocalHttpAttempts._canonical_claims([submitted], dict(reads))
            plan[field] = [capture_claim]
            return {"done": True, "model": MODEL, "message": {"role": "assistant", "content": json.dumps(plan)},
                    "prompt_eval_count": 40, "eval_count": 20}

        with (patch.object(OllamaProvider, "_request", autospec=True, side_effect=respond) as transport,
              patch.object(InvestigationTools, "execute", new=record_read),
              patch("kge_v5.acquisition.adaptive_execution.admit_angular_caller", wraps=admit_angular_caller) as admit):
            sessions.run(session, ready["planDigest"], runtime, repository=server, policy_version="offline", **operator)
            self.assertEqual(calls, [])
            session = sessions.read(session["id"], **operator)
            options = {}
            if relevance:
                self.assertIsInstance(profile, PetclinicRelevance)
                options["dispatch_approval"] = self._approve_relevance_cli(
                    runtime, sessions, store, session, ready, operator, review, client, denied)
                transport.assert_not_called()
            staged = sessions.run(session, ready["planDigest"], runtime, repository=client, policy_version="offline",
                                  **options, **operator)
        self.assertEqual([field for field, _, _ in calls], ["candidates", "witnesses"])
        admit.assert_called_once()
        proof_inputs, receipt_inputs = admit.call_args
        proof_reader, baseline, proof_ledger, enrolled, investigations, independent = proof_inputs
        altered = deepcopy(independent)
        next(iter(altered.values()))["candidates"][0]["attributes"]["lastLine"] = 30
        withheld, reason = admit_angular_caller(proof_reader, baseline, proof_ledger, enrolled,
                                               investigations, altered, **receipt_inputs)
        self.assertIs(withheld, baseline)
        self.assertEqual(reason, "INDEPENDENT_HTTP_WITNESS_REQUIRED")
        exact_receipts = receipt_inputs["receipts"]
        swapped = {"generation": exact_receipts["verification"], "verification": exact_receipts["generation"]}
        with self.assertRaisesRegex(RegistryError, "VERIFICATION_MISMATCH"):
            admit_angular_caller(*proof_inputs, **{**receipt_inputs, "receipts": swapped})
        if relevance:
            self.assertTrue(handles["candidates"].keys().isdisjoint(handles["witnesses"].keys()))
            adjacent_generation, adjacent_verified = deepcopy(investigations), deepcopy(independent)
            for role in (adjacent_generation[0][1], next(iter(adjacent_verified.values()))):
                role["candidates"][0]["attributes"].update(firstLine=24, lastLine=25)
            withheld, reason = admit_angular_caller(proof_reader, baseline, proof_ledger, enrolled,
                                                   adjacent_generation, adjacent_verified, **receipt_inputs)
            self.assertIs(withheld, baseline)
            self.assertEqual(reason, "HTTP_CALLER_UNPROVED")
        proposal = store.review(staged["proposalId"], **operator)
        contribution = proposal["contributions"][client]
        self.assertEqual(contribution["guidedHttpProof"]["kind"], "angular-caller", contribution.get("adaptiveAssessment"))
        attempts = contribution["adaptiveAssessment"]["localHttpUsage"]["attempts"]
        self.assertEqual([row["reportedTokens"] for row in attempts], [60, 60])
        self.assertEqual([row["sourceBytes"] for row in attempts], [1613, 1613])
        scope, binding = onboarding.resume(approvals[0], **operator)
        reader = SnapshotReader(workspace, scope, binding, **operator)
        source = reader.read(Locator(profile.caller_path))
        selected = contribution["guidedHttpProof"]["selectedCall"]
        self.assertEqual((selected["route"], selected["symbol"], selected["startLine"], selected["endLine"]),
                         (route, symbol, 53, 54))
        self.assertEqual(contribution["guidedHttpProof"]["terminalReceipts"],
                         {row["role"]: row["terminalReceipt"] for row in attempts})
        for attempt in attempts:
            role = attempt["role"]
            field = "candidates" if role == "generation" else "witnesses"
            receipt = store.verification_ledger._get("local-http-terminal", attempt["terminalReceipt"])
            claim, = receipt["rawReply"]["plan"][field]
            if relevance:
                self.assertIn(claim["choice"], handles[field])
                measured = store.verification_ledger._get("petclinic-model-reply", receipt["measuredReplyReceipt"])
                self.assertEqual(measured["reply"], receipt["rawReply"])
                attempts_object = object.__new__(LocalHttpAttempts)
                attempts_object.profile = profile
                other_handle = next(iter(handles["witnesses" if role == "generation" else "candidates"]))
                with self.assertRaisesRegex(RegistryError, "INVALID_PETCLINIC_RESPONSE"):
                    attempts_object._canonical_selection([{"choice": other_handle}], receipt["handleMap"])
                continue
            claim_ids = claim["observationIds"]
            wrong_anchor = next(key for key in claim_ids if key != claim["anchorObservationId"])
            for modified in ({**claim, "anchorObservationId": wrong_anchor},
                             {**claim, "attributes": {**claim["attributes"], "method": "POST"}},
                             {**claim, "attributes": {**claim["attributes"], "lastLine": 30}},
                             {**claim, "attributes": {**claim["attributes"], "firstLine": 24, "lastLine": 25}}):
                canonical = LocalHttpAttempts._canonical_claims([modified], receipt["handleMap"])
                result = {"status": "AWAITING_VERIFICATION", "candidates": canonical,
                          "results": reads_by_role[roles[role]["destination"]]}
                wrong = _angular_selection(result, profile.caller_path)
                if wrong is not None:
                    self.assertIsNone(prove_get_occurrence(profile.caller_path, source, wrong[1]))
        with self.assertRaisesRegex(RegistryError, "APPROVAL_REQUIRED"):
            store.publish(proposal["id"], actor="publisher", policy=policy)
        store.approve(proposal["id"], proposal["digest"], **review)
        store.publish(proposal["id"], actor="publisher", policy=policy)
        graph = store.published(**read)
        invoke, = [edge for edge in graph["assertions"].values() if edge.get("angularHttpCaller") == 1]
        caller, ref = invoke["from"], invoke["to"]
        binding, = [row for row in graph["bindings"].values() if row["referenceId"] == ref]
        api = binding["apiId"]
        handler_edge, = [edge for edge in graph["assertions"].values() if edge["from"] == api and edge["type"] == "HANDLED_BY"]
        handler = handler_edge["to"]
        with patch("kge_v5.sources.evidence.SnapshotReader.read", side_effect=AssertionError("graph-only")), \
                patch("kge_v5.sources.evidence.SnapshotReader.for_model", side_effect=AssertionError("graph-only")):
            query = GraphQuery(graph, allowed=lambda *_: True)
            self.assertEqual(query.get(handler)["properties"]["symbol"], "getOwner")
            for start, end, direction, names in ((caller, handler, "outgoing", [caller, api, handler]),
                    (handler, caller, "incoming", [handler, api, caller]),
                    (ref, handler, "outgoing", [ref, api, handler]), (handler, ref, "incoming", [handler, api, ref])):
                path, = query.paths(start, end, direction=direction, edge_types=("INVOKES", "HANDLED_BY"))["paths"]
                self.assertEqual(path["nodeIds"], names)
                self.assertEqual(path["resolvedBindings"][0]["bindingId"], binding["id"])
            self.assertFalse(query.paths(ref, handler, budget=TraversalBudget(depth=1))["paths"])
            if relevance:
                payload = explorer_payload(graph, [caller, handler], allowed=lambda *_: True)
                self.assertEqual(payload["proof"][invoke["id"]]["selectionMode"], "model-relevance-qualified")
                self.assertNotIn("model-relevance-qualified", json.dumps(explorer_payload(
                    graph, [caller, handler], allowed=lambda kind, key: (kind, key) != ("evidence", invoke["evidenceIds"][0]))))
            for blocked in [("binding", binding["id"]), ("reference_state", ref), ("assertion", invoke["id"]),
                            ("assertion", handler_edge["id"]),
                            *(("evidence", key) for key in {*invoke["evidenceIds"], *binding["evidenceIds"]})]:
                scoped = GraphQuery(graph, allowed=lambda kind, key: (kind, key) != blocked)
                self.assertFalse(scoped.paths(ref, handler)["paths"], blocked)
                if blocked[0] == "evidence" and blocked[1] in graph["concepts"][caller]["evidenceIds"]:
                    with self.assertRaisesRegex(ModelError, "NOT_FOUND"):
                        scoped.paths(caller, handler)
                else:
                    self.assertFalse(scoped.paths(caller, handler)["paths"], blocked)
        registry = _load(workspace, enterprise)
        if not relevance:
            self._native_replay(root, proof_reader, baseline, enrolled, session["id"], ready, operator, review,
                                read, registry, proposal, onboarding, approvals, caller, handler)
        wrong = setup(workspace, {"enterpriseId": enterprise,
                                  "providerMappings": [{"serviceKey": service_key, "repositoryId": client}]}, **operator)
        updated = approve_registry(workspace, wrong, wrong["digest"], **review)
        for view in ({**registry, "providerMappings": []}, {**updated, "providerMappings": [
                     mapping for mapping in updated["providerMappings"] if mapping["repositoryId"] == client]}, updated):
            unbound = compile_graph(reconcile(view, proposal["contributions"], ledger=store.verification_ledger))
            self.assertFalse(GraphQuery(unbound, allowed=lambda *_: True).paths(caller, handler)["paths"])
        print(f"Offline Petclinic {graph['revision']}, rendered token bounds and wire bytes {calls}, "
              f"{len(set(invoke['evidenceIds']) | set(binding['evidenceIds']))} decisive citations, "
              "four graph-only paths and three mapping denials")

    def _approve_relevance_cli(self, runtime, sessions, store, session, ready, operator, reviewer, client, denied):
        def command(auth, *args):
            local = SimpleNamespace(runtime=runtime, guided=sessions, store=store, auth=auth,
                                    host=SimpleNamespace(actor=auth["actor"]),
                                    _guided_policy_version=lambda _: "offline")
            parsed = parser().parse_args(["--workspace", "fixture", "--host-config", "fixture", "guide", *args])
            return Commands._guide(local, parsed)

        session_id, plan = session["id"], ready["planDigest"]
        args = ("run", session_id, plan, "--repository", client)
        before = store._pointer()
        with self.assertRaisesRegex(RegistryError, "APPROVAL_REQUIRED"):
            command(operator, *args)
        with self.assertRaisesRegex(RegistryError, "INVALID_TRANSITION"):
            command(operator, *args, "--native-approval", "native-call-approval:" + "0" * 64)
        with self.assertRaisesRegex(RegistryError, "VERIFICATION_REQUIRED"):
            command(operator, *args, "--dispatch-approval", "petclinic-dispatch-approval:" + "0" * 64)
        request = command(operator, "prepare-relevance", session_id, plan)
        self.assertEqual(command(reviewer, "review-relevance", request["id"])["digest"], request["digest"])
        self.assertEqual([row["route"] for row in request["offeredCalls"]], ["/owners", "/owners/{ownerId}"])
        with self.assertRaisesRegex(RegistryError, "APPROVAL_MISMATCH"):
            command(reviewer, "approve-relevance", request["id"], "0" * 64)
        with self.assertRaisesRegex(RegistryError, "ACCESS_DENIED"):
            command(operator, "approve-relevance", request["id"], request["digest"])
        token = "offline-dispatch-review-token-" * 2
        workspace = str(runtime.onboarding.workspace)
        host_config = store.directory.parent / "review-host.json"
        host_config.write_text(json.dumps({"workspace": workspace, "stateDirectory": str(store.directory.parent),
            "enterpriseId": store.enterprise, "principals": {"reviewer": {
                "tokenSha256": sha256(token.encode()).hexdigest(), "grants": {
                    operation: [[session_id, plan]] for operation in ("review_petclinic_dispatch", "approve_petclinic_dispatch")
                }}}}), encoding="utf-8")

        def reviewer_process(*params):
            trap = ("from unittest.mock import patch\nfrom kge_v5.__main__ import main\n"
                    "with patch('kge_v5.providers.model_ollama.OllamaProvider._request', side_effect=AssertionError):\n"
                    "    raise SystemExit(main())")
            result = subprocess.run([sys.executable, "-B", "-c", trap, "--workspace", workspace,
                                     "--host-config", str(host_config), "--json", "guide", *params],
                                    env={**os.environ, "KGE_ACCESS_TOKEN": token}, capture_output=True,
                                    text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

        self.assertEqual(reviewer_process("review-relevance", request["id"])["digest"], request["digest"])
        approval = reviewer_process("approve-relevance", request["id"], request["digest"])["approvalId"]
        profile = runtime.adapter_factory.guided_http_profile(ready["profile"])
        for wrong_session, wrong_ready in (("session:other", ready), (session_id, {**ready, "policyVersion": "stale"})):
            with self.assertRaisesRegex(RegistryError, "PETCLINIC_DISPATCH_STALE"):
                check_relevance_dispatch(store.verification_ledger, approval, session=wrong_session,
                                         ready=wrong_ready, profile=profile, **operator)
        denied.add(("approve_petclinic_dispatch", plan))
        try:
            with self.assertRaisesRegex(RegistryError, "ACCESS_DENIED"):
                command(operator, *args, "--dispatch-approval", approval)
        finally:
            denied.clear()
        with patch("kge_v5.proof.guided_http.time", return_value=request["expires"]):
            with self.assertRaisesRegex(RegistryError, "PETCLINIC_DISPATCH_STALE"):
                command(operator, *args, "--dispatch-approval", approval)
        self.assertEqual(store._pointer(), before)
        self.assertEqual(sessions.read(session_id, **operator)["readiness"]["planDigest"], plan)
        return approval

    def _native_replay(self, root, reader, baseline, profile, session, ready, operator, reviewer, read,
                       registry, historical, onboarding, approvals, caller, handler):
        store = RevisionStore(root / "native-review", reader._scope.enterprise)
        shutil.copytree(root / "published" / "verification", store.verification_ledger.directory)
        ledger = store.verification_ledger
        context = {"session": session, "ready": ready, "objective": PETCLINIC_OBJECTIVE}
        args = reader, baseline, ledger, profile
        with patch.object(OllamaProvider, "_request", side_effect=AssertionError("zero native dispatch")), \
                patch.object(SnapshotReader, "for_model", side_effect=AssertionError("zero model disclosure")):
            request = prepare_angular_native_selection(*args, **context)
            self.assertEqual(request, prepare_angular_native_selection(*args, **context))
            selected, = request["candidates"]
            self.assertEqual(selected["selectedCall"]["symbol"], "OwnerService.getOwnerById")
            digest = request["id"].removeprefix("native-call-request:")
            with self.assertRaisesRegex(RegistryError, "ACCESS_DENIED"):
                approve_angular_native_selection(ledger, request["id"], digest, selected["id"], **operator)
            for wrong_digest, wrong_choice in (("0" * 64, selected["id"]), (digest, "native-call:" + "0" * 64)):
                with self.assertRaisesRegex(RegistryError, "APPROVAL_MISMATCH"):
                    approve_angular_native_selection(ledger, request["id"], wrong_digest, wrong_choice, **reviewer)
            with self.assertRaisesRegex(RegistryError, "VERIFICATION_REQUIRED"):
                admit_angular_native_selection(*args, approval_id=None, **context)
            approval = approve_angular_native_selection(ledger, request["id"], digest, selected["id"], **reviewer)
            reopened = RevisionStore(store.directory, ledger.enterprise)
            args = reader, baseline, reopened.verification_ledger, profile
            for change in ({"session": "stale-session"}, {"objective": "Different reviewed objective"},
                           {"ready": {**ready, "planDigest": "0" * 64}}):
                with self.assertRaisesRegex(RegistryError, "APPROVAL_MISMATCH"):
                    admit_angular_native_selection(*args, approval_id=approval, **{**context, **change})
            with patch.object(reader, "read", side_effect=RegistryError("ACCESS_DENIED")):
                with self.assertRaisesRegex(RegistryError, "ACCESS_DENIED"):
                    admit_angular_native_selection(*args, approval_id=approval, **context)
            extraction = admit_angular_native_selection(*args, approval_id=approval, **context)
            self.assertEqual(extraction["guidedHttpProof"]["mode"], "native-operator-reviewed")
            self.assertNotIn("terminalReceipts", extraction["guidedHttpProof"])
            self.assertEqual(extraction["guidedHttpProof"]["selectionApproval"], approval)
        client, server = profile.caller[0], profile.provider[0]
        contribution = prepare_contribution(client, None, extraction, repository_scope=True,
                                            ledger=reopened.verification_ledger)
        contributions = {client: contribution, server: historical["contributions"][server]}
        model = reconcile(registry, contributions, ledger=reopened.verification_ledger)
        client_scope, server_scope = [onboarding.resume(key, **operator)[0] for key in approvals]
        staged = reopened.propose(model, client_scope, base_revision=None, contributions=contributions,
                                  registry=registry, additional_scopes=(server_scope,), **operator)
        publisher = {"actor": "publisher", "policy": operator["policy"]}
        with self.assertRaisesRegex(RegistryError, "APPROVAL_REQUIRED"):
            reopened.publish(staged["id"], **publisher)
        reopened.approve(staged["id"], staged["digest"], **reviewer)
        reopened.publish(staged["id"], **publisher)
        published = reopened.published(**read)
        invoke, = [row for row in published["assertions"].values() if row.get("angularHttpCaller") == 1]
        self.assertEqual(invoke["properties"]["selectionMode"], "native-operator-reviewed")
        native_binding, = [row for row in published["bindings"].values() if row["referenceId"] == invoke["to"]]
        self.assertEqual(set(invoke["evidenceIds"]), set(selected["evidenceIds"]))
        self.assertEqual((invoke["from"], len(set(invoke["evidenceIds"]) | set(native_binding["evidenceIds"]))),
                         (caller, 10))
        unbound = compile_graph(reconcile({**registry, "providerMappings": []}, contributions,
                                          ledger=reopened.verification_ledger))
        with patch.object(SnapshotReader, "read", side_effect=AssertionError("graph-only")), \
                patch.object(SnapshotReader, "for_model", side_effect=AssertionError("graph-only")):
            query = GraphQuery(published, allowed=lambda *_: True)
            self.assertTrue(query.paths(caller, handler)["paths"])
            self.assertTrue(query.paths(handler, caller, direction="incoming")["paths"])
            self.assertFalse(GraphQuery(unbound, allowed=lambda *_: True).paths(caller, handler)["paths"])
        print(f"Native reviewed Petclinic {published['revision']}, two graph-only paths, ten decisive citations")
