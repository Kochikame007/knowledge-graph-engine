"""Pinned synthetic declarations establish independently expected semantic facts."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from kge_v5.graph.compiler import compile_graph
from kge_v5.graph.context import ContextRequest, HarnessContext
from kge_v5.sources.evidence import SnapshotReader
from kge_v5.acquisition.extraction import extract_snapshot
from kge_v5.acquisition.mechanism_catalog import MECHANISMS
from kge_v5.acquisition.mechanisms import Adapter, MechanismRegistry
from kge_v5.graph.ontology import ModelError, build_model
from kge_v5.graph.publication import RevisionStore
from kge_v5.graph.query import GraphQuery
from kge_v5.graph.reconcile import prepare_contribution, reconcile, stage_contribution
from kge_v5.sources.registry import RegistryError, _digest, _load, approve_registry, setup
from kge_v5.semantic import SemanticVerifier, review_semantics
from kge_v5.sources.source import LocalBinding, approve_source_scope, propose_source_scope
from test_end_to_end import _fixture_git
from test_source import git


ENTERPRISE = "enterprise:semantic-fixture"
PROVIDER = "repo:catalog"
CLIENT = "repo:client"
OTHER = "repo:other"


def named(name, namespace="mesh.alpha", **extra):
    return {"namespace": namespace, "name": name, "version": "v1", **extra}


RPC = named("Catalog", protocol="rpc", serviceKey="catalog", operation="lookup")
ALPHA = named("updates", protocol="message", serviceKey="events")
BETA = named("updates", "mesh.beta", protocol="message", serviceKey="events")
CATALOG = (
    ("interface", named("Catalog")),
    ("schema", named("Lookup")),
    ("schema", named("Result")),
    ("operation", named("Catalog", operation="lookup", request={"name": "Lookup", "version": "v1"},
                        response={"name": "Result", "version": "v1"})),
    ("implementation", named("Catalog", operation="lookup", symbol="LocalPrimary")),
    ("implementation", named("Catalog", operation="lookup", symbol="LocalSecondary")),
    ("channel", named("updates")),
    ("channel", named("updates", "mesh.beta")),
)
CONSUMER = (
    ("reference", RPC), ("invoke", {**RPC, "symbol": "requestLookup"}),
    ("reference", {**RPC, "serviceKey": "ambiguous"}),
    ("reference", {**RPC, "serviceKey": "unregistered"}),
    ("reference", ALPHA), ("publish", {**ALPHA, "symbol": "announce"}),
    ("reference", BETA), ("subscribe", {**BETA, "symbol": "listen"}),
)


def witness(documents):
    """Decode the fixture grammar independently of the producer and candidate set."""
    findings = []
    for entry in documents:
        label, text = entry["text"].strip().split(" ", 1)
        citations = [entry["evidenceId"]]
        findings.append({"kind": label, "attributes": json.loads(text), "evidenceIds": citations,
                         "anchorEvidenceId": citations[0], "occurrence": 0})
    return findings


class SemanticFoundationTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.store = RevisionStore(self.root / "state", ENTERPRISE)
        self.ledger = self.store.verification_ledger
        self.paths = {repo: self.root / repo.split(":")[1] for repo in (PROVIDER, CLIENT, OTHER)}
        proposal = setup(self.workspace, {
            "enterpriseId": ENTERPRISE,
            "discoveries": [{"id": "discovery:fixture", "name": "Semantic fixture"}],
            "repositories": [{"id": repo, "name": "Shared name", "ownershipMode": "repository"}
                             for repo in self.paths],
            "providerMappings": [{
                "serviceKey": key, "protocol": protocol, "namespace": namespace, "repositoryId": repo,
            } for key, protocol, namespace, repo in (
                ("catalog", "rpc", "mesh.alpha", PROVIDER),
                ("ambiguous", "rpc", "mesh.alpha", PROVIDER),
                ("ambiguous", "rpc", "mesh.alpha", OTHER),
                ("events", "message", "mesh.alpha", PROVIDER),
                ("events", "message", "mesh.beta", PROVIDER),
            )]}, actor="operator", policy=self.policy)
        approve_registry(self.workspace, proposal, proposal["digest"], actor="reviewer", policy=self.policy)
        self.registry = _load(self.workspace, ENTERPRISE)
        self.scopes = {}
        for repo, path in self.paths.items():
            _fixture_git(path, "provider")
            if repo != PROVIDER:
                git(path, "rm", "-r", "src")
            self.commit(repo, CATALOG if repo != CLIENT else CONSUMER)

    @staticmethod
    def policy(actor, operation, _):
        if operation in {"approve_registry", "approve_source_scope", "approve_change"}:
            return actor == "reviewer"
        if operation in {"publish_change", "publish_source_revision", "publish_rollback"}:
            return actor == "publisher"
        if operation == "read_revision":
            return actor == "service"
        return actor == "operator"

    def commit(self, repo, records):
        path = self.paths[repo]
        fixture = path / "declarations.semantic-fixture"
        fixture.write_text("".join(f"{kind} {json.dumps(attributes)}\n" for kind, attributes in records),
                           encoding="utf-8", newline="\n")
        git(path, "add", fixture.name)
        git(path, "commit", "--quiet", "-m", "Update independent semantic declarations")
        pin = git(path, "rev-parse", "HEAD")
        request = propose_source_scope(self.workspace, ENTERPRISE, repo, pin, actor="operator", policy=self.policy)
        self.scopes[repo] = approve_source_scope(self.workspace, request, request["digest"],
                                                 actor="reviewer", policy=self.policy)

    def reader(self, repo):
        return SnapshotReader(self.workspace, self.scopes[repo], LocalBinding(repo, self.paths[repo]),
                              actor="operator", policy=self.policy)

    def capture(self, reader, strategy="DETERMINISTIC"):
        def observe(_, text):
            return [{"kind": "source.fragment", "subject": f"fixture-line:{index}", "attributes": {},
                     "sourceSpans": [[index, index]]} for index, line in enumerate(text.splitlines(), 1) if line]

        adapter = Adapter("observe-" + strategy.lower().replace("_", "-"), "1",
                          lambda path: path.suffix == ".semantic-fixture", observe, strategy=strategy)
        registration = MechanismRegistry((*MECHANISMS.declarations, adapter), MECHANISMS.correlators)
        return extract_snapshot(reader, mechanisms=registration, ledger=self.ledger)

    def review(self, reader, extraction, spec, *, verifier=None, policy=None):
        captured = extraction["acquisitionObservations"]
        ids = {captured["evidence"][row["anchorEvidenceId"]]["startLine"]: key
               for key, row in captured["records"].items() if row["kind"] == "source.fragment"}
        drafts = [{"kind": kind, "attributes": attrs, "observationIds": [ids[index]]}
                  for index, (kind, attrs) in enumerate(spec, 1)]
        return review_semantics(reader, extraction, drafts, producer="fixture-interpretation",
                                verifier=verifier or SemanticVerifier("independent-decoder", "1", witness),
                                ledger=self.ledger, actor="operator", policy=policy or self.policy)

    def contribution(self, repo, spec, strategy="DETERMINISTIC"):
        reader = self.reader(repo)
        extraction = self.capture(reader, strategy)
        reviewed = self.review(reader, extraction, spec)
        self.assertTrue(all(row["outcome"] == "supported" for row in reviewed["candidates"]))
        return prepare_contribution(repo, None, extraction, semantic_review=reviewed, ledger=self.ledger,
                                    repository_scope=True)

    def publish(self, model, contributions, repo, base=None):
        record = self.store.propose(model, self.scopes[repo], base_revision=base, actor="operator",
                                    policy=self.policy, registry=self.registry, contributions=contributions)
        with self.assertRaisesRegex(RegistryError, "APPROVAL_REQUIRED"):
            self.store.publish(record["id"], actor="publisher", policy=self.policy)
        self.store.approve(record["id"], record["digest"], actor="reviewer", policy=self.policy)
        result = self.store.publish(record["id"], actor="publisher", policy=self.policy)
        return self.store._graph(result["revision"])

    def test_real_publication_preserves_http_and_resolves_only_supported_named_dependencies(self):
        baseline = extract_snapshot(self.reader(PROVIDER), ledger=self.ledger)
        legacy = prepare_contribution(PROVIDER, None, baseline, ledger=self.ledger, repository_scope=True)
        initial = {PROVIDER: legacy}
        old = self.publish(reconcile(self.registry, initial, ledger=self.ledger), initial, PROVIDER)
        http = "api:" + _digest((PROVIDER, "POST", "/eligibility", ""))
        self.assertEqual(old["ontologyVersion"], "1.0")
        self.assertEqual(old["concepts"][http]["properties"]["method"], "POST")
        consumer = self.contribution(CLIENT, CONSUMER)
        pending = {**initial, CLIENT: consumer}
        unresolved = self.publish(reconcile(self.registry, pending, ledger=self.ledger), pending, CLIENT, old["revision"])
        self.assertEqual(len(unresolved["unresolvedReferences"]), 5)
        self.assertEqual(unresolved["bindings"], {})
        provider = self.contribution(PROVIDER, CATALOG)
        contributions = {PROVIDER: provider, CLIENT: consumer}
        staged = reconcile(self.registry, contributions, ledger=self.ledger)
        graph = self.publish(staged, contributions, PROVIDER, unresolved["revision"])
        self.assertEqual(graph["ontologyVersion"], "1.1")
        self.assertEqual(graph["concepts"][http], old["concepts"][http])
        self.assertEqual(self.store._graph(old["revision"]), old)
        self.assertEqual(compile_graph(old), old)
        operation = "semantic-operation:" + _digest((PROVIDER, "mesh.alpha", "Catalog", "v1", "lookup"))
        self.assertEqual(graph["concepts"][operation]["properties"], named("Catalog", operation="lookup"))
        edges = list(graph["assertions"].values())
        self.assertEqual({graph["concepts"][e["from"]]["name"] for e in edges
                          if e["type"] == "IMPLEMENTS_OPERATION" and e["to"] == operation},
                         {"LocalPrimary", "LocalSecondary"})
        self.assertEqual({e["type"]: graph["concepts"][e["to"]]["name"] for e in edges
                          if e["from"] == operation and e["type"].endswith("_SCHEMA")},
                         {"REQUEST_SCHEMA": "Lookup", "RESPONSE_SCHEMA": "Result"})
        self.assertEqual({graph["concepts"][e["referenceId"]]["properties"]["serviceKey"]: e["state"]
                          for e in graph["unresolvedReferences"]}, {"ambiguous": "ambiguous", "unregistered": "unresolved"})
        bindings = {graph["concepts"][item["referenceId"]]["properties"]["namespace"] + ":" +
                    graph["concepts"][item["referenceId"]]["properties"]["protocol"]: item
                    for item in graph["bindings"].values()}
        self.assertEqual(len(bindings), 3)
        self.assertEqual(bindings["mesh.alpha:rpc"]["targetId"], operation)
        for namespace in ("mesh.alpha", "mesh.beta"):
            channel = "semantic-channel:" + _digest((PROVIDER, namespace, "updates", "v1"))
            self.assertEqual(bindings[namespace + ":message"]["targetId"], channel)
        message = next(edge for edge in edges if edge["type"] == "PUBLISHES_TO")
        false_sync = {**message, "type": "INVOKES", "callSite": "fake"}
        with self.assertRaisesRegex(ModelError, "INVALID_SEMANTIC_RELATIONSHIP"):
            build_model(graph["concepts"].values(), [false_sync], ontology_version="1.1")
        wrong_namespace = {**bindings["mesh.alpha:message"], "targetId": bindings["mesh.beta:message"]["targetId"]}
        with self.assertRaisesRegex(ModelError, "INVALID_BINDING"):
            build_model(graph["concepts"].values(), edges, bindings=[wrong_namespace], ontology_version="1.1")
        sync = next(edge for edge in edges if edge["type"] == "INVOKES")
        query = GraphQuery(graph, allowed=lambda *_: True)
        self.assertEqual(query.connections(sync["from"], direction="outgoing")["items"][0]["neighborId"], operation)
        for relation, namespace in (("PUBLISHES_TO", "mesh.alpha"), ("SUBSCRIBES_TO", "mesh.beta")):
            interaction = next(edge for edge in edges if edge["type"] == relation)
            actual = query.connections(interaction["from"], direction="outgoing")["items"][0]
            self.assertEqual(actual["assertion"]["type"], relation)
            self.assertEqual(actual["neighborId"], bindings[namespace + ":message"]["targetId"])
        provider_proof = graph["concepts"][operation]["evidenceIds"][0]
        restricted = GraphQuery(graph, allowed=lambda kind, key: kind != "evidence" or key != provider_proof)
        self.assertEqual(restricted.connections(sync["from"], direction="outgoing")["items"][0]["neighborId"], sync["to"])
        subscribe = next(edge for edge in edges if edge["type"] == "SUBSCRIBES_TO")
        channel_id = bindings["mesh.beta:message"]["targetId"]
        context = HarnessContext(self.store, self.root / "intake", service_actor="service", service_policy=self.policy)
        request = ContextRequest("discovery:fixture", (subscribe["from"],), target=channel_id,
                                 required_types=("SUBSCRIBES_TO",))
        response = context.resolve(request, actor="operator", policy=self.policy)
        self.assertEqual(response["outcome"], "proceed")
        self.assertIn("SUBSCRIBES_TO", {edge["type"] for edge in response["assertions"]})
        channel_view = next(node for node in response["concepts"] if node["id"] == channel_id)
        self.assertEqual(channel_view["properties"]["namespace"], "mesh.beta")

        reordered = {}
        for contribution in (provider, consumer):
            reordered = stage_contribution(self.registry, reordered, contribution,
                                           ledger=self.ledger)["contributions"]
        self.assertEqual(compile_graph(reconcile(self.registry, reordered, ledger=self.ledger)), graph)
        alternative = self.contribution(PROVIDER, CATALOG, "GENERIC_SOURCE")
        alternate_graph = compile_graph(reconcile(self.registry, {CLIENT: consumer, PROVIDER: alternative},
                                                  ledger=self.ledger))
        for field in ("concepts", "assertions", "evidence", "bindings", "unresolvedReferences"):
            self.assertEqual(alternate_graph[field], graph[field])

        revised = tuple(row for row in CATALOG if row[0] not in {"operation", "implementation"})
        self.commit(PROVIDER, revised)
        updated = stage_contribution(self.registry, contributions, self.contribution(PROVIDER, revised), ledger=self.ledger)
        after = self.publish(updated["model"], updated["contributions"], PROVIDER, graph["revision"])
        self.assertEqual(len(after["bindings"]), 2)
        self.assertNotIn(operation, after["concepts"])
        self.assertIn(operation, after["tombstones"])
        self.assertTrue(any(item["referenceId"] == sync["to"] and item["state"] == "unresolved"
                            for item in after["unresolvedReferences"]))
        self.assertEqual(self.store._graph(graph["revision"]), graph)

    def test_unsupported_unwitnessed_and_unauthorized_drafts_cannot_publish(self):
        reader = self.reader(PROVIDER)
        extraction = self.capture(reader)
        different = (("interface", named("Invented")),)
        reviewed = self.review(reader, extraction, different)
        self.assertEqual(reviewed["candidates"][0]["outcome"], "insufficient")
        normal = prepare_contribution(PROVIDER, None, extraction, semantic_review=reviewed, ledger=self.ledger,
                                      repository_scope=True)
        self.assertFalse(any(row.get("semanticSchema") for row in normal["concepts"]))
        altered = deepcopy(reviewed)
        altered["candidates"][0]["outcome"] = "supported"
        with self.assertRaisesRegex(RegistryError, "VERIFICATION_MISMATCH"):
            prepare_contribution(PROVIDER, None, extraction, semantic_review=altered, ledger=self.ledger)
        with self.assertRaisesRegex(RegistryError, "UNSUPPORTED_SEMANTIC_CANDIDATE"):
            self.review(reader, extraction, (("runtime", named("Unknown")),))
        with self.assertRaisesRegex(RegistryError, "INDEPENDENT_VERIFICATION_REQUIRED"):
            self.review(reader, extraction, CATALOG, verifier=SemanticVerifier("observe-deterministic", "1", witness))
        with self.assertRaisesRegex(RegistryError, "ACCESS_DENIED"):
            self.review(reader, extraction, CATALOG, policy=lambda actor, operation, scope:
                        operation != "verify_candidates" and self.policy(actor, operation, scope))
        valid = self.contribution(PROVIDER, CATALOG)
        model = reconcile(self.registry, {PROVIDER: valid}, ledger=self.ledger)
        with self.assertRaisesRegex(RegistryError, "VERIFICATION_REQUIRED"):
            self.store.propose(model, self.scopes[PROVIDER], base_revision=None, actor="operator", policy=self.policy)
        with self.assertRaisesRegex(ModelError, "INVALID_CONCEPT"):
            build_model(model["concepts"].values(), model["assertions"].values())
