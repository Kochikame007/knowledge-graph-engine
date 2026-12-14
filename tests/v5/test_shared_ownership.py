"""Verified shared ownership across independently pinned repository contributions."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from kge_v5.sources import structure
from kge_v5.graph.compiler import compile_graph
from kge_v5.graph.context import ContextRequest, HarnessContext
from kge_v5.sources.evidence import SnapshotReader
from kge_v5.acquisition.extraction import extract_snapshot
from kge_v5.orchestration.lifecycle import GuidedSessions, preflight
from kge_v5.acquisition.mechanism_catalog import MECHANISMS
from kge_v5.acquisition.mechanisms import Adapter, MechanismRegistry
from kge_v5.sources.onboarding import SourceOnboarding
from kge_v5.graph.publication import RevisionStore
from kge_v5.graph.query import GraphQuery
from kge_v5.orchestration.queue import IngestionQueue
from kge_v5.graph.reconcile import prepare_contribution, reconcile, stage_contribution
from kge_v5.sources.registry import RegistryError, _digest, _load, approve_registry, setup
from kge_v5.orchestration.runtime import IngestionRuntime
from kge_v5.semantic import SemanticVerifier, review_semantics
from kge_v5.sources.source import LocalBinding, propose_source_scope
from test_end_to_end import _fixture_git
from test_source import git


ENTERPRISE = "enterprise:shared-fixture"
CONTRACT, SCHEMAS, FIRST, SECOND, CLIENT, LIBRARY = (
    "repo:contracts", "repo:schemas", "repo:first", "repo:second", "repo:client", "repo:library")
CONTRACT_MODULE, SCHEMA_MODULE = "module:contracts", "module:schemas"
JAVA = "src/main/java/demo/EligibilityController.java"
DECLARATIONS = "declarations.semantic-fixture"
ANNOTATION = "// shared-fixture "


def named(name, namespace="mesh.alpha", **extra):
    return {"namespace": namespace, "name": name, "version": "v1", **extra}


PRIMARY_REFERENCE = named("Catalog", protocol="rpc", serviceKey="catalog", operation="lookup")
CHANNEL_REFERENCE = named("updates", protocol="message", serviceKey="events")
SCHEMA_REFERENCE = named("Lookup", "mesh.data", protocol="schema", serviceKey="shared-data")
AMBIGUOUS = {**PRIMARY_REFERENCE, "serviceKey": "ambiguous"}
EXPECTED_LEGACY_SYMBOL = "symbol:" + _digest((FIRST, [JAVA], "eligible"))


def contract_records():
    request = {key: value for key, value in SCHEMA_REFERENCE.items() if key != "protocol"}
    return [
        ("interface", named("Catalog")),
        ("interface", named("Catalog", "mesh.beta")),
        ("reference", SCHEMA_REFERENCE),
        ("operation", named("Catalog", operation="lookup", request=request, response=request)),
        ("operation", named("Catalog", "mesh.beta", operation="lookup", request=request)),
        ("representation", {**SCHEMA_REFERENCE, "symbol": "ImportedLookup", "form": "imported"}),
        ("channel", named("updates")),
        ("channel", named("updates", "mesh.beta")),
    ]


class SharedOwnershipTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.store = RevisionStore(self.root / "publication", ENTERPRISE)
        self.ledger = self.store.verification_ledger
        self.queue = IngestionQueue(self.root / "queue", self.workspace, ENTERPRISE, self.store)
        self.onboarding = SourceOnboarding(self.workspace, self.root / "source", ENTERPRISE)
        self.paths = {repo: self.root / repo.split(":")[1]
                      for repo in (CONTRACT, SCHEMAS, FIRST, SECOND, CLIENT, LIBRARY)}
        initial = {
            "enterpriseId": ENTERPRISE,
            "repositories": [{"id": repo, "name": repo[5:],
                              **({"moduleDiscovery": "independent"} if repo == LIBRARY else {})} for repo in self.paths],
            "discoveries": [{"id": "discovery:shared", "name": "Shared contracts"}],
            "modules": [{"id": module, "name": repo[5:], "repositoryId": repo, "sourcePath": ".",
                         "ownershipMode": "independent"} for module, repo in
                        ((CONTRACT_MODULE, CONTRACT), (SCHEMA_MODULE, SCHEMAS))],
            "providerMappings": [
                {"serviceKey": "catalog", "protocol": "rpc", "namespace": "mesh.alpha", "moduleId": CONTRACT_MODULE},
                {"serviceKey": "events", "protocol": "message", "namespace": "mesh.alpha", "moduleId": CONTRACT_MODULE},
                {"serviceKey": "shared-data", "protocol": "schema", "namespace": "mesh.data", "moduleId": SCHEMA_MODULE},
                {"serviceKey": "ambiguous", "protocol": "rpc", "namespace": "mesh.alpha", "moduleId": CONTRACT_MODULE},
                {"serviceKey": "ambiguous", "protocol": "rpc", "namespace": "mesh.alpha", "repositoryId": SCHEMAS},
            ],
        }
        self.approve_registry(initial)
        self.records = {
            CONTRACT: contract_records(), SCHEMAS: [("schema", named("Lookup", "mesh.data"))],
            FIRST: [("reference", PRIMARY_REFERENCE)],
            SECOND: [("reference", PRIMARY_REFERENCE),
                     ("implementation", named("Catalog", serviceKey="catalog", operation="lookup", symbol="Second")),
                     ("reference", CHANNEL_REFERENCE), ("subscribe", {**CHANNEL_REFERENCE, "symbol": "Listen"})],
            CLIENT: [("reference", PRIMARY_REFERENCE), ("invoke", {**PRIMARY_REFERENCE, "symbol": "Call"}),
                     ("reference", AMBIGUOUS), ("reference", CHANNEL_REFERENCE),
                     ("publish", {**CHANNEL_REFERENCE, "symbol": "Publish"}), ("reference", SCHEMA_REFERENCE),
                     ("representation", {**SCHEMA_REFERENCE, "symbol": "LookupGenerated", "form": "generated"})],
            LIBRARY: [],
        }
        self.fixtures, self.approvals, self.scopes = {}, {}, {}
        for repo, path in self.paths.items():
            _fixture_git(path, "provider")
            if repo != FIRST:
                git(path, "rm", "-r", "src")
            if repo == LIBRARY:
                (path / "tools").mkdir()
                (path / "tools" / "pyproject.toml").write_text('[project]\nname = "shared-utils"\n', encoding="utf-8")
                git(path, "add", "tools")
            self.revise(repo, self.records[repo])
        self.approve_library()

    @staticmethod
    def policy(actor, operation, _):
        if operation in {"approve_registry", "approve_source_scope", "approve_change"}:
            return actor == "reviewer"
        if operation in {"publish_change", "publish_source_revision"}:
            return actor == "publisher"
        if operation == "read_revision":
            return actor == "service"
        return actor == "operator"

    def approve_registry(self, changes):
        request = setup(self.workspace, changes, actor="operator", policy=self.policy)
        approve_registry(self.workspace, request, request["digest"], actor="reviewer", policy=self.policy)
        self.registry = _load(self.workspace, ENTERPRISE)

    def approve_pin(self, repo):
        path = self.paths[repo]
        self.onboarding.bind(LocalBinding(repo, path), actor="operator", policy=self.policy)
        request = propose_source_scope(self.workspace, ENTERPRISE, repo, git(path, "rev-parse", "HEAD"),
                                       actor="operator", policy=self.policy)
        key = self.onboarding.approve(request, request["digest"], actor="reviewer", policy=self.policy)
        self.approvals[repo] = key
        self.scopes[repo], _ = self.onboarding.resume(key, actor="operator", policy=self.policy)

    def revise(self, repo, records, *, conflict=False, blank=False):
        path = self.paths[repo]
        (path / DECLARATIONS).write_text(("\n" if blank else "") + "".join(
            f"{kind} {json.dumps(attrs)}\n" for kind, attrs in records), encoding="utf-8", newline="\n")
        fixture = {(DECLARATIONS, number): [row] for number, row in enumerate(records, 2 if blank else 1)}
        if repo == FIRST:
            claims = [
                ("implementation", named("Catalog", serviceKey="catalog", operation="lookup", symbol="eligible")),
                ("symbol-equivalence", {"symbol": "eligible", "legacySymbolId": EXPECTED_LEGACY_SYMBOL}),
            ]
            if conflict:
                claims.append(("symbol-equivalence", {"symbol": "eligible", "legacySymbolId": "symbol:different"}))
            file = path / JAVA
            lines = file.read_text(encoding="utf-8").splitlines()
            index = next(i for i, line in enumerate(lines) if 'boolean eligible()' in line)
            lines[index] = lines[index].split(ANNOTATION)[0].rstrip() + " " + ANNOTATION + json.dumps(claims)
            file.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
            fixture[(JAVA, index + 1)] = claims
            git(path, "add", JAVA)
        self.fixtures[repo] = fixture
        git(path, "add", DECLARATIONS)
        git(path, "commit", "--allow-empty", "-m", "Set shared contract fixture")
        self.approve_pin(repo)

    def reader(self, repo):
        return SnapshotReader(self.workspace, self.scopes[repo], LocalBinding(repo, self.paths[repo]),
                              actor="operator", policy=self.policy)

    def approve_library(self):
        reader = self.reader(LIBRARY)
        report = structure.discover(reader, self.registry)
        candidate, = report["candidates"]
        self.assertEqual(candidate["classification"], "POTENTIAL_INDEPENDENT_MODULE")
        self.assertFalse(candidate["deployableDeclaration"])
        decision = {candidate["id"]: "ACCEPT"}
        changes, _ = structure.selection(report, decision)
        self.assertEqual(changes["applications"], [])
        review = {"snapshotId": reader.snapshot_id, "reportDigest": _digest(report), "decisions": decision}
        proposal = setup(self.workspace, {"enterpriseId": ENTERPRISE, **changes}, actor="operator",
                         policy=self.policy, structural_review=review)

        def confirm(reviewed):
            independently_read = structure.discover(self.reader(LIBRARY), self.registry)
            self.assertEqual(_digest(independently_read), reviewed["structuralReview"]["reportDigest"])
            return structure.selection(independently_read, decision)[1]

        approve_registry(self.workspace, proposal, proposal["digest"], actor="reviewer",
                         policy=self.policy, verify_structure=confirm)
        self.registry = _load(self.workspace, ENTERPRISE)
        self.library_module = candidate["ownership"]["moduleId"]
        for repo in self.paths:
            self.approve_pin(repo)

    def contribution(self, repo, strategy="DETERMINISTIC"):
        reader = self.reader(repo)

        def capture(path, text):
            return [{"kind": "source.fragment", "subject": f"declaration:{number}", "attributes": {},
                     "sourceSpans": [[number, number]]}
                    for number, line in enumerate(text.splitlines(), 1)
                    if line.strip() and (path.name == DECLARATIONS or ANNOTATION in line)]

        source = Adapter("shared-declarations", "1", lambda path: path.name in
                         {DECLARATIONS, "EligibilityController.java"}, capture, strategy=strategy)
        registry = MechanismRegistry((*MECHANISMS.declarations, source), MECHANISMS.correlators)
        extraction = extract_snapshot(reader, mechanisms=registry, ledger=self.ledger,
                                      module_paths=[item["sourcePath"] for item in self.registry["modules"]
                                                    if item["repositoryId"] == repo])
        report = extraction["acquisitionObservations"]
        observations = {}
        for key, item in report["records"].items():
            if item["kind"] == "source.fragment":
                position = report["evidence"][item["anchorEvidenceId"]]
                observations[(position["path"], position["startLine"])] = key
        drafts = [{"kind": kind, "attributes": attrs, "observationIds": [observations[position]]}
                  for position, rows in self.fixtures[repo].items() for kind, attrs in rows]

        def verify(documents):
            results = []
            for doc in documents:
                text = doc["text"].strip()
                if ANNOTATION in text:
                    self.assertIn('boolean eligible()', text)
                    claims = json.loads(text.split(ANNOTATION, 1)[1])
                else:
                    kind, literal = text.split(" ", 1)
                    claims = [(kind, json.loads(literal))]
                key = doc["evidenceId"]
                results.extend({"kind": kind, "attributes": attrs, "evidenceIds": [key],
                                "anchorEvidenceId": key, "occurrence": 0} for kind, attrs in claims)
            return results

        review = review_semantics(reader, extraction, drafts, ledger=self.ledger, actor="operator",
                                  policy=self.policy, producer="fixture-interpreter",
                                  verifier=SemanticVerifier("independent-shared-decoder", "1", verify))
        self.assertEqual({row["outcome"] for row in review["candidates"]}, {"supported"} if drafts else set())
        contribution = prepare_contribution(repo, None, extraction, ledger=self.ledger, semantic_review=review,
                                            repository_scope=True, registry=self.registry)
        structural, evidence, _ = structure.contribution_evidence(reader, self.registry)
        return (self.ledger._seal_contribution({**contribution, "structuralEvidence": structural,
                                                "evidence": {**contribution["evidence"], **evidence}})
                if structural else contribution)

    def staged_in_batches(self, contributions, size, reverse=False):
        runtime = IngestionRuntime(self.onboarding, self.queue, self.store, assessment_batch_size=size)
        sessions = GuidedSessions(self.root / "sessions", self.workspace, ENTERPRISE, self.queue)
        ids = sorted(contributions)
        policy = {"actor": "operator", "policy": self.policy}
        session = sessions.save({"mode": "deterministic", "sources": [
            {"repositoryId": repo, "location": str(self.paths[repo])} for repo in ids]}, **policy)
        collected = 0
        for _ in range(0, len(ids), size):
            checked = preflight(session, list(self.approvals.values()), runtime, policy_version="1", **policy)
            collected = min(len(ids), collected + size)
            self.assertEqual(checked["assessment"]["assessed"], collected)
            session = sessions.save_readiness(session, checked, **policy)
        self.assertTrue(checked["readyForGeneration"])
        planned = [job["repositoryId"] for job in checked["jobs"]]
        self.assertEqual(planned, ids)
        if reverse:
            planned.reverse()
        staged = {}
        for repo in planned:
            staged = stage_contribution(self.registry, staged, contributions[repo], ledger=self.ledger)["contributions"]
        return staged

    def publish(self, model, contributions, primary, base=None, additional=()):
        proposal = self.store.propose(model, self.scopes[primary], base_revision=base, registry=self.registry,
                                      contributions=contributions, additional_scopes=[self.scopes[repo] for repo in additional],
                                      actor="operator", policy=self.policy)
        with self.assertRaisesRegex(RegistryError, "APPROVAL_REQUIRED"):
            self.store.publish(proposal["id"], actor="publisher", policy=self.policy)
        self.store.approve(proposal["id"], proposal["digest"], actor="reviewer", policy=self.policy)
        result = self.store.publish(proposal["id"], actor="publisher", policy=self.policy)
        return self.store._graph(result["revision"])

    def test_shared_contract_ownership_and_same_symbol_survive_batch_and_source_changes(self):
        self.assertEqual(self.registry["applications"], [])
        contributions = {repo: self.contribution(repo) for repo in self.paths}
        forward = self.staged_in_batches(contributions, 2)
        reverse = self.staged_in_batches(contributions, 4, reverse=True)
        model = reconcile(self.registry, forward, ledger=self.ledger)
        self.assertEqual(compile_graph(model), compile_graph(reconcile(self.registry, reverse, ledger=self.ledger)))
        related = [repo for repo in self.paths if repo != CONTRACT]
        graph = self.publish(model, forward, CONTRACT, additional=related)
        self.assertEqual(graph["ontologyVersion"], "1.2")
        alternative = self.contribution(FIRST, "GENERIC_SOURCE")
        self.assertEqual(compile_graph(reconcile(self.registry, {**forward, FIRST: alternative},
                                                ledger=self.ledger)), graph)
        self.assertEqual(graph["concepts"][self.library_module]["ownerId"], LIBRARY)
        self.assertTrue(graph["concepts"][self.library_module]["evidenceIds"])
        self.assertFalse(any(item["kind"] == "Application" for item in graph["concepts"].values()))
        query = GraphQuery(graph, allowed=lambda *_: True)
        operation = "semantic-operation:" + _digest((CONTRACT_MODULE, "mesh.alpha", "Catalog", "v1", "lookup"))
        other_operation = "semantic-operation:" + _digest((CONTRACT_MODULE, "mesh.beta", "Catalog", "v1", "lookup"))
        schema = "semantic-schema:" + _digest((SCHEMA_MODULE, "mesh.data", "Lookup", "v1"))
        channel = "semantic-channel:" + _digest((CONTRACT_MODULE, "mesh.alpha", "updates", "v1"))
        self.assertEqual({item["id"] for item in graph["concepts"].values() if item["kind"] == "InterfaceOperation"},
                         {operation, other_operation})
        self.assertEqual({item["id"] for item in graph["concepts"].values() if item["kind"] == "DataContract"}, {schema})
        eligible = [item for item in graph["concepts"].values() if item["kind"] == "CodeSymbol"
                    and item["properties"]["symbol"] == "eligible"]
        self.assertEqual([item["id"] for item in eligible], [EXPECTED_LEGACY_SYMBOL])

        def neighbors(query, root, relation, direction):
            return {row["neighborId"]: row["assertion"] for row in query.connections(root, direction=direction)["items"]
                    if row["assertion"]["type"] == relation}

        implementers = neighbors(query, operation, "IMPLEMENTS_OPERATION", "incoming")
        self.assertIn(EXPECTED_LEGACY_SYMBOL, implementers)
        self.assertEqual({graph["concepts"][key]["contributionId"] for key in implementers}, {FIRST, SECOND})
        self.assertEqual(set(neighbors(query, EXPECTED_LEGACY_SYMBOL, "IMPLEMENTS_OPERATION", "outgoing")), {operation})
        proof = implementers[EXPECTED_LEGACY_SYMBOL]["evidenceIds"]
        self.assertEqual({graph["evidence"][key]["repositoryId"] for key in proof}, {FIRST, CONTRACT})
        self.assertEqual(set(neighbors(query, schema, "REQUEST_SCHEMA", "incoming")), {operation, other_operation})
        self.assertEqual(set(neighbors(query, schema, "RESPONSE_SCHEMA", "incoming")), {operation})
        self.assertEqual(len(neighbors(query, schema, "IMPORTS_CONTRACT", "incoming")), 1)
        self.assertEqual(len(neighbors(query, schema, "GENERATED_FROM_CONTRACT", "incoming")), 1)
        self.assertEqual(len(neighbors(query, operation, "INVOKES", "incoming")), 1)
        self.assertEqual(len(neighbors(query, channel, "PUBLISHES_TO", "incoming")), 1)
        self.assertEqual(len(neighbors(query, channel, "SUBSCRIBES_TO", "incoming")), 1)
        self.assertEqual({item["state"] for item in graph["unresolvedReferences"]}, {"ambiguous"})
        self.assertTrue(any(item["id"] == EXPECTED_LEGACY_SYMBOL for item in query.impact(operation)["concepts"]))

        def allowed(kind, key):
            return kind != "evidence" or graph["evidence"][key]["repositoryId"] != CONTRACT
        denied = GraphQuery(graph, allowed=allowed)
        self.assertEqual(neighbors(denied, operation, "IMPLEMENTS_OPERATION", "incoming"), {})
        implementation_proof = next(key for key in proof if graph["evidence"][key]["path"] == JAVA
                                    and graph["evidence"][key]["startLine"] is not None)
        local_denied = GraphQuery(graph, allowed=lambda kind, key: kind != "evidence" or key != implementation_proof)
        self.assertNotIn(EXPECTED_LEGACY_SYMBOL, neighbors(local_denied, operation, "IMPLEMENTS_OPERATION", "incoming"))
        context = HarnessContext(self.store, self.root / "intake", service_actor="service", service_policy=self.policy)
        request = ContextRequest("discovery:shared", (EXPECTED_LEGACY_SYMBOL,), target=operation,
                                 required_types=("IMPLEMENTS_OPERATION",))
        result = context.resolve(request, actor="operator", policy=self.policy)
        self.assertEqual(result["outcome"], "proceed")
        self.assertEqual({item["path"] for item in result["evidence"]}, {JAVA, DECLARATIONS})
        with self.assertRaisesRegex(RegistryError, "ACCESS_DENIED"):
            SnapshotReader(self.workspace, self.scopes[CONTRACT], LocalBinding(CONTRACT, self.paths[CONTRACT]),
                           actor="operator", policy=lambda *_: False)
        with self.assertRaisesRegex(RegistryError, "OWNERSHIP_CONFLICT"):
            setup(self.workspace, {"enterpriseId": ENTERPRISE,
                                   "modules": [{"id": self.library_module, "sourcePath": "another"}]},
                  actor="operator", policy=self.policy)

        orphaned = compile_graph(reconcile(self.registry, {repo: item for repo, item in forward.items() if repo != CONTRACT},
                                           ledger=self.ledger))
        self.assertFalse(any(binding["targetId"] == operation for binding in orphaned["bindings"].values()))
        self.revise(CONTRACT, self.records[CONTRACT], blank=True)
        replaced = stage_contribution(self.registry, forward, self.contribution(CONTRACT), ledger=self.ledger)
        new_graph = self.publish(replaced["model"], replaced["contributions"], CONTRACT, base=graph["revision"])
        old_proof = graph["concepts"][operation]["evidenceIds"]
        new_proof = new_graph["concepts"][operation]["evidenceIds"]
        self.assertFalse(set(old_proof) & set(new_proof))
        for item in new_graph["bindings"].values():
            self.assertFalse(set(old_proof) & set(item["evidenceIds"]))
        self.assertEqual(self.store._graph(graph["revision"]), graph)

        self.revise(FIRST, self.records[FIRST], conflict=True)
        conflicted = self.contribution(FIRST, "GENERIC_SOURCE")
        self.assertIn("SYMBOL_EQUIVALENCE_UNRESOLVED", conflicted["diagnostics"])
        self.assertEqual(len([item for item in conflicted["concepts"] if item["kind"] == "CodeSymbol"
                              and item["properties"]["symbol"] == "eligible"]), 2)
