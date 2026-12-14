import json
from pathlib import Path
import tempfile
import unittest

from kge_v5.sources.inventory import (
    FixtureInventory, GitHubInventory, discover_registered_repositories, discover_repositories, read_inventory_page,
)
from kge_v5.sources.registry import RegistryError, approve_registry, setup


FIXTURES = (
    Path(__file__).resolve().parents[2]
    / "KGE-implementation-pack-v5/KGE-implementation-pack-v5/fixtures/enterprise"
)
ENTERPRISE = "enterprise:fixture"


def policy(actor, operation, scope):
    grants = {
        "propose_registry": ("operator", ENTERPRISE),
        "approve_registry": ("reviewer", ENTERPRISE),
        "list_repository_metadata": (
            "operator", (ENTERPRISE, "github.example.invalid", "fixture-org")
        ),
    }
    return grants.get(operation) == (actor, scope)


class RegistryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.workspace = Path(directory.name)
        self.path = self.workspace / "config" / "scope.json"
        self.request = json.loads((FIXTURES / "context.json").read_text(encoding="utf-8"))

    def preview(self, request=None, **kwargs):
        return setup(self.workspace, self.request if request is None else request,
                     actor="operator", policy=policy, **kwargs)

    def approve(self, proposal, digest=None):
        return approve_registry(self.workspace, proposal, digest or proposal["digest"],
                                actor="reviewer", policy=policy)

    def test_shared_app_code_registered_once_for_two_discoveries(self):
        self.request["repositories"] = [
            {"id": "repo:one", "name": "service", "appCodeId": "appcode:1002"},
            {"id": "repo:two", "name": "service", "appCodeId": "appcode:1002"},
        ]
        proposal = self.preview()
        self.assertFalse(self.path.exists())
        accepted = self.approve(proposal)
        self.assertEqual(len(accepted["journeys"]), 2)
        self.assertEqual(len(accepted["repositories"]), 2)
        self.assertEqual(sum(app["code"] == "1002" for app in accepted["appCodes"]), 1)
        self.assertTrue(all("appcode:1002" in item["appCodeRefs"]
                            for item in accepted["discoveries"]))
        self.assertIn("001", {app["code"] for app in accepted["appCodes"]})
        self.assertEqual(self.preview()["changes"], {})
        self.assertIn("appcode:1002", self.preview()["reusedIds"])

    def test_headless_missing_input_writes_nothing(self):
        with self.assertRaisesRegex(RegistryError, "^NEEDS_INPUT$") as error:
            self.preview({"enterpriseId": ENTERPRISE})
        self.assertEqual(error.exception.fields, ("appCodes",))
        self.assertEqual(list(self.workspace.iterdir()), [])

    def test_interactive_host_prompts_only_for_missing_field(self):
        asked = []

        def prompt(field):
            asked.append(field)
            return self.request[field]

        proposal = self.preview({"enterpriseId": ENTERPRISE}, prompt=prompt)
        self.assertEqual(asked, ["appCodes"])
        self.assertEqual(len(proposal["changes"]["appCodes"]), 4)
        self.assertEqual(list(self.workspace.iterdir()), [])

    def test_onboarding_manifest_binds_discovery_rule_to_review_and_inventory(self):
        manifest_path = FIXTURES.parents[1] / "examples" / "onboarding-request.json"
        request = json.loads(manifest_path.read_text(encoding="utf-8"))
        proposal = self.preview(request)
        self.assertEqual(proposal["changes"]["repositoryDiscovery"], request["repositoryDiscovery"])
        pages = json.loads((FIXTURES / "github-pages.json").read_text(encoding="utf-8"))["pages"]
        provider = FixtureInventory("github.example.invalid", "fixture-org", pages)
        with self.assertRaisesRegex(RegistryError, "^NEEDS_INPUT$"):
            discover_registered_repositories(self.workspace, provider, ENTERPRISE, actor="operator", policy=policy)
        self.approve(proposal)
        found = discover_registered_repositories(self.workspace, provider, ENTERPRISE, actor="operator", policy=policy)
        self.assertEqual([item["id"] for item in found["repositories"] if item["disposition"] == "candidate"],
                         [101, 102, 105, 111])
        self.assertEqual(self.preview({"enterpriseId": ENTERPRISE})["changes"], {})

    def test_interactive_and_headless_report_exact_nested_missing_fields(self):
        request = {"enterpriseId": ENTERPRISE, "journeys": [{"id": "journey:one"}]}
        with self.assertRaisesRegex(RegistryError, "^NEEDS_INPUT$") as error:
            self.preview(request)
        self.assertEqual(error.exception.fields, ("journeys[0].name",))
        calls = []

        def prompt(field):
            calls.append(field)
            return "Journey one"

        proposal = self.preview(request, prompt=prompt)
        self.assertEqual(calls, ["journeys[0].name"])
        self.assertFalse(self.path.exists())
        self.approve(proposal)
        self.assertEqual(self.preview(request, prompt=prompt)["changes"], {})
        self.assertEqual(calls, ["journeys[0].name"])

    def test_remote_scope_prompts_only_for_missing_values_and_reuses_approved_fields(self):
        request = {**self.request, "repositoryDiscovery": {"provider": "github", "caseSensitive": False}}
        values = self.request["repositoryDiscovery"]
        calls = []

        def prompt(field):
            calls.append(field)
            return values[field.rsplit(".", 1)[1]]

        proposal = self.preview(request, prompt=prompt)
        self.assertEqual(calls, ["repositoryDiscovery.host", "repositoryDiscovery.organization",
                                 "repositoryDiscovery.delimiter"])
        self.assertFalse(self.approve(proposal)["repositoryDiscovery"]["caseSensitive"])
        amendment = {"enterpriseId": ENTERPRISE, "repositoryDiscovery": {"delimiter": "_"}}
        revised = self.preview(amendment, prompt=lambda field: self.fail(field))
        approved = self.approve(revised)["repositoryDiscovery"]
        self.assertEqual((approved["host"], approved["delimiter"]), ("github.example.invalid", "_"))

    def test_cycle_case_collision_and_unknown_owner_rejected(self):
        cases = [
            ("CONTAINMENT_CYCLE", "appCodes", [
                {"id": "appcode:a", "code": "a", "parentId": "appcode:b"},
                {"id": "appcode:b", "code": "b", "parentId": "appcode:a"},
            ]),
            ("CASE_COLLISION", "appCodes", [
                {"id": "appcode:a", "code": "Foo"},
                {"id": "appcode:b", "code": "foo"},
            ]),
            ("INVALID_SCOPE", "repositories", [
                {"id": "repo:bad", "name": "Unknown", "appCodeId": "appcode:absent"},
            ]),
        ]
        for code, field, values in cases:
            with self.subTest(code=code), self.assertRaisesRegex(RegistryError, f"^{code}$"):
                self.preview({"enterpriseId": ENTERPRISE, field: values})
        self.assertEqual(list(self.workspace.iterdir()), [])

    def test_unauthorized_actor_and_tampered_digest_cannot_write(self):
        self.request["principal"] = "reviewer"
        with self.assertRaisesRegex(RegistryError, "^ACCESS_DENIED$"):
            setup(self.workspace, self.request, actor="stranger", policy=policy)
        proposal = self.preview()
        proposal["changes"]["journeys"][0]["name"] = "Changed after review"
        with self.assertRaisesRegex(RegistryError, "^APPROVAL_MISMATCH$"):
            self.approve(proposal)
        self.assertFalse(self.path.exists())

    def test_unknown_provider_is_rejected_before_inventory_or_writes(self):
        request = {**self.request, "repositoryDiscovery": {
            **self.request["repositoryDiscovery"], "provider": "unknown",
        }}
        calls = []

        def policy(actor, operation, scope):
            calls.append(operation)
            return operation == "propose_registry"

        with self.assertRaisesRegex(RegistryError, "^INVALID_SCOPE$") as error:
            setup(self.workspace, request, actor="operator", policy=policy)
        self.assertEqual(error.exception.fields, ("repositoryDiscovery.provider",))
        self.assertEqual(calls, ["propose_registry"])
        self.assertEqual(list(self.workspace.iterdir()), [])

    def test_same_actor_cannot_approve_own_proposal(self):
        proposal = self.preview()
        with self.assertRaisesRegex(RegistryError, "^SELF_APPROVAL$"):
            approve_registry(self.workspace, proposal, proposal["digest"],
                             actor="operator", policy=lambda *_: True)
        self.assertFalse(self.path.exists())

    def test_stale_proposal_keeps_accepted_revision(self):
        stale = self.preview()
        self.request["journeys"][0]["name"] = "Reviewed name"
        accepted = self.approve(self.preview())
        old_bytes = self.path.read_bytes()
        with self.assertRaisesRegex(RegistryError, "^REGISTRY_STALE_BASE$"):
            self.approve(stale)
        self.assertEqual(self.path.read_bytes(), old_bytes)
        self.assertEqual(json.loads(old_bytes)["revision"], accepted["revision"])

    def test_legacy_links_remain_when_new_participation_is_added(self):
        self.request["journeys"][0]["legacyAppCodeRefs"] = ["appcode:1002"]
        self.approve(self.preview())
        request = {
            "enterpriseId": ENTERPRISE,
            "journeys": [{"id": "journey:fund-switch", "discoveryRefs": ["discovery:shared"]}],
        }
        accepted = self.approve(self.preview(request))
        journey = accepted["journeys"][0]
        self.assertEqual(journey["legacyAppCodeRefs"], ["appcode:1002"])
        self.assertEqual(journey["discoveryRefs"], ["discovery:fund-switch", "discovery:shared"])
        self.assertEqual(len(accepted["approvals"]), 2)


class InventoryTests(unittest.TestCase):
    def test_mock_pages_are_bounded_to_approved_scope(self):
        pages = json.loads((FIXTURES / "github-pages.json").read_text(encoding="utf-8"))["pages"]
        host, org = "github.example.invalid", "fixture-org"
        provider = FixtureInventory(host, org, pages)
        first = read_inventory_page(provider, ENTERPRISE, host, org, actor="operator", policy=policy)
        second = read_inventory_page(provider, ENTERPRISE, host, org, actor="operator",
                                     policy=policy, cursor=first["nextCursor"])
        self.assertIsNone(second["nextCursor"])
        with self.assertRaisesRegex(RegistryError, "^ACCESS_DENIED$"):
            read_inventory_page(None, ENTERPRISE, host, "denied", actor="operator", policy=policy)
        with self.assertRaisesRegex(RegistryError, "^INVENTORY_INCOMPLETE$"):
            read_inventory_page(provider, ENTERPRISE, host, org,
                                actor="operator", policy=policy, limit=1)

    def test_enterprise_fixture_expected_prefix_results_and_incomplete_visibility(self):
        context = json.loads((FIXTURES / "context.json").read_text(encoding="utf-8"))
        expected = json.loads((FIXTURES / "expected.json").read_text(encoding="utf-8"))
        pages = json.loads((FIXTURES / "github-pages.json").read_text(encoding="utf-8"))["pages"]
        rule = context["repositoryDiscovery"]
        provider = FixtureInventory(rule["host"], rule["organization"], pages)
        codes = {app["id"]: app["code"] for app in context["appCodes"]}
        result = discover_repositories(provider, ENTERPRISE, rule, codes, actor="operator", policy=policy)
        for classification in ("candidate", "ambiguous", "excluded", "nonmatching"):
            found = [repo["id"] for repo in result["repositories"] if repo["disposition"] == classification]
            self.assertEqual(found, expected[f"{classification}Ids"])
        self.assertEqual(len(result["repositories"]), expected["uniqueVisibleRepositories"])
        self.assertEqual(result["completeness"], "complete")
        limited = discover_repositories(provider, ENTERPRISE, rule, codes, actor="operator",
                                        policy=policy, max_pages=1)
        self.assertEqual(limited["completeness"], "incomplete")

    def test_github_pagination_does_not_follow_cross_host_links(self):
        seen = []

        def response(url):
            seen.append(url)
            return 200, [], '<https://wrong.invalid/api/v3/orgs/fixture-org/repos?page=2>; rel="next"'

        host, org = "github.example.invalid", "fixture-org"
        provider = GitHubInventory(host, org, response, enterprise_server=True)
        with self.assertRaisesRegex(RegistryError, "^INVENTORY_INCOMPLETE$"):
            read_inventory_page(provider, ENTERPRISE, host, org, actor="operator", policy=policy)
        self.assertEqual(len(seen), 1)
        self.assertTrue(seen[0].startswith("https://github.example.invalid/api/v3/orgs/fixture-org/repos?"))

    def test_github_numeric_org_cursor_is_rebuilt_at_the_reviewed_endpoint(self):
        seen = []
        host, org = "github.example.invalid", "fixture-org"

        def response(url):
            seen.append(url)
            next_page = f'<https://{host}/organizations/42/repos?page=2>; rel="next"' if len(seen) == 1 else None
            return 200, [{"id": 1, "name": "1001-demo", "owner": {"id": 42, "login": org}}], next_page

        provider = GitHubInventory(host, org, response)
        first = read_inventory_page(provider, ENTERPRISE, host, org, actor="operator", policy=policy)
        self.assertEqual(first["nextCursor"], "2")
        read_inventory_page(provider, ENTERPRISE, host, org, actor="operator", policy=policy,
                            cursor=first["nextCursor"])
        self.assertIn("/orgs/fixture-org/repos?", seen[1])
        self.assertTrue(seen[1].endswith("page=2"))
