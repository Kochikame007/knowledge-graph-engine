"""Offline governed coverage for a direct Angular GET and its Spring slot."""

from copy import deepcopy
import os
from pathlib import Path, PurePosixPath
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from kge_v5.acquisition.extraction import extract_snapshot
from kge_v5.acquisition.java_spring import _java
from kge_v5.graph.compiler import compile_graph
from kge_v5.graph.conditional_http import literal_service_key
from kge_v5.graph.ontology import ModelError
from kge_v5.graph.publication import RevisionStore
from kge_v5.graph.query import GraphQuery
from kge_v5.graph.reconcile import prepare_contribution, reconcile
from kge_v5.proof.direct_angular_http import prove_direct_get
from kge_v5.proof.direct_http_admission import admit_direct_angular_get, admit_spring_get_slots, spring_get_slot
from kge_v5.sources.evidence import EvidenceRegistry, SnapshotReader
from kge_v5.sources.onboarding import SourceOnboarding
from kge_v5.sources.registry import RegistryError, _load, approve_registry, setup
from kge_v5.sources.source import LocalBinding, propose_source_scope
from test_source import git


CLIENT = """import { HttpClient } from '@angular/common/http';
import { Injectable } from '@angular/core';
import { Observable, throwError } from 'rxjs';
export interface Unit { id: string; }
@Injectable({providedIn: 'root'})
export class UnitService {
  private url = 'http://localhost:8080/units';
  constructor(private http: HttpClient) {}
  list(): Observable<Unit[]> {
    return this.http.get<Unit[]>(this.url);
  }
  fetch(unit: string): Observable<Unit> {
    if (!unit) { return throwError(() => new Error('empty')); }
    return this.http.get<Unit>(`${this.url}/${unit}`);
  }
}
"""
SERVER = """package example;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
@RestController
@RequestMapping("/units")
public class UnitController {
    @GetMapping
    public String list() { return ""; }
    @GetMapping("/{unit-id}")
    public String getUnit(@PathVariable("unit-id") String value) { return value; }
}
"""


def policy(actor, operation, scope):
    if operation in {"approve_registry", "approve_source_scope", "approve_change"}:
        return actor == "reviewer"
    if operation in {"publish_change", "publish_source_revision"}:
        return actor == "publisher"
    if operation == "read_revision":
        return actor == "reader"
    return actor == "operator" and operation != "model_egress"


class DirectGetTests(unittest.TestCase):
    def test_bounded_module_withholds_collection_and_unsupported_callers(self):
        proof = prove_direct_get(CLIENT)
        self.assertEqual((proof.symbol, proof.path, proof.call_line), ("UnitService.fetch", "/units/{unit}", 14))
        variants = (
            CLIENT[:CLIENT.index("  fetch(")] + "}\n",
            CLIENT.replace("HttpClient) {}", "HttpClient) { this.url = other; }"),
            CLIENT.replace("    return this.http.get<Unit>(`", "    const url = other;\n    return this.http.get<Unit>(`"),
            CLIENT.replace("  constructor", "  setUrl() { this['url'] = other; }\n  constructor"),
            CLIENT.replace("export class UnitService", "export interface HttpClient { id: string; }\nexport class UnitService"),
            CLIENT.replace("@angular/common/http", "./untrusted"),
            CLIENT.replace("/${unit}", "/prefix-${unit}"),
            CLIENT.replace("/${unit}", "/${encodeURIComponent(unit)}"),
            CLIENT.replace("/${unit}", "/${unit}/${unit}"),
            CLIENT.replace("/units';", "/units?open=1';"),
            CLIENT.replace("return this.http.get<Unit>", "return\n    this.http.get<Unit>"),
        )
        for source in variants:
            with self.subTest(source=source):
                self.assertIsNone(prove_direct_get(source))

    def test_spring_slot_requires_existing_exact_authoritative_unconstrained_get(self):
        facts = _java(PurePosixPath("UnitController.java"), SERVER)
        detail = next(fact for fact in facts if fact["handler"] == "getUnit")
        self.assertTrue(spring_get_slot(SERVER, detail, [SERVER]))
        for source in (SERVER.replace("unit-id}", "unit-id:[0-9]+}"),
                       SERVER.replace('PathVariable("unit-id")', 'PathVariable("different")'),
                       SERVER.replace("annotation.GetMapping", "custom.GetMapping")):
            self.assertFalse(spring_get_slot(source, detail, [source]))
        self.assertFalse(spring_get_slot(SERVER, detail, [SERVER, "package example; class GetMapping {}"]))

    def test_string_authority_accepts_canonical_scope_and_rejects_unresolved_names(self):
        detail = next(fact for fact in _java(PurePosixPath("UnitController.java"), SERVER)
                      if fact["handler"] == "getUnit")
        canonical = SERVER.replace("package example;", "package example;\nimport java.lang.String;")
        self.assertTrue(spring_get_slot(canonical, detail, [canonical]))
        self.assertTrue(spring_get_slot(SERVER, detail, [SERVER, "package other; class String {}"]))
        self.assertFalse(spring_get_slot(SERVER, detail, []))
        for source in (SERVER.replace("package example;", "package example;\nimport other.*;"),
                       SERVER.replace("package example;", "package example;\nimport static other.Container.String;"),
                       SERVER.replace("class UnitController", "class UnitController<String>"),
                       SERVER.replace("class UnitController", "class UnitController extends Base"),
                       SERVER.replace("public String getUnit", "public <String> String getUnit")):
            with self.subTest(source=source):
                self.assertFalse(spring_get_slot(source, detail, [source]))

    def test_ordinary_get_method_requires_complete_non_generic_declaration(self):
        detail = next(fact for fact in _java(PurePosixPath("UnitController.java"), SERVER)
                      if fact["handler"] == "getUnit")
        positive = SERVER.replace("public String getUnit", "public /* type */ java.lang.String getUnit")
        self.assertTrue(spring_get_slot(positive, detail, [positive]))
        declarations = ("public final<String>String getUnit", "public final /* trivia */ <String>\nString getUnit",
                        "public synchronized<String>String getUnit", "public <T, String> String getUnit",
                        "public final java.lang.String getUnit")
        for signature in declarations:
            with self.subTest(signature=signature):
                source = SERVER.replace("public String getUnit", signature)
                self.assertFalse(spring_get_slot(source, detail, [source]))
        preceding_modifier = SERVER.replace('    @GetMapping("/{unit-id}")', '    final\n    @GetMapping("/{unit-id}")')
        self.assertFalse(spring_get_slot(preceding_modifier, detail, [preceding_modifier]))

    def test_method_type_variable_withholds_the_governed_binding(self):
        server = SERVER.replace("public String getUnit", "public final<String>String getUnit")
        self._governed(CLIENT, server, "/units/{unit}", None, "UnitService.fetch", "getUnit")

    def test_shadowed_string_withholds_both_directions_in_governed_publication(self):
        source = SERVER.replace("public String list()", "public java.lang.String list()")
        for package, controller in (("example", source), ("alternate", source.replace(
                "package example;", "package example;\nimport alternate.String;"))):
            shadow = f"""package {package};
class String {{
    String(java.lang.String value) {{
        if (!value.matches("[0-9]+")) {{ throw new IllegalArgumentException(); }}
    }}
}}
"""
            with self.subTest(package=package):
                self._governed(CLIENT, controller, "/units/{unit}", None, "UnitService.fetch", "getUnit",
                               extra_server=shadow)

    def test_governed_publication_preserves_both_raw_routes_and_withholds_false_links(self):
        self._governed(CLIENT, SERVER, "/units/{unit}", "/units/{unit-id}", "UnitService.fetch", "getUnit")

    def test_renamed_shifted_pair_has_identical_proof_boundary(self):
        client = "\n/* shifted */\n\n" + CLIENT.replace("UnitService", "LibraryClient").replace(
            "/units", "/volumes").replace("fetch(unit", "find(code").replace("!unit", "!code").replace("${unit}", "${code}")
        server = "\n\n" + SERVER.replace("/units", "/volumes").replace("unit-id", "item-key").replace("getUnit", "lookup")
        self._governed(client, server, "/volumes/{code}", "/volumes/{item-key}", "LibraryClient.find", "lookup")

    def test_constraints_and_competing_gets_withhold_the_governed_binding(self):
        for server in (SERVER.replace("{unit-id}", "{unit-id:[0-9]+}"),
                       SERVER.rstrip()[:-1] + '    @GetMapping("/fixed")\n'
                       '    public String fixed() { return ""; }\n}\n'):
            with self.subTest(server=server):
                self._governed(CLIENT, server, "/units/{unit}", None, "UnitService.fetch", "getUnit")

    def test_missed_active_route_annotations_withhold_the_governed_binding(self):
        for annotation in ('@Deprecated @GetMapping("/fixed")',
                           '@ /* split */ GetMapping("/fixed")',
                           '@org.springframework.web.bind.annotation.GetMapping("/fixed")',
                           '@Deprecated @RequestMapping(path = "/fixed", method = RequestMethod.GET)'):
            server = SERVER.rsplit("}", 1)[0] + f'    {annotation}\n    public String fixed() {{ return ""; }}\n}}\n'
            with self.subTest(annotation=annotation):
                self._governed(CLIENT, server, "/units/{unit}", None, "UnitService.fetch", "getUnit")

    def test_inert_route_annotations_do_not_block_the_positive(self):
        server = SERVER.replace('public String list() { return ""; }',
                                'public String list() { return "@GetMapping"; }\n'
                                '    // @Deprecated @GetMapping("/fixed")\n'
                                '    /* @RequestMapping("/fixed") */')
        self._governed(CLIENT, server, "/units/{unit}", "/units/{unit-id}", "UnitService.fetch", "getUnit")

    def test_unrecognized_controller_with_active_get_withholds_repository_join(self):
        competing = SERVER.replace("UnitController", "OtherController").replace(
            "@RestController", "@Deprecated @RestController")
        self._governed(CLIENT, SERVER, "/units/{unit}", None, "UnitService.fetch", "getUnit",
                       extra_server=competing)

    def _governed(self, client, server, caller_route, provider_route, symbol, handler, *, extra_server=None):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            workspace = root / "workspace"
            workspace.mkdir()
            enterprise = "enterprise:direct-get"
            client_repo, server_repo = "repo:client", "repo:server"
            mapping = {"serviceKey": literal_service_key("localhost", 8080), "repositoryId": server_repo}
            operator = {"actor": "operator", "policy": policy}
            reviewer = {"actor": "reviewer", "policy": policy}
            publisher = {"actor": "publisher", "policy": policy}
            proposal = setup(workspace, {"enterpriseId": enterprise, "repositories": [
                {"id": repo, "name": repo} for repo in (client_repo, server_repo)], "providerMappings": [mapping]}, **operator)
            approve_registry(workspace, proposal, proposal["digest"], **reviewer)
            registry = _load(workspace, enterprise)
            onboarding = SourceOnboarding(workspace, root / "source", enterprise)
            store = RevisionStore(root / "publication", enterprise)
            ledger = store.verification_ledger
            scopes, readers, contributions = {}, {}, {}
            for repo, file, code in ((client_repo, "client.service.ts", client), (server_repo, "UnitController.java", server)):
                checkout = root / repo.split(":")[1]
                checkout.mkdir()
                (checkout / file).write_text(code, encoding="utf-8", newline="\n")
                if repo == server_repo and extra_server is not None:
                    (checkout / "OtherController.java").write_text(extra_server, encoding="utf-8", newline="\n")
                git(checkout, "init", "--quiet")
                git(checkout, "config", "user.name", "Fixture")
                git(checkout, "config", "user.email", "fixture@example.invalid")
                git(checkout, "config", "core.hooksPath", str(root / "disabled-hooks"))
                git(checkout, "config", "core.autocrlf", "false")
                git(checkout, "add", "--", ".")
                dates = dict.fromkeys(("GIT_AUTHOR_DATE", "GIT_COMMITTER_DATE"), "2025-01-01T00:00:00Z")
                with patch.dict(os.environ, dates):
                    git(checkout, "commit", "--quiet", "-m", "Fixture")
                onboarding.bind(LocalBinding(repo, checkout), **operator)
                scope = propose_source_scope(workspace, enterprise, repo, git(checkout, "rev-parse", "HEAD"), **operator)
                source_approval = onboarding.approve(scope, scope["digest"], **reviewer)
                scopes[repo], binding = onboarding.resume(source_approval, **operator)
                reader = readers[repo] = SnapshotReader(workspace, scopes[repo], binding, **operator)
                baseline = extract_snapshot(reader, ledger=ledger)
                extraction = (admit_direct_angular_get(reader, baseline, ledger, file) if repo == client_repo
                              else admit_spring_get_slots(reader, baseline, ledger))
                contributions[repo] = prepare_contribution(repo, None, extraction, repository_scope=True, ledger=ledger)
            model = reconcile(registry, contributions, ledger=ledger)
            with self.assertRaisesRegex(RegistryError, "VERIFICATION_REQUIRED"):
                store.propose(model, scopes[client_repo], base_revision=None, **operator)
            staged = store.propose(model, scopes[client_repo], base_revision=None, contributions=contributions,
                                   registry=registry, additional_scopes=(scopes[server_repo],), **operator)
            with self.assertRaisesRegex(RegistryError, "APPROVAL_REQUIRED"):
                store.publish(staged["id"], **publisher)
            store.approve(staged["id"], staged["digest"], **reviewer)
            store.publish(staged["id"], **publisher)
            graph = store.published(actor="reader", policy=policy)
            if provider_route is None:
                self.assertTrue(any(edge["type"] == "INVOKES" for edge in graph["assertions"].values()))
                self.assertFalse(graph["bindings"])
                return
            binding, = [item for item in graph["bindings"].values() if item.get("ruleVersion") == 2]
            edge = graph["assertions"][binding["assertionId"]]
            caller, operation = edge["from"], binding["apiId"]
            detail, = [edge for edge in graph["assertions"].values()
                       if edge["from"] == operation and edge["type"] == "HANDLED_BY"]
            self.assertEqual(graph["concepts"][caller]["properties"]["symbol"], symbol)
            self.assertEqual(graph["concepts"][detail["to"]]["properties"]["symbol"], handler)
            self.assertEqual(graph["concepts"][binding["referenceId"]]["properties"]["path"], caller_route)
            self.assertEqual(graph["concepts"][operation]["properties"]["path"], provider_route)
            self.assertEqual(binding["conditions"]["authority"], {"scheme": "http", "host": "localhost",
                                                                   "port": 8080, "mode": "literal"})
            self.assertEqual(len(binding["evidenceIds"]), 3)
            for key in binding["evidenceIds"]:
                citation = graph["evidence"][key]
                self.assertTrue(EvidenceRegistry().verify(readers[citation["repositoryId"]], citation))
            collection, = [item["id"] for item in graph["concepts"].values() if item["kind"] == "APIOperation"
                           and item["properties"]["path"] == caller_route.rsplit("/", 1)[0]]
            without = compile_graph(reconcile({**registry, "providerMappings": []}, contributions, ledger=ledger))
            competing = deepcopy(registry)
            other = {**mapping, "repositoryId": client_repo}
            competing["providerMappings"].append({**other, "approvalId": "approval:competing"})
            competing["approvals"]["competing"] = {"changes": {"providerMappings": [other]}}
            ambiguous = compile_graph(reconcile(competing, contributions, ledger=ledger))
            with (patch.object(SnapshotReader, "read", side_effect=AssertionError("graph only")),
                  patch.object(SnapshotReader, "for_model", side_effect=AssertionError("graph only"))):
                query = GraphQuery(graph, allowed=lambda *_: True)
                for start, end, direction in ((caller, detail["to"], "outgoing"), (detail["to"], caller, "incoming")):
                    self.assertTrue(query.paths(start, end, direction=direction, include_conditional=True)["paths"])
                    self.assertFalse(query.paths(start, end, direction=direction)["paths"])
                    for denied in [("binding", binding["id"]), ("reference_state", binding["referenceId"]),
                                   *(("evidence", key) for key in binding["evidenceIds"])]:
                        restricted = GraphQuery(graph, allowed=lambda kind, key: (kind, key) != denied)
                        try:
                            self.assertFalse(restricted.paths(start, end, direction=direction,
                                                              include_conditional=True)["paths"])
                        except ModelError as error:
                            self.assertEqual(error.code, "NOT_FOUND")
                self.assertFalse(query.paths(caller, collection, include_conditional=True)["paths"])
                for unresolved in (without, ambiguous):
                    self.assertFalse(GraphQuery(unresolved, allowed=lambda *_: True)
                                     .paths(caller, detail["to"], include_conditional=True)["paths"])
            print(f"Governed direct GET {caller_route} -> {provider_route}, {graph['revision']}, three citations")

    def test_getabreak_pins_read_only(self):
        root = os.environ.get("KGE_GETABREAK_PINS")
        if not root:
            self.skipTest("KGE_GETABREAK_PINS is required for exact read-only comparison")
        root = Path(root)
        client_path = "gestion-vacaciones/src/app/core/services/department.service.ts"
        server_path = "gestion-vacaciones/src/main/java/com/iem/tfm/infrastructure/apirest/controller/DepartmentController.java"
        sources = []
        for name, commit, tree, source in (
                ("frontend", "580dec77b19e5240fadf2a64f7c8c210f9e64e04", "68200cb41c3edd52e958de53dda11ad004035b41",
                 client_path),
                ("backend", "45be718743621ddd07045c6b5a458d6621e9109e", "115d96337511e30ca48a2172df6e938205c5853e",
                 server_path)):
            checkout = root / name
            self.assertEqual(git(checkout, "rev-parse", "HEAD"), commit)
            self.assertEqual(git(checkout, "rev-parse", "HEAD^{tree}"), tree)
            self.assertEqual(git(checkout, "status", "--porcelain"), "")
            sources.append(subprocess.check_output(["git", "-C", str(checkout), "show", f"{commit}:{source}"]).decode())
        proof = prove_direct_get(sources[0])
        self.assertEqual((proof.path, proof.symbol, proof.call_line), ("/department/{id}",
                         "DepartmentService.getDepartmentById", 32))
        facts = [fact for fact in _java(PurePosixPath(server_path), sources[1]) if fact.get("kind") == "api.operation"]
        self.assertEqual([(row["path"], row["handler"]) for row in facts
                          if spring_get_slot(sources[1], row, sources[1:])],
                         [("/department/{department-id}", "getDepartment")])
