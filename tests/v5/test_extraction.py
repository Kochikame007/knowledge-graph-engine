import unittest
from pathlib import PurePosixPath

from kge_v5.evidence import SnapshotReader
from kge_v5.extraction import Adapter, _java, extract_snapshot
from kge_v5.ingestion_plan import plan_ingestion
from kge_v5.reconcile import prepare_contribution, reconcile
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

        from unittest.mock import patch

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
