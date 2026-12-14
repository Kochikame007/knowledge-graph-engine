import unittest

from kge_v5.graph.ontology import ModelError, build_model, resolve_id


def concept(item_id, kind, **fields):
    return {"id": item_id, "kind": kind, **fields}


def assertion(id_suffix, source, relation, target, **fields):
    return {"id": f"assert:{id_suffix}", "from": source, "type": relation, "to": target, **fields}


def operation(item_id, provider):
    return concept(item_id, "APIOperation", ownerId=provider,
                   properties={"method": "POST", "path": "/eligibility"})


class OntologyTests(unittest.TestCase):
    def setUp(self):
        self.concepts = [
            concept("app:one", "Application"), concept("app:two", "Application"),
            concept("repo:consumer", "Repository"),
            concept("symbol:consumer", "CodeSymbol", contributionId="repo:consumer"),
            concept("ref:eligible", "ExternalReference",
                    properties={"method": "POST", "path": "/eligibility", "serviceKey": "provider"}),
            operation("api:one", "app:one"), operation("api:two", "app:two"),
        ]

    def test_equivalent_endpoint_in_distinct_providers_has_two_identities(self):
        model = build_model(self.concepts, [])
        self.assertEqual([key for key in model["concepts"] if key.startswith("api:")],
                         ["api:one", "api:two"])
        with self.assertRaisesRegex(ModelError, "^DUPLICATE_SEMANTIC_ID$"):
            build_model([*self.concepts, operation("api:duplicate", "app:one")], [])

    def test_distinct_contribution_call_sites_and_original_evidence_survive_binding(self):
        links = [
            assertion(f"call{number}", "symbol:consumer", "INVOKES", "ref:eligible",
                      contributionId="repo:consumer", callSite=f"handler:{number}",
                      evidenceIds=[f"ev:call{number}"])
            for number in (1, 2)
        ]
        binding = {"id": "binding:eligible", "referenceId": "ref:eligible",
                   "apiId": "api:one", "approvalId": "approval:provider"}
        model = build_model(self.concepts, links, bindings=[binding])
        self.assertEqual(model["assertions"]["assert:call2"]["to"], "ref:eligible")
        self.assertEqual(model["assertions"]["assert:call2"]["evidenceIds"], ["ev:call2"])
        self.assertEqual(model["bindings"]["binding:eligible"]["apiId"], "api:one")
        with self.assertRaisesRegex(ModelError, "^DUPLICATE_ASSERTION$"):
            build_model(self.concepts, [*links, {**links[1], "id": "assert:duplicate"}])

    def test_reviewed_alias_preserves_rename_and_cannot_shadow(self):
        alias = {"alias": "api:old-name", "conceptId": "api:one", "approvalId": "approval:rename"}
        model = build_model(self.concepts, [], aliases=[alias])
        self.assertEqual(resolve_id(model, "api:old-name"), "api:one")
        self.assertEqual(model["aliases"]["api:old-name"]["approvalId"], "approval:rename")
        self.assertIsNone(resolve_id(model, "api:unknown"))
        with self.assertRaisesRegex(ModelError, "^INVALID_ALIAS$"):
            build_model(self.concepts, [], aliases=[{**alias, "alias": "API:TWO"}])

    def test_two_journeys_link_to_one_app_code_and_its_single_api(self):
        nodes = [
            *self.concepts, concept("appcode:shared", "AppCode"),
            concept("discovery:one", "Discovery"), concept("discovery:two", "Discovery"),
            concept("journey:one", "Journey"), concept("journey:two", "Journey"),
        ]
        edges = [
            assertion("j1", "journey:one", "PARTICIPATES", "discovery:one"),
            assertion("j2", "journey:two", "PARTICIPATES", "discovery:two"),
            assertion("d1", "discovery:one", "PARTICIPATES", "appcode:shared"),
            assertion("d2", "discovery:two", "PARTICIPATES", "appcode:shared"),
            assertion("owner", "appcode:shared", "CONTAINS", "app:one"),
            assertion("api", "app:one", "EXPOSES", "api:one"),
        ]
        model = build_model(nodes, edges)
        self.assertEqual([key for key in model["concepts"] if key == "appcode:shared"],
                         ["appcode:shared"])
        self.assertEqual([edge["to"] for edge in model["assertions"].values()
                          if edge["type"] == "EXPOSES"], ["api:one"])
        with self.assertRaisesRegex(ModelError, "^INVALID_RELATIONSHIP$"):
            build_model(nodes, [*edges, assertion("reverse", "discovery:one", "PARTICIPATES", "journey:one")])

    def test_legacy_membership_remains_explicit_without_fabricated_discovery(self):
        nodes = [concept("journey:one", "Journey"), concept("appcode:one", "AppCode")]
        edge = assertion("old", "journey:one", "USES", "appcode:one", legacy=True)
        model = build_model(nodes, [edge])
        self.assertEqual(len(model["concepts"]), 2)
        with self.assertRaisesRegex(ModelError, "^LEGACY_APPROVAL_REQUIRED$"):
            build_model(nodes, [{**edge, "legacy": False}])

    def test_ui_event_and_library_entry_points_need_no_controller(self):
        nodes = [concept("app:suite", "Application")]
        edges = []
        for kind in ("ui", "event", "library"):
            nodes.append(concept(f"entry:{kind}", "EntryPoint", properties={"subtype": kind}))
            edges.append(assertion(kind, "app:suite", "EXPOSES", f"entry:{kind}"))
        self.assertEqual(len(build_model(nodes, edges)["assertions"]), 3)

    def test_repository_identity_is_provider_host_scoped_and_rename_safe(self):
        repositories = [
            concept("repo:one", "Repository", name="services",
                    properties={"providerHost": "git-one.invalid", "providerId": "42"}),
            concept("repo:two", "Repository", name="services",
                    properties={"providerHost": "git-two.invalid", "providerId": "42"}),
        ]
        self.assertEqual(len(build_model(repositories, [])["concepts"]), 2)
        renamed = {**repositories[0], "name": "services-renamed"}
        self.assertEqual(build_model([renamed, repositories[1]], [])["concepts"]["repo:one"], renamed)

    def test_ownership_fields_and_edges_cannot_form_combined_cycle(self):
        nodes = [concept("appcode:one", "AppCode", ownerId="appcode:two"),
                 concept("appcode:two", "AppCode")]
        edge = assertion("cycle", "appcode:one", "CONTAINS", "appcode:two")
        with self.assertRaisesRegex(ModelError, "^CONTAINMENT_CYCLE$"):
            build_model(nodes, [edge])
