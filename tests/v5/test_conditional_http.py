import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from kge_v5.__main__ import Commands, parser
from kge_v5.graph.compiler import compile_graph
from kge_v5.graph.ontology import ModelError
from kge_v5.graph.publication import RevisionStore
from kge_v5.graph.query import GraphQuery
from kge_v5.graph.reconcile import prepare_contribution, reconcile
from kge_v5.sources.evidence import EvidenceRegistry, Locator, SnapshotReader
from kge_v5.sources.registry import RegistryError
from kge_v5.sources.source import SourceScope, snapshot_identity
from test_publication import policy


ENTERPRISE = "enterprise:conditional-control"
REVISION = "registry:conditional-control"
CALLER = "repo:consumer"
PROVIDER = "repo:provider"
DECLARATION = {"kind": "api.operation", "method": "POST", "path": "/items/{id:.*}/details", "handler": "post"}
CALL = {"kind": "call.observed", "handler": "send", "serviceKey": "service",
        "method": "POST", "path": "/items/{key}/details", "callSite": "send:client:1"}
MAPPING = {"serviceKey": "service", "repositoryId": PROVIDER}
REGISTRY = {
    "enterpriseId": ENTERPRISE, "revision": REVISION,
    "repositories": [{"id": name, "ownershipMode": "repository"} for name in (CALLER, PROVIDER)],
    "providerMappings": [{**MAPPING, "approvalId": "approval:reviewed"}],
    "approvals": {"reviewed": {"changes": {"providerMappings": [MAPPING]}}},
}


class ConditionalHttpTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = RevisionStore(Path(temp.name), ENTERPRISE)
        self.ledger = self.store.verification_ledger
        self.scope_a = SourceScope(ENTERPRISE, REVISION, CALLER, "a" * 40, "reviewer")
        self.scope_b = SourceScope(ENTERPRISE, REVISION, PROVIDER, "b" * 40, "reviewer")
        self.caller = self.sealed(self.scope_a, [CALL, {**CALL, "handler": "other", "callSite": "other:client:1"}],
                                  "assertions", "INVOKES", 0)
        self.provider = self.sealed(self.scope_b, [DECLARATION], "concepts", "APIOperation", 0)
        self.both = {CALLER: self.caller, PROVIDER: self.provider}

    def sealed(self, scope, facts, collection, kind, ordinal):
        # This fixture stands in for independent host proof admission. It never
        # represents a successful native CommonJS mount or provider inventory proof.
        snapshot = snapshot_identity(scope)
        reader = SimpleNamespace(_scope=scope, snapshot_id=snapshot)
        evidence = [EvidenceRegistry._record_text(reader, Locator(f"control-{index}.txt"), str(fact))
                    for index, fact in enumerate(facts)]
        extraction = {"snapshotId": snapshot, "evidence": {row["id"]: row for row in evidence},
                      "candidates": [{**fact, "evidenceIds": [row["id"]]}
                                     for fact, row in zip(facts, evidence, strict=True)],
                      "coverage": [{"state": "INSPECTED"}], "truncated": False}
        extraction["receiptId"] = self.ledger._attest_extraction(extraction, scope)
        fact = prepare_contribution(scope.repository_id, None, extraction, repository_scope=True, ledger=self.ledger)
        targets = [row["id"] for row in fact[collection] if row["kind" if collection == "concepts" else "type"] == kind]
        if targets:
            field = "apiId" if collection == "concepts" else "assertionId"
            fact["conditionalHttpProofs"] = [{field: targets[ordinal], "ruleVersion": 1, "snapshotId": snapshot}]
        return self.ledger._seal_contribution(fact)

    def model(self, contributions=None, registry=REGISTRY):
        return reconcile(registry, self.both if contributions is None else contributions, ledger=self.ledger)

    def test_conditional_hop_is_explicit_symmetric_and_call_site_specific(self):
        graph = compile_graph(self.model())
        self.assertEqual(graph, compile_graph(self.model(dict(reversed(list(self.both.items()))))))
        self.assertEqual(graph["ontologyVersion"], "1.4")
        binding, = graph["bindings"].values()
        caller, operation = graph["assertions"][binding["assertionId"]]["from"], binding["apiId"]
        ref = binding["referenceId"]
        self.assertEqual(graph["concepts"][ref]["properties"]["path"], CALL["path"])
        self.assertEqual(graph["concepts"][operation]["properties"]["path"], DECLARATION["path"])
        with (patch.object(SnapshotReader, "read", side_effect=AssertionError("graph source read")) as read,
              patch.object(SnapshotReader, "_read", side_effect=AssertionError("graph blob read")) as raw):
            query = GraphQuery(graph, allowed=lambda *_: True)
            self.assertEqual(query.details(ref)["reference"], {"state": "unresolved"})
            self.assertEqual(query.connections(caller, direction="outgoing")["items"][0]["neighborId"], ref)
            self.assertFalse(query.paths(operation, caller, direction="incoming")["paths"])
            forward, = query.connections(caller, direction="outgoing", include_conditional=True)["items"]
            incoming = query.connections(operation, direction="incoming", include_conditional=True)["items"]
            reverse, = [row for row in incoming if row["assertion"]["type"] == "INVOKES"]
            self.assertEqual((forward["neighborId"], reverse["neighborId"]), (operation, caller))
            self.assertEqual(forward["assertion"], reverse["assertion"])
            self.assertEqual(forward["assertion"]["to"], ref)
            self.assertNotIn("resolvedTargetId", forward["assertion"])
            resolution = forward["assertion"]["resolution"]
            self.assertEqual(resolution["conditions"], binding["conditions"])
            self.assertEqual(resolution["evidenceIds"], binding["evidenceIds"])
            result = query.traverse([caller], target=operation, include_conditional=True)
            self.assertEqual(result["paths"][0]["resolutions"][0]["bindingId"], binding["id"])
            other = next(item for item in graph["assertions"].values()
                         if item["type"] == "INVOKES" and item["id"] != binding["assertionId"])
            self.assertFalse(query.paths(other["from"], operation, include_conditional=True)["paths"])
            self.assertEqual((read.call_count, raw.call_count), (0, 0))

    def test_visibility_withholds_all_resolution_metadata_in_both_directions(self):
        graph = compile_graph(self.model())
        binding, = graph["bindings"].values()
        operation, ref = binding["apiId"], binding["referenceId"]
        caller = graph["assertions"][binding["assertionId"]]["from"]
        handler = next(edge["to"] for edge in graph["assertions"].values()
                       if edge["type"] == "HANDLED_BY")
        controls = [("evidence", key) for key in binding["evidenceIds"]]
        controls.extend([("binding", binding["id"]), ("reference_state", ref),
                         ("concept", ref), ("concept", operation), ("concept", caller),
                         ("concept", handler), ("concept", PROVIDER), ("concept", CALLER),
                         ("assertion", binding["assertionId"])])
        for denied in controls:
            with self.subTest(denied=denied):
                query = GraphQuery(graph, allowed=lambda kind, key: (kind, key) != denied)
                if denied != ("concept", operation):
                    incoming = query.connections(operation, direction="incoming", include_conditional=True)["items"]
                    self.assertFalse(any(row["neighborId"] == caller for row in incoming))
                if denied != ("concept", caller):
                    outgoing = query.connections(caller, direction="outgoing", include_conditional=True)["items"]
                    self.assertFalse(any("resolution" in row["assertion"] for row in outgoing))
                if denied != ("concept", ref):
                    self.assertNotIn("conditionalCandidates", query.details(ref, include_conditional=True))

    def test_cli_opt_in_uses_existing_query_permissions(self):
        graph = compile_graph(self.model())
        binding, = graph["bindings"].values()
        caller = graph["assertions"][binding["assertionId"]]["from"]
        operation, ref = binding["apiId"], binding["referenceId"]
        commands = Commands.__new__(Commands)
        commands.enterprise = ENTERPRISE
        commands._published = lambda: graph
        commands.host = SimpleNamespace(actor="reader", principals={"reader": {"tokenSha256": "a" * 64}},
                                        policy=lambda *_: True)
        commands_parser = parser()
        args = ["--workspace", ".", "--host-config", "fixture", "connections", caller, "--direction", "outgoing"]
        self.assertEqual(commands._query(commands_parser.parse_args(args))["items"][0]["neighborId"], ref)
        self.assertEqual(commands._query(commands_parser.parse_args([*args, "--include-conditional"]))
                         ["items"][0]["neighborId"], operation)
        commands.host.policy = lambda actor, action, scope: action != "query_binding"
        self.assertEqual(commands._query(commands_parser.parse_args([*args, "--include-conditional"]))
                         ["items"][0]["neighborId"], ref)

    def test_denied_caller_proof_withholds_raw_hop_before_pagination(self):
        graph = compile_graph(self.model())
        binding, = graph["bindings"].values()
        call = graph["assertions"][binding["assertionId"]]
        evidence, = call["evidenceIds"]
        ref = binding["referenceId"]
        other = next(row for row in graph["assertions"].values()
                     if row["type"] == "INVOKES" and row["id"] != call["id"])
        query = GraphQuery(graph, allowed=lambda kind, key: (kind, key) != ("evidence", evidence))
        self.assertEqual(query.connections(call["from"], direction="outgoing")["items"][0]["neighborId"], ref)
        self.assertEqual(query.connections(call["from"], direction="outgoing", include_conditional=True)["items"], [])
        self.assertFalse(query.paths(call["from"], ref, include_conditional=True)["paths"])
        self.assertFalse(query.paths(ref, call["from"], direction="incoming", include_conditional=True)["paths"])
        previous = query.connections(ref, direction="incoming", limit=1)
        self.assertTrue(previous["nextCursor"])
        restricted = query.connections(ref, direction="incoming", limit=1, include_conditional=True)
        self.assertEqual([row["assertion"]["id"] for row in restricted["items"]], [other["id"]])
        self.assertIsNone(restricted["nextCursor"])

        # The same result applies when the graph never had an approved binding.
        unbound = self.model(registry={**REGISTRY, "providerMappings": []})
        disconnected = GraphQuery(compile_graph(unbound), allowed=lambda kind, key: (kind, key) != ("evidence", evidence))
        self.assertEqual(disconnected.connections(ref, direction="incoming", limit=1, include_conditional=True)["items"],
                         restricted["items"])
        provider_only = next(key for key in binding["evidenceIds"] if graph["evidence"][key]["repositoryId"] == PROVIDER)
        fallback = GraphQuery(graph, allowed=lambda kind, key: (kind, key) != ("evidence", provider_only))
        raw, = fallback.connections(call["from"], direction="outgoing", include_conditional=True)["items"]
        self.assertEqual(raw["neighborId"], ref)
        self.assertNotIn("resolution", raw["assertion"])

    def test_mapping_proof_and_route_competition_controls(self):
        self.assertFalse(self.model({CALLER: self.caller})["bindings"])
        self.assertFalse(self.model({PROVIDER: self.provider})["bindings"])
        self.assertFalse(self.model(registry={**REGISTRY, "providerMappings": []})["bindings"])
        with self.assertRaisesRegex(ModelError, "MAPPING_APPROVAL_REQUIRED"):
            self.model(registry={**REGISTRY, "approvals": {}})
        with self.assertRaisesRegex(ModelError, "VERIFICATION_REQUIRED"):
            reconcile(REGISTRY, self.both)
        with self.assertRaisesRegex(RegistryError, "VERIFICATION_MISMATCH"):
            forged = deepcopy(self.provider)
            forged["conditionalHttpProofs"] = []
            self.model({**self.both, PROVIDER: forged})
        for candidate in ({**DECLARATION, "method": "GET"}, {**DECLARATION, "version": "v1"},
                          {**DECLARATION, "path": "/different/{id:.*}/details"},
                          {**DECLARATION, "path": "/items/{id:[0-9]+}/details"}):
            with self.subTest(candidate=candidate):
                provider = self.sealed(self.scope_b, [candidate], "concepts", "APIOperation", 0)
                self.assertFalse(self.model({**self.both, PROVIDER: provider})["bindings"])
        for competitor in ("/items/one/details", "/items/{name:[0-9]+}/details", "/items/{name}/details"):
            with self.subTest(competitor=competitor):
                provider = self.sealed(self.scope_b, [DECLARATION, {**DECLARATION, "path": competitor}],
                                       "concepts", "APIOperation", 0)
                self.assertFalse(self.model({**self.both, PROVIDER: provider})["bindings"])
        separate = self.sealed(self.scope_b, [DECLARATION, {**DECLARATION, "path": "/unrelated/{id:.*}/details"}],
                               "concepts", "APIOperation", 0)
        self.assertEqual(len(self.model({**self.both, PROVIDER: separate})["bindings"]), 1)

    def test_guarded_publication_replacement_and_historical_rollback(self):
        model = self.model()
        with self.assertRaisesRegex(RegistryError, "VERIFICATION_REQUIRED"):
            self.store.propose(model, self.scope_a, base_revision=None, actor="operator", policy=policy)
        staged = self.store.propose(model, self.scope_a, additional_scopes=(self.scope_b,), base_revision=None,
                                    contributions=self.both, registry=REGISTRY, actor="operator", policy=policy)
        with self.assertRaisesRegex(RegistryError, "APPROVAL_REQUIRED"):
            self.store.publish(staged["id"], actor="publisher", policy=policy)
        self.publish(staged)
        first = self.store.published(actor="reader", policy=policy)
        replacement = SourceScope(ENTERPRISE, REVISION, PROVIDER, "c" * 40, "reviewer")
        next_provider = self.sealed(replacement, [{**DECLARATION, "path": "/different/{id:.*}/details"}],
                                    "concepts", "APIOperation", 0)
        updated = {**self.both, PROVIDER: next_provider}
        staged = self.store.propose(self.model(updated), replacement, base_revision=first["revision"],
                                    contributions=updated, registry=REGISTRY, actor="operator", policy=policy)
        self.publish(staged)
        self.assertFalse(self.store.published(actor="reader", policy=policy)["bindings"])
        restored = self.store.propose_rollback(first["revision"], actor="operator", policy=policy)
        self.publish(restored)
        self.assertEqual(self.store.published(actor="reader", policy=policy), first)

    def publish(self, proposal):
        self.store.approve(proposal["id"], proposal["digest"], actor="reviewer", policy=policy)
        self.store.publish(proposal["id"], actor="publisher", policy=policy)
