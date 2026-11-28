import unittest
from pathlib import PurePosixPath
from unittest.mock import patch

from kge_v5.compiler import canonical_json, compile_graph
from kge_v5.evidence import SnapshotReader
from kge_v5.extraction import Adapter, _java, extract_snapshot
from kge_v5.ingestion_plan import plan_ingestion
from kge_v5.reconcile import prepare_contribution, reconcile
from kge_v5.query import GraphQuery
from kge_v5.registry import approve_registry, setup
from test_source import ENTERPRISE, FIXTURE, REPO, SourceFixture


class PolyglotExtractionTests(SourceFixture, unittest.TestCase):
    def reader(self):
        return SnapshotReader(self.known, self.scope, self.binding, actor="operator", policy=self.policy)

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
    def test_dynamic_route_marks_partial_without_discarding_static_route(self):
        class SyntheticReader:
            snapshot_id = "snap:fixture"
            inventory = {"files": [{"path": "Example.java"}], "truncated": False}

            def read(self, locator):
                return ('@RestController\npublic class Example {\n'
                        '@GetMapping("/static") public String known() { return ""; }\n'
                        '@GetMapping(BASE_PATH) public String dynamic() { return ""; }\n}')

        with patch("kge_v5.extraction.EvidenceRegistry.record", return_value={"id": "ev:fixture"}):
            result = extract_snapshot(SyntheticReader())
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

            def read(self, locator):
                return files[locator.path]

        with patch("kge_v5.extraction.EvidenceRegistry.record",
                   side_effect=lambda _, locator: {"id": "ev:" + locator.path, "path": locator.path,
                                                   "repositoryId": REPO, "snapshotId": "snap:fixture"}):
            return extract_snapshot(Reader(), **options)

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
