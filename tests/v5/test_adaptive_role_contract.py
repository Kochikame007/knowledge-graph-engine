"""Offline packet-driven controls for the shared semantic version instructions."""

from collections import Counter
import re
import unittest
from unittest.mock import patch

from kge_v5.proof.adaptive_verification import supported_kinds
from kge_v5.sources.evidence import SnapshotReader
from kge_v5.graph.query import GraphQuery
from kge_v5.sources.registry import RegistryError
from test_adaptive_planning import action
from test_adaptive_verification import candidate
import test_adaptive_v1r as v1r
import test_supervised_exchange as supervised


def fixture_claims(feedback, reference_shapes):
    """Interpret the synthetic test grammar from the current role's read results."""
    declarations = []
    for item in feedback:
        evidence = item["result"]
        text = re.sub(r"//[^\n]*|/\*[\s\S]*?\*/", "", evidence["text"])
        namespace = re.search(r"\bpackage ([\w.]+);", text)[1]
        declarations.extend((namespace, kind, name, version, body, evidence)
                            for kind, name, version, body in re.findall(
                                r"\b(service|message) (\w+)(?: version (\w+))?\s*\{([^{}]*)\}", text))
    count = Counter((space, kind, name) for space, kind, name, *_ in declarations)
    schemas = {(space, name): (version, evidence) for space, kind, name, version, _, evidence in declarations
               if kind == "message" and count[space, kind, name] == 1}
    claims, gaps = [], set()
    for space, kind, name, version, body, evidence in declarations:
        if count[space, kind, name] != 1:
            continue
        if version:
            gaps.add((name, version))
            continue
        attrs = {"namespace": space, "name": name, "version": ""}
        claims.append(candidate("interface" if kind == "service" else "schema", attrs, evidence))
        if kind != "service":
            continue
        for operation, request, response in re.findall(r"\brpc (\w+)\((\w+)\) returns \((\w+)\);", body):
            if (space, request) not in schemas or (space, response) not in schemas:
                continue
            request_version, request_evidence = schemas[space, request]
            response_version, response_evidence = schemas[space, response]
            if request_version or response_version:
                gaps.add((name + "." + operation, request_version or response_version))
                continue
            operation_attrs = {**attrs, "operation": operation}
            for slot, schema in (("request", request), ("response", response)):
                values = {"name": schema, "version": ""}
                form, = reference_shapes[slot]
                operation_attrs[slot] = {key: values[key] for key in form["keys"]}
            claims.append(candidate("operation", operation_attrs, evidence, request_evidence, response_evidence,
                                    anchor=evidence))
    return claims, gaps


class AdaptiveRoleContractTests(unittest.TestCase):
    def case(self, *, explicit_versions=False):
        case = supervised.SupervisedGuidedTests()
        self.addCleanup(case.doCleanups)
        if explicit_versions:
            prepare = case.prepare

            def prepare_versioned(scenario):
                prepare(scenario)
                for filename, old, new in (
                    ("catalog.proto", "service Inventory {", "service Inventory version v2 {"),
                    ("types.proto", "message StockResult {", "message StockResult version v3 {"),
                ):
                    path = case.source / filename
                    path.write_text(path.read_text().replace(old, new), encoding="ascii", newline="\n")
                    v1r.git(case.source, "add", filename)
                case.pin("Use explicit semantic versions in the synthetic role control")

            case.prepare = prepare_versioned
        case.start()
        return case

    def exchange(self, case, packet, role):
        request = packet["supervisedRequest"]
        self.assertEqual(request["role"], role)
        self.assertEqual(request["feedback"], [])
        if role == "adaptive-verifier":
            self.assertNotIn("candidates", request["planFields"])
            self.assertNotIn("objective", request["requirement"])
        instructions = request["instructions"]
        self.assertIn("attributes.version", instructions)
        self.assertIn("request.version and response.version", instructions)
        self.assertIn("syntax or dialect markers do not declare contract versions", instructions)
        self.assertIn("empty string only when there is no declared semantic version", instructions)
        self.assertIn("explicit versions unsupported by the applicable proof as gaps", instructions)
        self.assertNotIn("proto3", instructions)
        self.assertIn("Local references inherit the operation namespace", instructions)
        forms = request["semanticKinds"]["operation"]["references"]
        self.assertEqual(set(forms), {"request", "response"})
        for options in forms.values():
            option, = options
            self.assertEqual(option["keys"], ["name", "version"])
            self.assertEqual(option["namespaceFrom"], "operation")
        received = case.run_step(case.response(packet, actions=[
            action("read", path=path) for path in request["requirement"]["samplePaths"]]))
        request = received["supervisedRequest"]
        self.assertEqual(request["instructions"], instructions)
        self.assertTrue(all('syntax = "proto3"' in item["result"]["text"] for item in request["feedback"]))
        field = "witnesses" if role == "adaptive-verifier" else "candidates"
        self.assertEqual(request["semanticKinds"]["operation"]["references"], forms)
        claims, gaps = fixture_claims(request["feedback"], forms)
        plan = {"requirementId": request["requirement"]["requirementId"], "status": "SUBMIT",
                "actions": [], field: claims}
        return case.run_step({"exchange": received["exchange"], "plan": plan}), gaps

    def governed_graph(self, case, staged):
        self.assertEqual(staged["state"], "AWAITING_APPROVAL")
        self.assertEqual(staged["supervisedUsage"]["session"]["attempts"], 4)
        proposal = case.store.review(staged["proposalId"], **case.auth)
        with self.assertRaisesRegex(RegistryError, "APPROVAL_REQUIRED"):
            case.store.publish(proposal["id"], actor="publisher", policy=case.policy)
        case.store.approve(proposal["id"], proposal["digest"], actor="reviewer", policy=case.policy)
        case.store.publish(proposal["id"], actor="publisher", policy=case.policy)
        return case.store.published(actor="reader", policy=case.policy)

    def test_unversioned_declarations_and_references_publish_from_both_role_packets(self):
        case = self.case()
        verifier, generation_gaps = self.exchange(case, case.run_step(), "adaptive-planner")
        staged, verification_gaps = self.exchange(case, verifier, "adaptive-verifier")
        self.assertEqual((generation_gaps, verification_gaps), (set(), set()))
        with patch.object(SnapshotReader, "read", side_effect=AssertionError("graph query read source")) as read:
            graph = self.governed_graph(case, staged)
            self.assertEqual(v1r.observed_knowledge(graph), v1r.EXPECTED["protobuf"])
            query = GraphQuery(graph, allowed=lambda *_: True)
            self.assertEqual([row["name"] for row in query.discover("Inventory", kind="InterfaceContract")["items"]],
                             ["Inventory"])
            read.assert_not_called()

    def test_explicit_versions_remain_gaps_where_native_proof_cannot_support_them(self):
        case = self.case(explicit_versions=True)
        verifier, generation_gaps = self.exchange(case, case.run_step(), "adaptive-planner")
        staged, verification_gaps = self.exchange(case, verifier, "adaptive-verifier")
        gaps = {("Inventory", "v2"), ("StockResult", "v3"), ("Health.Check", "v3")}
        self.assertEqual((generation_gaps, verification_gaps), (gaps, gaps))
        graph = self.governed_graph(case, staged)
        self.assertEqual(v1r.observed_knowledge(graph), {("interface", "Health"), ("schema", "StockRequest")})

    def test_older_waiting_request_restarts_with_its_original_contract(self):
        case = self.case()

        def previous_kinds(*args, **kwargs):
            kinds = supported_kinds(*args, **kwargs)
            kinds["operation"].pop("references")
            return kinds

        with (patch("kge_v5.acquisition.adaptive.supported_kinds", new=previous_kinds),
              patch("kge_v5.acquisition.adaptive._SCHEMA_REFERENCE_GUIDANCE", "")):
            original = case.run_step()
        case.reopen()
        self.assertEqual(case.run_step(), original)
        following = case.run_step(case.reads(original))
        self.assertIn("references", following["supervisedRequest"]["semanticKinds"]["operation"])
        self.assertEqual(following["supervisedUsage"]["session"]["attempts"], 2)
