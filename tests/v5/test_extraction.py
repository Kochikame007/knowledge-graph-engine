import json
import unittest
from dataclasses import replace
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from unittest.mock import patch

from kge_v5.acquisition.java_spring import spring_post_inventory
from kge_v5.graph.compiler import canonical_json, compile_graph
from kge_v5.sources.evidence import EvidenceRegistry, Locator, SnapshotReader
from kge_v5.acquisition.extraction import Adapter, _java, extract_snapshot
from kge_v5.graph.explorer import explorer_payload
from kge_v5.acquisition.ingestion_plan import assess_acquisition, plan_ingestion
from kge_v5.acquisition.mechanism_catalog import mechanism_fingerprint, mechanism_versions
from kge_v5.acquisition.mechanisms import CorrelationBudget, CorrelationResult, Correlator, CoverageGap, MechanismRegistry
from kge_v5.graph.reconcile import prepare_contribution, reconcile, stage_contribution
from kge_v5.graph.query import GraphQuery
from kge_v5.sources.registry import RegistryError, _load, approve_registry, setup
from kge_v5.sources.source import SourceScope
from kge_v5.proof.verification import VerificationLedger
from test_source import ENTERPRISE, FIXTURE, REPO, SourceFixture


class SpringPostInventoryTests(unittest.TestCase):
    def inventory(self, body, imports="import org.springframework.web.bind.annotation.*;"):
        return spring_post_inventory(f"package controls; {imports}\nclass Routes {{ {body} }}")

    def test_token_equivalent_post_annotations(self):
        for annotation in (
            "@ RequestMapping(method = RequestMethod.POST)",
            "@ /* separator */ RequestMapping(\nmethod = RequestMethod /* separator */ . POST)",
            "@ org.springframework.web.bind.annotation . PostMapping(\"/jobs\")",
            "// real annotation follows a carriage return\r@RequestMapping(method=RequestMethod.POST)",
        ):
            with self.subTest(annotation=annotation):
                self.assertEqual(self.inventory(f"{annotation} void first() {{}}"), (True, 1))

    def test_inert_text_and_noncompeting_routes(self):
        self.assertEqual(self.inventory('''
            String literal = "@RequestMapping(method=RequestMethod.POST)";
            char at = '@';
            String block = """
              @RequestMapping(method=RequestMethod.POST)
              """;
            // @PostMapping
            /* @RequestMapping(method=RequestMethod.POST) */
        '''), (False, 0))
        self.assertEqual(self.inventory('''
            @ /* separator */ GetMapping("/jobs") void shortcut() {}
            @ RequestMapping(method = RequestMethod . GET) void explicit() {}
        '''), (True, 0))

    def test_uncertain_routes_do_not_clear_uniqueness(self):
        for declaration in (
            "@RequestMapping(method={RequestMethod.GET, RequestMethod.POST}) void route() {}",
            '@RequestMapping("/jobs") void route() {}',
            "@ custom.GetMapping void route() {}",
            "@ /* separator */ interface ComposedRoute {}",
        ):
            with self.subTest(declaration=declaration):
                self.assertIsNone(self.inventory(declaration))


class PolyglotExtractionTests(SourceFixture, unittest.TestCase):
    def reader(self):
        return SnapshotReader(self.known, self.scope, self.binding, actor="operator", policy=self.policy)

    def test_disabled_and_unsupported_observations_never_become_verified_facts(self):
        declaration = Adapter("fixture-api", "1", lambda path: path.name == "main.py",
                              lambda *_: [{"kind": "api.operation", "method": "GET", "path": "/unprocessed",
                                           "handler": "example"}, {"kind": "fixture.unknown"}], ("api",),
                              intermediates=("fixture.unknown",))
        disabled = Correlator("fixture-disabled", "1", 1, lambda *_: self.fail("disabled correlator ran"),
                              ("api",), consumes=("api.operation",), available=False, recognizes=declaration.matches)
        registration = MechanismRegistry((declaration,), (disabled,))
        ledger = VerificationLedger(self.workspace / "verification", ENTERPRISE)
        reader = self.reader()
        result = extract_snapshot(reader, mechanisms=registration, ledger=ledger)
        self.assertEqual(result["candidates"], [])
        coverage = result["correlationCoverage"]
        self.assertEqual(coverage["unresolvedObservations"], {"api.operation": 1, "fixture.unknown": 1})
        self.assertEqual(coverage["outcomes"], [
            {"id": disabled.id, "status": "UNAVAILABLE", "eligible": 1, "processed": 0, "unresolved": 1}])
        unresolved = result["acquisitionObservations"]["records"]
        self.assertEqual({item["kind"]: item["gaps"][0]["reason"] for item in unresolved.values()},
                         {"api.operation": "UNAVAILABLE", "fixture.unknown": "NO_APPLICABLE_CORRELATOR"})
        self.assertTrue(all(item["state"] == "UNRESOLVED" and item["anchorEvidenceId"] in result["evidence"]
                            for item in unresolved.values()))
        registry = _load(self.known, ENTERPRISE)
        sealed = prepare_contribution(REPO, None, result, ledger=ledger, repository_scope=True)
        ledger.check_contribution(sealed)
        compiled = compile_graph(reconcile(registry, {REPO: sealed}, ledger=ledger))
        self.assertFalse(any(fact["kind"] == "APIOperation" for fact in compiled["concepts"].values()))
        plan = assess_acquisition(reader, registry, [{"repositoryId": REPO, "category": "api", "format": ".py"}],
                                  ownership=[[], []], coverage={}, mechanisms=registration, roles=[])
        scoped = next(row for row in plan["requirements"][0]["scopes"] if row["supportingUnits"])
        self.assertNotIn("repositoryCorrelators", scoped)
        self.assertEqual(scoped["correlationGaps"], [{"id": disabled.id, "reason": "CORRELATOR_UNAVAILABLE"}])

    def test_dependent_correlators_see_only_declared_upstream_outputs_in_stable_order(self):
        adapter = Adapter("fixture-route", "1", lambda path: path.name == "main.py",
                          lambda *_: [{"kind": "fixture.route"}], ("api",))
        calls = []

        def transform(source_kind, target_kind, label):
            def invoke(facts, evidence):
                calls.append(label)
                index, fact = next((index, fact) for index, fact in enumerate(facts) if fact["kind"] == source_kind)
                self.assertIn(fact["evidenceIds"][0], evidence)
                return CorrelationResult(({**fact, "kind": target_kind, "method": "GET", "path": "/composed",
                                           "handler": "fixture"},), processed=(index,))
            return invoke

        producer = Correlator("fixture-normalize", "1", 30, transform("fixture.route", "fixture.normalized", "first"),
                              ("api",), consumes=("fixture.route",), produces=("fixture.normalized",),
                              intermediates=("fixture.normalized",))
        dependent = Correlator("fixture-final", "1", 1, transform("fixture.normalized", "api.operation", "second"),
                               ("api",), consumes=("fixture.normalized",), inputs=("fixture.normalized",),
                               requires=(producer.id,), produces=("api.operation",), recognizes=adapter.matches)
        observer = Correlator("fixture-independent", "1", 40, transform("fixture.route", "fixture.other", "other"),
                              ("api",), consumes=("fixture.route",), produces=("fixture.other",))
        registry = MechanismRegistry((adapter,), (observer, dependent, producer))
        result = extract_snapshot(self.reader(), mechanisms=registry)
        self.assertEqual(calls, ["first", "second", "other"])
        self.assertEqual([row["kind"] for row in result["candidates"]], ["api.operation", "fixture.other"])
        self.assertEqual(result["correlationCoverage"]["unresolvedObservations"], {})
        self.assertEqual([row["processed"] for row in result["correlationCoverage"]["outcomes"]], [1, 1, 1])
        with self.assertRaisesRegex(RegistryError, "CYCLIC_MECHANISM_DEPENDENCY"):
            MechanismRegistry((adapter,), (replace(producer, requires=(dependent.id,)), dependent))
        with self.assertRaisesRegex(RegistryError, "INVALID_MECHANISM_PREREQUISITE"):
            MechanismRegistry((adapter,), (dependent,))
        self.assertNotEqual(mechanism_fingerprint(registry), mechanism_fingerprint(
            MechanismRegistry((adapter,), (observer, replace(dependent, inputs=("fixture.other",)), producer))))
        self.assertNotEqual(mechanism_fingerprint(registry), mechanism_fingerprint(
            MechanismRegistry((adapter,), (observer, dependent, producer), CorrelationBudget(runs=1))))
        plan = assess_acquisition(self.reader(), _load(self.known, ENTERPRISE),
                                  [{"repositoryId": REPO, "category": "api", "format": ".py"}],
                                  ownership=[[], []], coverage={}, mechanisms=registry, roles=[])
        scoped = next(row for row in plan["requirements"][0]["scopes"] if row["supportingUnits"])
        self.assertEqual(scoped["repositoryCorrelators"][0]["status"], "PREREQUISITES_UNVERIFIED")

    def test_failures_missing_inputs_and_budget_keep_unresolved_observations(self):
        adapter = Adapter("fixture-declaration", "1", lambda path: path.name == "main.py",
                          lambda *_: [{"kind": "fixture.raw"}], ("api",))

        def fail(*_):
            raise ValueError("private callback text")

        failed = Correlator("fixture-failed", "1", 1, fail, ("api",),
                            consumes=("fixture.raw",), produces=("fixture.normalized",))
        dependent = Correlator("fixture-dependent", "1", 2, lambda *_: self.fail("dependency was missing"), ("api",),
                               requires=(failed.id,), inputs=("fixture.normalized",), consumes=("fixture.normalized",))
        no_match = Correlator("fixture-absent", "1", 3, lambda *_: self.fail("absent input"), ("api",),
                              consumes=("fixture.absent",))
        no_input = replace(no_match, id="fixture-no-input", inputs=("fixture.needed",), consumes=("fixture.raw",))
        reader = self.reader()
        result = extract_snapshot(reader, mechanisms=MechanismRegistry((adapter,),
                                                                      (failed, dependent, no_match, no_input)))
        audit = result["correlationCoverage"]
        self.assertEqual([row["status"] for row in audit["outcomes"]],
                         ["FAILED", "MISSING_PREREQUISITE", "NOT_APPLICABLE", "MISSING_PREREQUISITE"])
        self.assertEqual(audit["unresolvedObservations"], {"fixture.raw": 1})
        self.assertNotIn("private callback text", str(audit))
        bounded = extract_snapshot(reader, mechanisms=MechanismRegistry(
            (adapter,), (failed, dependent), CorrelationBudget(runs=0)))
        self.assertEqual([row["status"] for row in bounded["correlationCoverage"]["outcomes"]],
                         ["DEFERRED_BUDGET", "MISSING_PREREQUISITE"])
        self.assertEqual(bounded["candidates"], [])
        oversized = replace(failed, correlate=lambda facts, evidence: CorrelationResult((
            {**facts[0], "kind": "fixture.normalized"},
        ), processed=(0,)))
        limited = extract_snapshot(reader, mechanisms=MechanismRegistry(
            (adapter,), (oversized,), CorrelationBudget(units=1)))
        self.assertEqual(limited["correlationCoverage"]["outcomes"][0]["status"], "DEFERRED_BUDGET")

    def test_registered_mechanisms_integrate_acquisition_order_coverage_and_verification(self):
        reader = self.reader()
        path = "python/main.py"
        ledger = VerificationLedger(self.workspace / "verification", ENTERPRISE)
        registry = _load(self.known, ENTERPRISE)
        calls = []
        matches = lambda path: path.name == "main.py"
        declaration = Adapter("fixture-declaration", "2", matches, lambda *_: [{"kind": "fixture.route"}],
                              ("api",), evidence_requests=lambda path, fact: (Locator(path, 1, 1),))

        def correlate(candidates, evidence):
            calls.append("join")
            fact, = candidates
            self.assertIn(fact["evidenceIds"][0], evidence)
            return CorrelationResult((
                {"kind": "api.operation", "method": "GET", "path": "/fixture", "handler": "fixture",
                 "adapter": fact["adapter"], "evidenceIds": fact["evidenceIds"]},
            ), (CoverageGap(declaration.id, path, "FIXTURE_NEEDS_REVIEW"),))

        def inspect(candidates, evidence):
            calls.append("observe")
            return CorrelationResult()

        join = Correlator("fixture-join", "1", 10, correlate, ("api",), consumes=("fixture.route",),
                          recognizes=matches)
        observer = Correlator("fixture-observer", "1", 20, inspect, ("api",), recognizes=matches)
        registration = MechanismRegistry((declaration,), (observer, join))
        self.assertEqual(mechanism_versions(registration),
                         mechanism_versions(MechanismRegistry((declaration,), (join, observer))))
        self.assertNotEqual(mechanism_versions(registration),
                            mechanism_versions(MechanismRegistry((declaration,), (replace(join, version="2"), observer))))
        plan = assess_acquisition(reader, registry, [{"repositoryId": REPO, "category": "api", "format": ".py"}],
                                  ownership=[[], []], coverage={}, mechanisms=registration, roles=[])
        scoped = next(row for row in plan["requirements"][0]["scopes"] if row["supportingUnits"])
        self.assertEqual(scoped["mechanisms"][0]["id"], "fixture-declaration")
        self.assertEqual([item["id"] for item in scoped["repositoryCorrelators"]],
                         ["fixture-join", "fixture-observer"])
        extraction = extract_snapshot(reader, mechanisms=registration, ledger=ledger)
        self.assertEqual(calls, ["join", "observe"])
        positive, = extraction["candidates"]
        evidence = extraction["evidence"][positive["evidenceIds"][0]]
        self.assertEqual((evidence["path"], evidence["startLine"]), (path, 1))
        self.assertTrue(EvidenceRegistry().verify(reader, evidence))
        self.assertIn("FIXTURE_NEEDS_REVIEW", extraction["coverageReport"]["reasons"])
        self.assertEqual(extraction["coverageReport"]["categories"]["api"]["recognizedConstructs"], 1)
        prepared = prepare_contribution(REPO, None, extraction, ledger=ledger, repository_scope=True)
        ledger.check_contribution(prepared)
        graph = compile_graph(reconcile(registry, {REPO: prepared}, ledger=ledger))
        self.assertTrue(any(item["kind"] == "APIOperation" for item in graph["concepts"].values()))
        with self.assertRaisesRegex(RegistryError, "VERIFICATION_MISMATCH"):
            ledger.check_extraction({**extraction, "candidates": []}, REPO)
        with self.assertRaisesRegex(RegistryError, "DUPLICATE_MECHANISM"):
            MechanismRegistry((declaration,), (join, join))
        with self.assertRaisesRegex(RegistryError, "DUPLICATE_ADAPTER"):
            MechanismRegistry((declaration, declaration), ())

    def test_registration_prevents_unavailable_execution_and_invalid_proof(self):
        reader = self.reader()
        adapter = Adapter("fixture", "1", lambda path: path.name == "main.py",
                          lambda *_: [{"kind": "fixture.route"}], ("api",))
        unavailable = replace(adapter, available=False, parse=lambda *_: self.fail("unavailable parser executed"))
        result = extract_snapshot(reader, mechanisms=MechanismRegistry((unavailable,)))
        self.assertEqual(result["candidates"], [])
        self.assertIn("ADAPTER_UNAVAILABLE", result["coverageReport"]["reasons"])
        self.assertNotEqual(mechanism_versions(MechanismRegistry((unavailable,))),
                            mechanism_versions(MechanismRegistry((adapter,))))
        foreign = replace(adapter, evidence_requests=lambda *_: (Locator("foreign.py"),))
        with self.assertRaisesRegex(RegistryError, "INVALID_LOCATOR"):
            extract_snapshot(reader, mechanisms=MechanismRegistry((foreign,)))
        fake = Correlator("fixture-fake", "1", 1, lambda *_: CorrelationResult((
            {"kind": "fixture.correlated", "evidenceIds": ["ev:foreign"]},
        )), ("api",))
        with self.assertRaisesRegex(RegistryError, "INVALID_CORRELATION_EVIDENCE"):
            extract_snapshot(reader, mechanisms=MechanismRegistry((adapter,), (fake,)))
        with self.assertRaisesRegex(RegistryError, "INVALID_MECHANISM"):
            MechanismRegistry((replace(adapter, parse="import source plugin"),))

    def test_polyglot_routes_are_static_evidenced_candidates(self):
        result = extract_snapshot(self.reader())
        operations = [fact for fact in result["candidates"] if fact["kind"] == "api.operation"]
        self.assertEqual({(fact["method"], fact["path"]) for fact in operations}, {("GET", "/accounts")})
        self.assertEqual({fact["adapter"] for fact in operations}, {"python-source", "typescript-express"})
        self.assertTrue(all(fact["handler"] and fact["evidenceIds"][0] in result["evidence"]
                            for fact in operations))

    def test_explicit_polyglot_module_ownership_preserves_distinct_providers(self):
        applications = [{"id": f"app:{name}", "name": name, "appCodeId": "appcode:local"}
                        for name in ("python", "typescript")]
        proposal = setup(self.known, {"enterpriseId": ENTERPRISE, "applications": applications},
                         actor="operator", policy=self.policy)
        registry = approve_registry(self.known, proposal, proposal["digest"],
                                    actor="reviewer", policy=self.policy)
        self.scope = self.approve(self.commit)
        result = extract_snapshot(self.reader())
        candidate = prepare_contribution(REPO, None, result, module_applications={
            "python": "app:python", "typescript": "app:typescript",
        })
        graph = reconcile(registry, {REPO: candidate})
        routes = [item for item in graph["concepts"].values() if item["kind"] == "APIOperation"]
        self.assertEqual({item["ownerId"] for item in routes}, {"app:python", "app:typescript"})
        self.assertEqual({(item["properties"]["method"], item["properties"]["path"]) for item in routes},
                         {("GET", "/accounts")})

    def test_trusted_adapter_can_be_added_without_core_change(self):
        adapter = Adapter("fake", "1", lambda path: path.name == "main.py",
                          lambda path, text: [{"kind": "fixture.observation", "name": "test"}])
        result = extract_snapshot(self.reader(), adapters=[adapter])
        self.assertEqual(result["adapterVersions"], {"fake": "1"})
        self.assertEqual([fact["kind"] for fact in result["candidates"]], ["fixture.observation"])
        self.assertIn("UNSUPPORTED", {entry["state"] for entry in result["coverage"]})

    def test_budget_marks_truncation(self):
        self.assertTrue(extract_snapshot(self.reader(), max_files=1)["truncated"])

    def test_plan_reuses_job_for_repeated_approved_repository(self):
        def allowed(actor, operation, scope):
            return actor == "operator" and (
                operation == "plan_ingestion" and scope == ENTERPRISE
                or operation == "queue_approved_source" and scope == (ENTERPRISE, REPO, self.commit)
            )

        single = plan_ingestion(self.known, ENTERPRISE, [self.scope], actor="operator", policy=allowed)
        repeated = plan_ingestion(self.known, ENTERPRISE, [self.scope, self.scope],
                                  actor="operator", policy=allowed)
        self.assertEqual(single, repeated)
        self.assertEqual([job["state"] for job in single["jobs"]], ["QUEUED"])


class ConsumerExtractionTests(SourceFixture, unittest.TestCase):
    fixture_path = FIXTURE.parents[1] / "consumer"

    def test_static_maven_spring_workflow_and_nx_expectations(self):
        reader = SnapshotReader(self.known, self.scope, self.binding, actor="operator", policy=self.policy)
        result = extract_snapshot(reader)
        by_kind = {}
        for item in result["candidates"]:
            by_kind.setdefault(item["kind"], []).append(item)
        dependency, = by_kind["dependency.maven.declared"]
        self.assertEqual(dependency["artifactId"], "spring-boot-starter-web")
        self.assertIsNone(dependency["declaredVersion"])
        self.assertNotIn("resolvedVersion", dependency)
        route, = by_kind["api.operation"]
        self.assertEqual((route["method"], route["path"], route["handler"]), ("GET", "/accounts", "accounts"))
        reference, = by_kind["api.reference"]
        self.assertEqual((reference["method"], reference["path"], reference["serviceKey"]),
                         ("POST", "/eligibility", "switch-provider"))
        used = {item["name"] for item in by_kind["config.binding"]}
        self.assertEqual(used, {"switch.eligibility.enabled", "switch.eligibility.url"})
        self.assertIn("switch.eligibility.timeout", {item["name"] for item in by_kind["config.declared"]})
        jobs = {item["name"]: item for item in by_kind["pipeline.job.declared"]}
        self.assertEqual(jobs["package"]["needs"], ["test"])
        self.assertNotIn("executionStatus", jobs["test"])
        self.assertEqual({item["name"] for item in by_kind["build.project-target"]}, {"build", "test"})
        self.assertEqual(by_kind["dependency.npm.declared"][0]["range"], "^17.0.0")


class JavaRouteTests(unittest.TestCase):
    PATHLESS_POST = """
package sample.carts;
import org.springframework.http.MediaType;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping(value = "/carts/{customerId:.*}/items")
public class Items {
  @RequestMapping(produces = MediaType.APPLICATION_JSON_VALUE, method = RequestMethod.GET)
  public Item list(@PathVariable String customerId) { return null; }

  @RequestMapping(consumes = MediaType.APPLICATION_JSON_VALUE, method = RequestMethod.POST)
  public Item add(@PathVariable String customerId, @RequestBody Item item) { return item; }
}
"""

    def test_pathless_json_post_preserves_the_class_constraint_and_whole_file_evidence(self):
        result = CoverageTests().extract({"Items.java": self.PATHLESS_POST})
        route, = result["candidates"]
        self.assertEqual((route["method"], route["path"], route["handler"]),
                         ("POST", "/carts/{customerId:.*}/items", "add"))
        evidence, = [result["evidence"][key] for key in route["evidenceIds"]]
        self.assertEqual((evidence["path"], evidence["startLine"], evidence["endLine"]),
                         ("Items.java", None, None))
        self.assertEqual(result["coverage"][0]["reason"], "UNSUPPORTED_ROUTE_DECLARATION")

    def test_pathless_json_post_withholds_unproved_declarations(self):
        original = self.PATHLESS_POST
        controls = {
            "wrong method": original.replace("RequestMethod.POST", "RequestMethod.PATCH"),
            "different constraint": original.replace("customerId:.*", "customerId:[0-9]+"),
            "different variable": original.replace("String customerId, @RequestBody", "String other, @RequestBody"),
            "wrong import": original.replace("org.springframework.web.bind.annotation.*", "example.bind.*"),
            "static routing annotation": original.replace("package sample.carts;",
                "package sample.carts;\nimport static fake.Shadow.RequestMapping;"),
            "static routing enum across lines": original.replace("package sample.carts;",
                "package sample.carts; import /*guard*/ static\nfake.Shadow.RequestMethod;"),
            "static wildcard": original.replace("package sample.carts;", "package sample.carts;\nimport static fake.Shadow.*;"),
            "ordinary media shadow on same line": original.replace("import org.springframework.http.MediaType;",
                "import org.springframework.http.MediaType; import fake.MediaType;"),
            "static media shadow": original.replace("package sample.carts;",
                "package sample.carts;\nimport static fake.Shadow.MediaType;"),
            "qualified constant shadow": original.replace("public class Items {",
                "public class Items {\n  public static final Alias MediaType = null;"),
            "shadowed method enum": original.replace("public class Items {", "public class Items {\n"
                                                      "  enum RequestMethod { POST, GET }\n"),
            "foreign overload": original.replace("  public Item add", "  private Item add"),
            "opaque literal": original.replace("method = RequestMethod.POST", 'method = "fake" RequestMethod.POST'),
            "lexical split": original.replace("@RequestMapping(consumes", "@Request/* split */Mapping(consumes"),
            "nested handler": original.replace("  @RequestMapping(consumes", "  class Nested {\n"
                                                "  @RequestMapping(consumes").rstrip() + "\n}\n",
            "unknown trailing separator": original.replace(":.*}/items", ":.*}/items/"),
        }
        for name, source in controls.items():
            with self.subTest(name=name):
                result = CoverageTests().extract({"Items.java": source})
                self.assertFalse([fact for fact in result["candidates"] if fact.get("method") == "POST"])

    def test_pathless_post_requires_bounded_package_authority(self):
        source = self.PATHLESS_POST.replace("package sample.carts;", "package sample.carts;\n"
                                           "import static org.slf4j.LoggerFactory.getLogger;")
        competitor = "package sample /* a comment */ . carts; @interface RequestMapping {}"
        files = {"Items.java": source, "DifferentFile.java": competitor}
        for result in (CoverageTests().extract(files),
                       CoverageTests().extract(files, paths=["Items.java"]),
                       CoverageTests().extract({"Items.java": source}, truncated=True)):
            self.assertFalse([fact for fact in result["candidates"] if fact.get("method") == "POST"])
        unrelated = {**files, "DifferentFile.java": competitor.replace(". carts", ". other")}
        route, = CoverageTests().extract(unrelated)["candidates"]
        self.assertEqual((route["method"], route["handler"]), ("POST", "add"))

    def test_dynamic_route_marks_partial_without_discarding_static_route(self):
        result = CoverageTests().extract({"Example.java": '@RestController\npublic class Example {\n'
                                          '@GetMapping("/static") public String known() { return ""; }\n'
                                          '@GetMapping(BASE_PATH) public String dynamic() { return ""; }\n}'})
        self.assertEqual(result["coverage"][0]["state"], "PARTIAL")
        self.assertEqual(result["coverage"][0]["reason"], "UNSUPPORTED_ROUTE_DECLARATION")
        self.assertEqual([item["path"] for item in result["candidates"]], ["/static"])

    def test_mvc_class_prefix_and_legacy_method_mapping(self):
        source = """
@Controller
@RequestMapping("/owners")
public class OwnerController {
  @GetMapping("/new") public String form() { return "form"; }
  @RequestMapping(path = "/new", method = RequestMethod.POST)
  public String submit() { return "done"; }
  // @GetMapping("/fake") public String hidden() { return "bad"; }
}
"""
        facts = _java(PurePosixPath("OwnerController.java"), source)
        self.assertEqual([(item["method"], item["path"], item["handler"]) for item in facts],
                         [("GET", "/owners/new", "form"), ("POST", "/owners/new", "submit")])


class CoverageTests(unittest.TestCase):
    def extract(self, files, *, truncated=False, **options):
        class Reader:
            snapshot_id = "snap:fixture"
            inventory = {"files": [{"path": path} for path in sorted(files)], "truncated": truncated}
            _scope = SourceScope(ENTERPRISE, "registry:fixture", REPO, "0" * 40, "reviewer")
            _protected_values = ()

            def read(self, locator):
                text = files[locator.path]
                return ("\n".join(text.splitlines()[locator.start_line - 1:locator.end_line])
                        if locator.start_line else text)

        return extract_snapshot(Reader(), **options)

    def _module_route_files(self):
        files = {"pom.xml": "<project><artifactId>root</artifactId><modules>"
                 "<module>billing</module><module>reporting</module></modules></project>"}
        for module in ("billing", "reporting"):
            files[f"{module}/pom.xml"] = f"<project><artifactId>{module}</artifactId></project>"
            files[f"{module}/Current.java"] = f"""package {module};
import org.springframework.web.bind.annotation.*;
@RestController
public class Current {{
    @GetMapping("/current")
    public String {module}() {{ return "current"; }}
}}
"""
        return files

    def test_declared_modules_scope_routes_and_replace_legacy_identity(self):
        files = self._module_route_files()
        registry = {"enterpriseId": ENTERPRISE, "schemaVersion": "1.1",
                    "repositories": [{"id": REPO, "ownershipMode": "repository"}]}
        extraction = self.extract(files)
        candidate = prepare_contribution(REPO, None, extraction, repository_scope=True)
        model = reconcile(registry, {REPO: candidate})
        compiled = compile_graph(model)
        old_source = self.extract({"billing/Current.java": files["billing/Current.java"]})
        legacy = prepare_contribution(REPO, None, old_source, repository_scope=True)
        old_route, = (item for item in legacy["concepts"] if item["kind"] == "APIOperation")
        scoped = stage_contribution(registry, {REPO: legacy}, candidate)["model"]
        self.assertNotIn(old_route["id"], scoped["concepts"])
        self.assertIn(old_route["id"], scoped.get("tombstones", {}))
        routes = {model["concepts"][item["ownerId"]]["name"]: item for item in model["concepts"].values()
                  if item["kind"] == "APIOperation"}
        self.assertEqual(set(routes), {"billing", "reporting"})
        prioritized = explorer_payload(compiled, [REPO], allowed=lambda *_: True, max_views=5, section_limit=1)
        capped = explorer_payload(compiled, [REPO], allowed=lambda *_: True, max_views=3, section_limit=1)
        self.assertTrue(capped["truncated"])
        for name, route in routes.items():
            edges = [edge for edge in model["assertions"].values()
                     if edge["type"] == "HANDLED_BY" and edge["from"] == route["id"]]
            edge, = edges
            self.assertEqual(model["concepts"][edge["to"]]["properties"]["symbol"], name)
            self.assertIn(edge["id"], prioritized["views"][route["id"]]["neighborhood"]["outgoing"])
            self.assertIn(edge["id"], prioritized["views"][edge["to"]]["neighborhood"]["incoming"])
            self.assertIn(edge["to"], capped["nodes"])
            self.assertNotIn(edge["to"], capped["views"])
            query = GraphQuery(compiled, allowed=lambda kind, key: True)
            for direction, left, right in (("outgoing", route["id"], edge["to"]), ("incoming", edge["to"], route["id"])):
                walk = query.paths(left, right, direction=direction, edge_types=("HANDLED_BY",))
                self.assertEqual(walk["paths"][0]["assertionIds"], [edge["id"]])
            self.assertEqual({model["evidence"][item]["path"] for item in edge["evidenceIds"]},
                             {"pom.xml", f"{name}/pom.xml", f"{name}/Current.java"})
            denials = (("concept", route["ownerId"]), *(("evidence", key) for key in edge["evidenceIds"]))
            for denial in denials:
                restricted = GraphQuery(compiled, allowed=lambda kind, key: (kind, key) != denial)
                self.assertNotIn(route["id"], restricted._view["concepts"])
                self.assertNotIn(edge["to"], restricted._view["concepts"])
                self.assertNotIn(edge["id"], restricted._view["assertions"])
        without_roots = self.extract({path: value for path, value in files.items() if path != "pom.xml"})
        unresolved = prepare_contribution(REPO, None, without_roots, repository_scope=True)
        self.assertIn("ENDPOINT_OWNER_UNRESOLVED", unresolved["diagnostics"])
        self.assertFalse(any(item["kind"] == "APIOperation" for item in unresolved["concepts"]))

    def test_module_route_partial_refresh_preserves_siblings_and_prior_revision(self):
        files = self._module_route_files()
        registry = {"enterpriseId": ENTERPRISE, "schemaVersion": "1.1",
                    "repositories": [{"id": REPO, "ownershipMode": "repository"}]}

        def prepare(paths):
            return prepare_contribution(REPO, None, self.extract({path: files[path] for path in paths}),
                                        repository_scope=True)

        first = prepare(("billing/Current.java",))
        second = prepare(("reporting/Current.java",))
        old_route, = (item["id"] for item in first["concepts"] if item["kind"] == "APIOperation")
        # Reconstruct the historical legacy merge produced before module identities.
        for group in ("concepts", "assertions"):
            entries = {row["id"]: row for row in first[group]}
            for row in second[group]:
                if row["id"] in entries:
                    entries[row["id"]]["evidenceIds"] += row["evidenceIds"]
                else:
                    entries[row["id"]] = row
            first[group] = list(entries.values())
        first["evidence"].update(second["evidence"])
        historic = compile_graph(reconcile(registry, {REPO: first}))
        partial = prepare(("pom.xml", "billing/pom.xml", "billing/Current.java"))
        self.assertFalse(partial["complete"])
        update = stage_contribution(registry, {REPO: first}, partial)
        self.assertNotIn(old_route, update["model"]["concepts"])
        self.assertIn("ENDPOINT_SIBLING_UNSEEN", update["diagnostics"])
        self.assertIn(old_route, GraphQuery(historic, allowed=lambda *_: True)._view["concepts"])
        unmatched = stage_contribution(registry, {REPO: second}, partial)
        self.assertIn(old_route, unmatched["model"]["concepts"])
        full = prepare(files)
        full["complete"] = True
        after = stage_contribution(registry, update["contributions"], full)
        by_owner = {after["model"]["concepts"][row["ownerId"]]["name"]: row["id"]
                    for row in after["model"]["concepts"].values() if row["kind"] == "APIOperation"}
        self.assertEqual(set(by_owner), {"billing", "reporting"})
        successive = stage_contribution(registry, after["contributions"], partial)
        self.assertTrue(set(by_owner.values()) <= successive["model"]["concepts"].keys())
        fallback = stage_contribution(registry, successive["contributions"], prepare(("billing/Current.java",)))
        self.assertNotIn(old_route, fallback["model"]["concepts"])
        self.assertTrue(set(by_owner.values()) <= fallback["model"]["concepts"].keys())
        new_name = self.extract({"billing/Current.java": files["billing/Current.java"].replace("/current", "/renamed")})
        without_owner = prepare_contribution(REPO, None, new_name, repository_scope=True)
        unresolved = stage_contribution(registry, fallback["contributions"], without_owner)
        self.assertFalse(any(row["kind"] == "APIOperation" and row["properties"]["path"] == "/renamed"
                             for row in unresolved["model"]["concepts"].values()))
        self.assertIn("ENDPOINT_OWNER_UNRESOLVED", unresolved["diagnostics"])
        withheld = stage_contribution(registry, fallback["contributions"], partial, retired_paths=("reporting/pom.xml",))
        self.assertNotIn(by_owner["reporting"], withheld["model"]["concepts"])
        self.assertIn("ENDPOINT_SCOPE_INCOMPLETE", withheld["diagnostics"])
        restored = stage_contribution(registry, withheld["contributions"], full)
        self.assertTrue(set(by_owner.values()) <= restored["model"]["concepts"].keys())

    def test_module_route_withholds_ambiguous_owner_and_conflicting_handlers(self):
        files = self._module_route_files()
        registry = {"enterpriseId": ENTERPRISE, "schemaVersion": "1.1",
                    "repositories": [{"id": REPO, "ownershipMode": "repository"}]}

        def prepare(data):
            return prepare_contribution(REPO, None, self.extract(data), repository_scope=True)

        for invalid in ({path: data for path, data in files.items() if path != "billing/pom.xml"},
                        {**files, "pom.xml": files["pom.xml"].replace("<module>billing</module>",
                                                                      "<module>billing</module><module>billing</module>")}):
            candidate = prepare(invalid)
            self.assertIn("ENDPOINT_OWNER_UNRESOLVED", candidate["diagnostics"])
            self.assertEqual([row["properties"]["symbol"] for row in candidate["concepts"]
                              if row["kind"] == "CodeSymbol"], ["reporting"])
        prior = prepare(files)
        overload = files["billing/Current.java"].rsplit("}", 1)[0] + (
            '@GetMapping("/current") public String billing(int limit) { return "rival"; }\n}\n')
        for rival in ({**files, "billing/Rival.java": files["billing/Current.java"].replace("class Current", "class Rival")},
                      {**files, "billing/Current.java": overload}):
            collision = prepare(rival)
            self.assertIn("ENDPOINT_HANDLER_CONFLICT", collision["diagnostics"])
            update = stage_contribution(registry, {REPO: prior}, collision)
            routes = [row for row in update["model"]["concepts"].values() if row["kind"] == "APIOperation"]
            self.assertEqual([update["model"]["concepts"][row["ownerId"]]["name"] for row in routes], ["reporting"])

        rival = {key: value for key, value in files.items() if not key.startswith("billing/Current")}
        rival["billing/Rival.java"] = files["billing/Current.java"].replace("class Current", "class Rival")
        incomplete = prepare(rival)
        hidden = stage_contribution(registry, {REPO: prior}, incomplete)
        self.assertIn("ENDPOINT_HANDLER_UNSEEN", hidden["diagnostics"])
        self.assertFalse(any(row["kind"] == "APIOperation"
                             and hidden["model"]["concepts"][row["ownerId"]]["name"] == "billing"
                             for row in hidden["model"]["concepts"].values()))
        replaced = stage_contribution(registry, {REPO: prior}, incomplete, retired_paths=("billing/Current.java",))
        self.assertTrue(any(row["kind"] == "APIOperation"
                            and replaced["model"]["concepts"][row["ownerId"]]["name"] == "billing"
                            for row in replaced["model"]["concepts"].values()))

        extraction = self.extract(files)
        controller = next(row for row in extraction["candidates"] if row.get("handler") == "billing")
        controller["adapter"] = "neighboring-declaration"
        nearby = prepare_contribution(REPO, None, extraction, repository_scope=True)
        self.assertIn("ENDPOINT_OWNER_UNRESOLVED", nearby["diagnostics"])
        self.assertEqual([row["properties"]["symbol"] for row in nearby["concepts"]
                          if row["kind"] == "CodeSymbol"], ["reporting"])

    def test_module_route_remembers_unresolved_handlers_across_partial_restart(self):
        files = self._module_route_files()
        registry = {"enterpriseId": ENTERPRISE, "schemaVersion": "1.1",
                    "repositories": [{"id": REPO, "ownershipMode": "repository"}]}
        original_path, rival_path = "billing/Current.java", "billing/Rival.java"
        rival = files[original_path].replace("class Current", "class Rival").replace("String billing()", "String rival()")

        def prepare(data):
            return prepare_contribution(REPO, None, self.extract(data, truncated=True), repository_scope=True)

        original = prepare(files)
        partial = prepare({key: value for key, value in files.items() if key != original_path} | {rival_path: rival})
        simultaneous = prepare({**files, rival_path: rival})
        omitted = prepare({key: value for key, value in files.items() if key != original_path})
        historical = compile_graph(reconcile(registry, {REPO: original}))
        route = next(row["id"] for row in original["concepts"] if row["kind"] == "APIOperation" and
                     any(original["evidence"][key]["path"] == original_path for key in row["evidenceIds"]))
        unaffected = {key: row for key, row in historical["concepts"].items() if
                      any(historical["evidence"][cite]["path"] == "reporting/Current.java"
                          for cite in row.get("evidenceIds", ()))}
        historical_edge, = [edge for edge in historical["assertions"].values()
                            if edge["from"] == route and edge["type"] == "HANDLED_BY"]

        def hidden(stage):
            graph = compile_graph(stage["model"])
            self.assertNotIn("withheldModuleHandlers", graph)
            self.assertNotIn("moduleHandlerConflicts", graph)
            self.assertNotIn(route, graph["concepts"])
            self.assertFalse(any(edge["from"] == route or edge["to"] == route for edge in graph["assertions"].values()))
            self.assertTrue(all(graph["concepts"][key] == row for key, row in unaffected.items()))
            query = GraphQuery(graph, allowed=lambda *_: True)
            for symbol in (row["id"] for row in graph["concepts"].values() if row["kind"] == "CodeSymbol"):
                reverse = query.connections(symbol, direction="incoming")["items"]
                self.assertFalse(any(item["assertion"]["from"] == route for item in reverse))

        first = stage_contribution(registry, {REPO: original}, partial)
        hidden(first)
        state = json.loads(json.dumps(first["contributions"]))
        for observation in (partial, omitted, original, partial):
            stage = stage_contribution(registry, state, observation)
            hidden(stage)
            self.assertIn("ENDPOINT_HANDLER_UNSEEN", stage["diagnostics"])
            state = json.loads(json.dumps(stage["contributions"]))
        premature = stage_contribution(registry, state, partial, retired_paths=(original_path,), incomplete_changes=True)
        hidden(premature)
        invalidated = stage_contribution(registry, state, partial, retired_paths=(original_path,), handler_retired_paths=())
        hidden(invalidated)
        first_conflict = stage_contribution(registry, {}, simultaneous)
        hidden(stage_contribution(registry, json.loads(json.dumps(first_conflict["contributions"])), partial))
        overload = files[original_path].rsplit("}", 1)[0] + (
            '@GetMapping("/current") public String billing(int limit) { return "rival"; }\n}\n')
        duplicate_and_rival = prepare({**files, original_path: overload, rival_path: rival})
        overloaded = stage_contribution(registry, {}, duplicate_and_rival)
        hidden(stage_contribution(registry, overloaded["contributions"], partial))
        after_overload = stage_contribution(registry, overloaded["contributions"], partial, retired_paths=(original_path,))

        retired = stage_contribution(registry, state, partial, retired_paths=(original_path,))
        complete = stage_contribution(registry, state, {**partial, "complete": True})
        for qualified in (retired, complete, after_overload):
            self.assertNotIn("withheldModuleHandlers", qualified["contributions"][REPO])
            graph = compile_graph(qualified["model"])
            edge, = [row for row in graph["assertions"].values()
                     if row["from"] == route and row["type"] == "HANDLED_BY"]
            self.assertEqual(graph["concepts"][edge["to"]]["properties"]["symbol"], "rival")
            query = GraphQuery(graph, allowed=lambda *_: True)
            for direction, seed, target in (("outgoing", route, edge["to"]), ("incoming", edge["to"], route)):
                self.assertEqual(query.paths(seed, target, direction=direction, edge_types=("HANDLED_BY",))["paths"][0]
                                 ["assertionIds"], [edge["id"]])
        self.assertEqual(historical["concepts"][historical_edge["to"]]["properties"]["symbol"], "billing")
        with TemporaryDirectory() as directory:
            path = Path(directory)
            ledger = VerificationLedger(path / "ledger", ENTERPRISE)
            seal = lambda row: ledger._seal_contribution({**row, "verificationAudit": [], "extractionReceipts": []})
            durable = stage_contribution(registry, {REPO: seal(original)}, seal(partial), ledger=ledger)
            state_path = path / "state.json"
            state_path.write_text(json.dumps(durable["contributions"]), encoding="utf-8")
            restored = json.loads(state_path.read_bytes())
            restarted = VerificationLedger(path / "ledger", ENTERPRISE)
            hidden(stage_contribution(registry, restored, seal(partial), ledger=restarted))
            restored[REPO].pop("withheldModuleHandlers")
            with self.assertRaisesRegex(RegistryError, "VERIFICATION_MISMATCH"):
                stage_contribution(registry, restored, seal(partial), ledger=restarted)

    def test_openapi_handler_requires_compatible_generator_and_unique_override(self):
        files = {
            "openapi.yml": """openapi: 3.0.3
paths:
  /items/{itemId}:
    get:
      operationId: fetchItem
      tags: [items]
      responses:
        200:
          description: Found
  /external:
    $ref: other.yml#/paths/~1items
components:
  irrelevant:
    [REDACTED] text
""",
            "pom.xml": """<project><artifactId>example</artifactId><build><plugins><plugin>
<groupId>org.openapitools</groupId><artifactId>openapi-generator-maven-plugin</artifactId>
<executions><execution><goals><goal>generate</goal></goals><configuration>
<inputSpec>${project.basedir}/openapi.yml</inputSpec><generatorName>spring</generatorName>
<library>spring-boot</library><apiPackage>sample.api</apiPackage><generateApis>true</generateApis>
<configOptions><interfaceOnly>true</interfaceOnly><useTags>true</useTags></configOptions>
</configuration></execution></executions></plugin></plugins></build></project>""",
            "ItemsController.java": """package sample;
import sample.api.ItemsApi;
import org.springframework.web.bind.annotation.RestController;
@RestController
public class ItemsController implements ItemsApi {
    @Override
    public String fetchItem(String itemId) { return itemId; }
}""",
        }
        valid = self.extract(files)
        route, = (fact for fact in valid["candidates"] if fact["kind"] == "api.operation")
        self.assertEqual((route["path"], route["handler"]), ("/items/{itemId}", "fetchItem"))
        self.assertEqual({valid["evidence"][key]["path"] for key in route["evidenceIds"]}, files.keys())
        self.assertTrue(any(valid["evidence"][key]["path"] == "openapi.yml"
                            and valid["evidence"][key]["startLine"] == 3 for key in route["evidenceIds"]))
        self.assertIn("UNSUPPORTED_OPENAPI_PATH_ITEM", valid["coverageReport"]["reasons"])
        for edits in (
            {"pom.xml": files["pom.xml"].replace("<useTags>true", "<useTags>false")},
            {"SecondController.java": files["ItemsController.java"].replace("ItemsController", "SecondController")},
            {"ItemsController.java": files["ItemsController.java"].replace("fetchItem", "other")},
        ):
            with self.subTest(files=edits.keys()):
                facts = self.extract({**files, **edits})["candidates"]
                declared, = (fact for fact in facts if fact["kind"] == "api.operation")
                self.assertTrue(declared["declaredContract"])
                self.assertNotIn("handler", declared)

    def test_angular_client_requires_agreeing_approved_snapshot_environment_files(self):
        app = """import { HttpClient } from '@angular/common/http';
import { environment } from './environment';
class Example {
    private http = inject(HttpClient);
    base = environment.BASE + 'items';
    request(itemId: number) {
        return this.http.get<string>(this.base + '/' + itemId);
    }
    unsupported() { return this.http.get(makeUrl()); }
}
"""
        workspace = """{"projects":{"demo":{"targets":{"build":{"configurations":{"prod":{
        "fileReplacements":[{"replace":"environment.ts","with":"environment.prod.ts"}]}}}}}}}"""
        environment = """export const environment = {
    BASE: 'https://backend.example/api/'
};"""
        files = {"angular.json": workspace, "app.ts": app, "environment.ts": environment,
                 "environment.prod.ts": environment}
        result = self.extract(files)
        reference, = (fact for fact in result["candidates"] if fact["kind"] == "api.reference")
        self.assertEqual((reference["method"], reference["path"]), ("GET", "/items/{itemId}"))
        self.assertEqual({result["evidence"][key]["path"] for key in reference["evidenceIds"]}, files.keys())
        self.assertIn("UNSUPPORTED_ANGULAR_HTTP_EXPRESSION", result["coverageReport"]["reasons"])
        for edits in ({"environment.prod.ts": environment.replace("backend", "different")},
                      {"angular.json": "{}"}):
            with self.subTest(files=edits.keys()):
                result = self.extract({**files, **edits})
                self.assertFalse(any(fact["kind"] == "api.reference" for fact in result["candidates"]))
                self.assertIn("ANGULAR_HTTP_ENVIRONMENT_UNRESOLVED", result["coverageReport"]["reasons"])

    def test_fastapi_default_mount_joins_tracked_sources_and_withholds_conditional_mount(self):
        app = """from fastapi import FastAPI
from demo.routes import router
from demo.config import settings
app = FastAPI()
app.include_router(router, prefix=settings.API_ROOT)
"""
        files = {"backend/demo/main.py": app,
                 "backend/demo/routes.py": """from fastapi import APIRouter
router = APIRouter(prefix="/items")
@router.get("/{itemId}")
def read_item(itemId): pass
""",
                 "backend/demo/config.py": """from pydantic_settings import BaseSettings
class Settings(BaseSettings):
    API_ROOT: str = "/api/v1"
settings = Settings()
"""}
        result = self.extract(files)
        by_path = {fact["path"]: fact for fact in result["candidates"] if fact["kind"] == "api.operation"}
        self.assertEqual(set(by_path), {"/items/{itemId}", "/api/v1/items/{itemId}"})
        mount = by_path["/api/v1/items/{itemId}"]
        self.assertTrue(mount["declaredContract"])
        self.assertEqual({result["evidence"][key]["path"] for key in mount["evidenceIds"]}, files.keys())
        conditioned = app.replace("app.include_router", "if enabled:\n    app.include_router")
        result = self.extract({**files, "backend/demo/main.py": conditioned})
        self.assertFalse(any(fact["kind"] == "api.operation" for fact in result["candidates"]))

    def test_express_keeps_literal_and_local_constant_routes_and_counts_dynamic_routes(self):
        result = self.extract({"routes.ts": """
const one = express.Router();
const two = express.Router();
const FIXED = "/fixed";
one.get("/literal", plain);
two.post(FIXED, named);
one.get(buildPath(), dynamic);
// two.get("/comment", ignored);
const example = `
two.get("/text", ignored);
`;
"""})
        self.assertEqual({(fact["routeOwner"], fact["path"]) for fact in result["candidates"]},
                         {("one", "/literal"), ("two", "/fixed")})
        stats = result["coverageReport"]["categories"]["api"]
        self.assertEqual((stats["state"], stats["eligibleUnits"], stats["recognizedConstructs"],
                          stats["knownUnresolvedConstructs"]), ("partial", 1, 2, 1))

    def test_fastapi_uses_static_prefixes_and_keeps_other_routes_when_mount_is_unknown(self):
        result = self.extract({"main.py": '''
from fastapi import FastAPI, APIRouter
app = FastAPI()
one = APIRouter(prefix="/v1")
two = APIRouter()
@one.get("/items")
def read_items(): pass
@two.get("/items")
def other_items(): pass
@app.get("/health")
def health(): pass
@app.get(dynamic_path)
def unknown(): pass
@app.post
def malformed(): pass
app.include_router(one, prefix="/public")
app.include_router(two, prefix=dynamic_prefix)
'''})
        self.assertEqual({(fact["routeOwner"], fact["path"]) for fact in result["candidates"]},
                         {("one", "/public/v1/items"), ("app", "/health")})
        stats = result["coverageReport"]["categories"]["api"]
        self.assertGreaterEqual(stats["knownUnresolvedConstructs"], 3)
        self.assertIn("UNRESOLVED_FASTAPI_DECLARATION_OR_MOUNT", stats["reasons"])

    def test_minimal_pom_and_mixed_modules_report_coverage_without_offering_a_false_total(self):
        result = self.extract({"backend/pom.xml": """<project><groupId>org.demo</groupId>
<artifactId>fixture</artifactId><version>1</version><modules><module>child</module></modules></project>""",
                               "backend/program.unknown": "unknown language",
                               "web/empty.ts": "",
                               "web/malformed.py": "def broken(",
                               ".github/workflows/ci.yml": "jobs:\n  assemble:\n    runs-on: test\n"},
                              module_paths=("backend", "web"))
        build, = [fact for fact in result["candidates"] if fact["kind"] == "build.maven-project"]
        self.assertEqual((build["groupId"], build["artifactId"], build["version"], build["packaging"],
                          build["modules"]), ("org.demo", "fixture", "1", "jar", ["child"]))
        self.assertFalse(build["packagingDeclared"])
        report = result["coverageReport"]
        self.assertEqual(report["state"], "partial")
        self.assertEqual(report["inventory"]["knownUnits"], 5)
        self.assertIsNone(report["categories"]["build"]["eligibleUnits"])
        self.assertEqual(report["categories"]["delivery"]["recognizedConstructs"], 2)
        web = report["modules"]["web"]["categories"]["api"]
        self.assertEqual((web["inspectedUnits"], web["recognizedConstructs"]), (1, 0))
        self.assertIn("PARSER_REJECTED_INPUT", web["reasons"])
        empty = self.extract({"empty.ts": ""})["coverageReport"]
        self.assertEqual(empty["state"], "inspected")
        self.assertEqual(empty["totals"]["recognizedConstructs"], 0)

    def test_budget_inventory_and_selective_omissions_are_distinct(self):
        files = {"a.ts": "", "b.ts": "", "c.ts": ""}
        capped = self.extract(files, max_files=1)["coverageReport"]
        self.assertEqual(capped["categories"]["api"]["eligibleUnits"], 3)
        self.assertEqual(capped["categories"]["api"]["omittedUnits"], 2)
        self.assertIn("FILE_BUDGET", capped["reasons"])
        selection = self.extract(files, truncated=True, paths=["a.ts", "missing.ts"])["coverageReport"]
        self.assertIsNone(selection["categories"]["api"]["eligibleUnits"])
        self.assertEqual(selection["inventory"]["selection"], "selective")
        self.assertEqual(selection["inventory"]["unavailableRequestedUnits"], 1)
        self.assertTrue({"INVENTORY_TRUNCATED", "OUTSIDE_SELECTION", "REQUESTED_PATH_UNAVAILABLE"}
                        <= set(selection["reasons"]))

    def test_conflicting_adapter_facts_are_withheld_without_losing_other_facts(self):
        def route(path, handler):
            return {"kind": "api.operation", "method": "GET", "path": path, "handler": handler}

        adapters = [Adapter("first", "1", lambda _: True,
                            lambda *_: [route("/conflict", "one"), route("/stable", "same")], ("api",)),
                    Adapter("second", "1", lambda _: True,
                            lambda *_: [route("/conflict", "two"), route("/stable", "same")], ("api",))]
        result = self.extract({"routes.src": ""}, adapters=adapters)
        self.assertEqual([fact["path"] for fact in result["candidates"]], ["/stable"])
        stats = result["coverageReport"]["categories"]["api"]
        self.assertEqual((stats["recognizedConstructs"], stats["knownUnresolvedConstructs"]), (1, 1))
        self.assertIn("ADAPTER_DISAGREEMENT", stats["reasons"])

    def test_engineering_links_keep_declarations_profiles_and_library_usage_distinct(self):
        files = {
            "pom.xml": "<project><groupId>demo</groupId><artifactId>sample</artifactId></project>",
            "package.json": """{"name":"package-a","scripts":{"test":"echo NO_EXECUTION_FIXTURE"},
                "engines":{"node":">=20"},"dependencies":{"shared-lib":"^1.0.0"}}""",
            "project.json": """{"targets":{"test":{"executor":"sample:execute","dependsOn":["compile"],
                "configurations":{"ci": {}}}}}""",
            "application.yml": """storage:
  timeout: 10
  password: private-fixture-value
  idle: 20
---
spring:
  config:
    activate:
      on-profile: dev
storage:
  timeout: 5
""",
            "Settings.java": """public class Settings {
                  @Value("${storage.timeout:1}") private int timeout;
                }""",
            ".github/workflows/build.yml": """name: Verify
on: [push, pull_request]
jobs:
  compile:
    runs-on: ubuntu-latest
    steps:
      - run: npm run build
      - uses: actions/upload-artifact@v4
        with:
          name: bundle
          path: output/
  test:
    runs-on: ubuntu-latest
    needs: [compile]
    steps:
      - run: npm test
""",
        }
        first = self.extract(files)
        second = self.extract({"package.json": '{"name":"package-b","devDependencies":{"shared-lib":"~2.0.0"}}'})
        other = "repo:second"
        second["evidence"] = {"ev:other-package": {**next(iter(second["evidence"].values())),
                                                   "id": "ev:other-package", "repositoryId": other}}
        for fact in second["candidates"]:
            fact["evidenceIds"] = ["ev:other-package"]
        registry = {"enterpriseId": ENTERPRISE, "appCodes": [{"id": "appcode:local"}],
                    "applications": [{"id": app, "appCodeId": "appcode:local"} for app in ("app:one", "app:two")],
                    "repositories": [{"id": repo, "appCodeId": "appcode:local"} for repo in (REPO, other)]}
        graph = compile_graph(reconcile(registry, {
            REPO: prepare_contribution(REPO, "app:one", first),
            other: prepare_contribution(other, "app:two", second),
        }))
        query = GraphQuery(graph, allowed=lambda *_: True)
        self.assertEqual(len(query.discover("shared-lib", kind="DependencyPackage")["items"]), 1)
        uses = [item for item in graph["assertions"].values() if item["type"] == "DEPENDS_ON_LIBRARY"]
        self.assertEqual({item["to"] for item in uses}, {uses[0]["to"]})
        self.assertEqual({next(iter(item["properties"]["uses"]))["range"] for item in uses}, {"^1.0.0", "~2.0.0"})
        config = query.engineering("app:one", category="configuration")["items"]
        self.assertEqual({(item.get("profile"), item["default"]) for item in config
                          if item["kind"] == "config.declared" and item["name"] == "storage.timeout"},
                         {(None, "10"), ("dev", "5")})
        self.assertNotIn("private-fixture-value", canonical_json(graph))
        binding, = [item for item in graph["assertions"].values() if item["type"] == "CONFIGURED_BY"]
        self.assertEqual(graph["concepts"][binding["from"]]["properties"]["symbol"], "timeout")
        self.assertEqual(graph["concepts"][binding["to"]]["properties"]["key"], "storage.timeout")
        needs, = [item for item in graph["assertions"].values() if item["type"] == "NEEDS"]
        self.assertEqual((graph["concepts"][needs["from"]]["name"], graph["concepts"][needs["to"]]["name"]),
                         ("test", "compile"))
        self.assertTrue(any(item["type"] == "PRODUCES" for item in graph["assertions"].values()))
        self.assertTrue(any(item["type"] == "BUILD_DEFINED_BY" for item in graph["assertions"].values()))
        self.assertNotIn("executionStatus", canonical_json(graph))
        page = query.engineering("app:one", category="build", limit=1)
        next_page = query.engineering("app:one", category="build", limit=1, cursor=page["nextCursor"])
        self.assertNotEqual(page["items"], next_page["items"])
        self.assertNotIn("app:two", canonical_json(next_page))
        denied = GraphQuery(graph, allowed=lambda kind, _: kind != "evidence")
        self.assertFalse(denied.engineering("app:one")["items"])
        self.assertFalse(denied.discover("shared-lib", kind="DependencyPackage")["items"])

    def test_engineering_reports_unsupported_yaml_and_workflow_expressions(self):
        result = self.extract({
            "application.yml": "working: before\n---\nreference: *undefined\n",
            ".github/workflows/ci.yml": "jobs:\n  test:\n    runs-on: ${{ matrix.runner }}\n",
        })
        self.assertIn("UNSUPPORTED_SPRING_YAML", result["coverageReport"]["reasons"])
        self.assertIn("UNSUPPORTED_WORKFLOW_DECLARATION", result["coverageReport"]["reasons"])
        self.assertEqual({item["name"] for item in result["candidates"] if item["kind"] == "config.declared"},
                         {"working"})
        self.assertIn("helios", result["unsupportedCapabilities"])

    def test_hierarchy_groups_qualified_controllers_by_module_and_preserves_api_identity(self):
        controller = """package demo;
@RestController
public class Routes {
  @GetMapping("/status") public String status() { return ""; }
  @GetMapping("/jobs") public String jobs() { return ""; }
}
"""
        extraction = self.extract({"a/Routes.java": controller, "b/Routes.java": controller,
                                   "misc/library.py": "def helper(): pass\n"})
        registry = {"enterpriseId": ENTERPRISE, "appCodes": [{"id": "appcode:local"}],
                    "journeys": [{"id": "journey:first"}],
                    "repositories": [{"id": REPO, "appCodeId": "appcode:local"}],
                    "applications": [{"id": "app:" + name, "appCodeId": "appcode:local"}
                                     for name in ("a", "b")]}
        graph = compile_graph(reconcile(registry, {REPO: prepare_contribution(
            REPO, None, extraction, module_applications={"a": "app:a", "b": "app:b"})}))
        query = GraphQuery(graph, allowed=lambda *_: True)
        self.assertEqual(query.expand(ENTERPRISE, hierarchy="ownership")["children"][0]["concept"]["id"],
                         "journey:first")
        groups = query.discover("Routes", kind="EntryPointGroup")["items"]
        self.assertEqual(len(groups), 2)
        self.assertEqual({item["ownerId"] for item in groups}, {"app:a", "app:b"})
        for group in groups:
            view = query.expand(group["id"], hierarchy="ownership")
            self.assertEqual({item["concept"]["properties"]["path"] for item in view["children"]},
                             {"/status", "/jobs"})
            for item in view["children"]:
                route = item["concept"]
                self.assertEqual(route["ownerId"], group["ownerId"])
                self.assertEqual(query.expand(route["id"], hierarchy="ownership")["children"], [])
                self.assertEqual(len(query.expand(route["id"], hierarchy="implementation")["children"]), 1)
        self.assertEqual(len(query.discover("/status", kind="APIOperation")["items"]), 2)
