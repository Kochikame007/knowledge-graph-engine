"""Offline controls for BENCH-02R comparison and historical scorer behavior."""
import copy
import hashlib
import runpy
from types import SimpleNamespace
import unittest

from compare import compare, load
from replay_archive import ARCHIVE
from kge_v5.compiler import compile_graph
from kge_v5.semantic import asset_id
from kge_v5.source import snapshot_identity


REPO, OTHER = "repo:fixture", "repo:other"
ENTERPRISE, PIN = "enterprise:fixture", "1" * 40
ATTRS = {"namespace": "fixture", "name": "Service", "version": ""}
CONTRACT = asset_id("interface", REPO, ATTRS)
OP = asset_id("operation", REPO, {**ATTRS, "operation": "Get"})
SCHEMA = asset_id("schema", REPO, {**ATTRS, "name": "Request"})
OTHER_SCHEMA = asset_id("schema", OTHER, {**ATTRS, "name": "Request"})
REF = asset_id("reference", REPO, {**ATTRS, "operation": "Get", "protocol": "rpc", "serviceKey": "service"})
SYMBOL, CALLER, INVOCATION = "symbol:handler", "symbol:caller", "invocation:one"
PIPELINE, JOB, ARTIFACT = "pipeline:main", "job:build", "artifact:binary"
PATH = "fixture.txt"
TEXT = "some source\n"
DIGEST = hashlib.sha256(TEXT.strip().encode()).hexdigest()


def source_scope(repo):
    return {"enterpriseId": ENTERPRISE, "repositoryId": repo, "commit": PIN}


def proof(repo):
    snapshot = snapshot_identity(SimpleNamespace(enterprise=ENTERPRISE, repository_id=repo, commit=PIN))
    return {"id": f"ev:{repo}", "repositoryId": repo, "snapshotId": snapshot, "path": PATH,
            "startLine": 1, "endLine": 1, "contentDigest": DIGEST, "kind": "SOURCE_CODE"}


def node(identity, kind, owner=None, props=None, *, repo=REPO, typed=False):
    result = {"id": identity, "kind": kind, "name": (props or {}).get("name", identity),
              "properties": props or {}}
    if owner:
        result.update(ownerId=owner, contributionId=repo, evidenceIds=[proof(repo)["id"]])
    if typed:
        result["semanticSchema"] = 2
    return result


def edge(label, kind, source, target, *, site=None, typed=False, declared=False):
    result = {"id": f"edge:{label}", "type": kind, "from": source, "to": target,
              "contributionId": REPO, "evidenceIds": [proof(REPO)["id"]]}
    if site:
        result["callSite"] = site
    if typed:
        result["semanticSchema"] = 2
    if declared:
        result["properties"] = {"claimClass": "declared"}
    return result


def reference(label, kind, source, target, *, site=None, repo=REPO):
    canonical = {"type": kind, "from": source, "to": target}
    if site:
        canonical["callSite"] = site
    return {"id": label, "kind": "semantic", "canonical": canonical,
            "evidence": [{"repositoryId": repo, "path": PATH, "startLine": 1, "endLine": 1, "sha256": DIGEST}]}


def fixture():
    concepts = [
        node(REPO, "Repository"), node(OTHER, "Repository"),
        node(CONTRACT, "InterfaceContract", REPO, ATTRS, typed=True),
        node(OP, "InterfaceOperation", CONTRACT, {**ATTRS, "operation": "Get"}, typed=True),
        node(SCHEMA, "DataContract", REPO, {**ATTRS, "name": "Request"}, typed=True),
        node(OTHER_SCHEMA, "DataContract", OTHER, {**ATTRS, "name": "Request"}, repo=OTHER, typed=True),
        node(REF, "ExternalReference", REPO,
             {**ATTRS, "operation": "Get", "protocol": "rpc", "serviceKey": "service"}, typed=True),
        node(SYMBOL, "CodeSymbol", REPO, {"symbol": "Handler"}),
        node(CALLER, "CodeSymbol", REPO, {"symbol": "Caller"}),
        node(INVOCATION, "Invocation", CALLER, {"protocol": "rpc"}, typed=True),
        node(PIPELINE, "Pipeline", REPO), node(JOB, "PipelineJob", REPO), node(ARTIFACT, "Artifact", REPO),
    ]
    edges = [
        edge("declares", "DECLARES_OPERATION", CONTRACT, OP, typed=True),
        edge("request", "REQUEST_SCHEMA", OP, SCHEMA, typed=True),
        edge("implements", "IMPLEMENTS_OPERATION", SYMBOL, OP, typed=True),
        edge("site", "HAS_INVOCATION", CALLER, INVOCATION, typed=True),
        edge("invoke", "INVOKES", INVOCATION, REF, site=INVOCATION, typed=True),
        edge("calls", "CALLS", CALLER, SYMBOL, site="fixture.txt:1"),
        edge("delivery", "DELIVERED_BY", REPO, PIPELINE, declared=True),
        edge("production", "PRODUCES", JOB, ARTIFACT, declared=True),
    ]
    binding = {"id": "binding:one", "referenceId": REF, "targetId": OP,
               "approvalId": "approval:provider", "evidenceIds": [proof(REPO)["id"]]}
    graph = compile_graph({"ontologyVersion": "1.2", "concepts": {row["id"]: row for row in concepts},
                           "assertions": {row["id"]: row for row in edges}, "bindings": {binding["id"]: binding},
                           "evidence": {proof(repo)["id"]: proof(repo) for repo in (REPO, OTHER)}})
    expected = [
        reference("service declaration", "InterfaceContract", REPO, CONTRACT),
        reference("get declaration", "InterfaceOperation", CONTRACT, OP),
        reference("request declaration", "DataContract", REPO, SCHEMA),
        reference("other request declaration", "DataContract", OTHER, OTHER_SCHEMA, repo=OTHER),
        reference("declares get", "DECLARES_OPERATION", CONTRACT, OP),
        reference("get request", "REQUEST_SCHEMA", OP, SCHEMA),
        reference("handler registration", "IMPLEMENTS_OPERATION", SYMBOL, OP),
        reference("consumer invocation", "INVOKES", INVOCATION, OP, site=INVOCATION),
        reference("local call", "CALLS", CALLER, SYMBOL, site="fixture.txt:1"),
        reference("declared delivery", "DELIVERED_BY", REPO, PIPELINE),
        reference("declared output", "PRODUCES", JOB, ARTIFACT),
    ]
    return graph, {"semanticReferenceVersion": 1, "sourceScopes": [source_scope(REPO), source_scope(OTHER)],
                   "completeRelations": sorted({row["canonical"]["type"] for row in expected}),
                   "assertions": expected}


class ComparatorTests(unittest.TestCase):
    def setUp(self):
        self.graph, self.reference = fixture()

    def families(self, **options):
        return compare(self.graph, self.reference, **options)["families"]

    def use_whole_file(self):
        for citation in self.graph["evidence"].values():
            citation.update(startLine=None, endLine=None, contentDigest=hashlib.sha256(TEXT.encode()).hexdigest())

    def test_explicit_semantics_match_with_snapshot_qualified_proof(self):
        result = self.families(blob=lambda repo, commit, path: TEXT)
        for family, count in (("contract", 1), ("operation", 1), ("schema", 2), ("association", 2),
                              ("implementation", 1), ("call", 2), ("deployment", 2)):
            with self.subTest(family=family):
                scores = result[family]
                self.assertEqual((scores["referenceDenominator"], scores["predictionDenominator"]), (count, count))
                self.assertEqual((scores["precision"], scores["recall"]), (1, 1))
        evidence = result["call"]["matched"][0]["prediction"]["evidence"][0]
        self.assertEqual(evidence["snapshotId"], proof(REPO)["snapshotId"])
        self.assertEqual(evidence["integrity"], "verified_digest")
        self.assertEqual(result["call"]["matched"][0]["proofModes"], ["exact_anchor"])

    def test_missing_and_distinct_same_name_owners(self):
        del self.graph["concepts"][SCHEMA]
        schema = self.families()["schema"]
        self.assertEqual([row["id"] for row in schema["missing"]], ["request declaration"])
        self.assertEqual(schema["matched"][0]["prediction"]["id"], OTHER_SCHEMA)
        self.assertEqual(schema["recall"], 0.5)

    def test_incorrect_implementation_and_reversed_call(self):
        self.graph["assertions"]["edge:implements"]["from"] = CALLER
        self.graph["assertions"]["edge:calls"].update({"from": SYMBOL, "to": CALLER})
        result = self.families()
        self.assertEqual([row["id"] for row in result["implementation"]["missing"]], ["handler registration"])
        self.assertEqual([row["id"] for row in result["implementation"]["incorrect"]], ["edge:implements"])
        self.assertEqual(result["call"]["recall"], 0.5)
        self.assertEqual(result["call"]["precision"], 0.5)
        self.assertEqual(result["call"]["incorrect"][0]["id"], "edge:calls")

    def test_unrelated_call_site_is_incorrect_in_closed_scope(self):
        self.graph["assertions"]["edge:calls"]["callSite"] = "fixture.txt:2"
        calls = self.families()["call"]
        self.assertEqual(calls["missing"][0]["id"], "local call")
        self.assertEqual(calls["incorrect"][0]["id"], "edge:calls")

    def test_binding_identity_and_ambiguous_bindings(self):
        binding = self.graph["bindings"]["binding:one"]
        self.graph["bindings"]["binding:duplicate"] = dict(binding, id="binding:duplicate")
        result = self.families()["call"]
        self.assertIn("ambiguous", result["unresolved"][0]["reason"])
        del self.graph["bindings"]["binding:duplicate"]
        binding["targetId"] = SCHEMA
        self.assertIn("invalid approved", self.families()["call"]["unresolved"][0]["reason"])

    def test_duplicate_claims_missing_stale_and_corrupt_proof(self):
        claims = self.graph["assertions"]
        claims["edge:duplicate"] = dict(claims["edge:request"], id="edge:duplicate")
        result = self.families()
        self.assertIn("duplicate", result["association"]["unresolved"][0]["reason"])
        cases = (("missing", {}), ("stale", {proof(REPO)["id"]: dict(proof(REPO), snapshotId="snap:stale")}),
                 ("incorrect digest", {proof(REPO)["id"]: dict(proof(REPO), contentDigest="2" * 64)}))
        for label, records in cases:
            with self.subTest(label=label):
                self.graph["evidence"] = records
                contract = self.families(blob=lambda *args: TEXT)["contract"]
                self.assertEqual(contract["matched"], [])
                self.assertEqual(contract["referenceDenominator"], 1)
                self.assertEqual(contract["recall"], 0)
                self.assertEqual(len(contract["unresolved"]), 1)

    def test_declared_delivery_needs_proof_and_unsupported_is_visible(self):
        self.graph["assertions"]["edge:delivery"]["evidenceIds"] = []
        self.graph["assertions"]["edge:production"]["properties"] = {}
        self.reference["assertions"].append({"id": "runtime rollout", "kind": "deployment"})
        report = self.families()["deployment"]
        self.assertEqual(report["matched"], [])
        self.assertEqual(report["predictionDenominator"], 0)
        self.assertEqual(len(report["unresolved"]), 1)
        self.assertEqual({row["id"] for row in report["unscored"]}, {"edge:production", "runtime rollout"})

    def test_open_scope_keeps_outside_predictions_unscored(self):
        self.reference["completeRelations"] = []
        self.reference["assertions"].pop(3)
        report = self.families()["schema"]
        self.assertEqual(report["unscored"][0]["id"], OTHER_SCHEMA)
        self.assertEqual(report["predictionDenominator"], 0)
        self.assertIsNone(report["precision"])

    def test_duplicate_reference_does_not_inflate_recall_denominator(self):
        repeated = copy.deepcopy(self.reference["assertions"][0])
        repeated["id"] = "duplicate service"
        self.reference["assertions"].append(repeated)
        report = self.families()["contract"]
        self.assertEqual(report["referenceDenominator"], 0)
        self.assertEqual(len(report["unresolved"][0]["references"]), 2)
        self.assertIsNone(report["recall"])

    def test_reference_missing_proof_does_not_create_false_hit_or_false_positive(self):
        self.reference["assertions"][0]["evidence"] = []
        report = self.families()["contract"]
        self.assertEqual((report["referenceDenominator"], report["predictionDenominator"]), (0, 0))
        self.assertEqual((report["matched"], report["incorrect"]), ([], []))
        self.assertEqual(report["unscored"][0]["side"], "reference")
        self.assertEqual(report["unresolved"][0]["predictions"][0]["id"], CONTRACT)

    def test_contradicted_reference_proof_is_excluded_with_or_without_a_prediction(self):
        for change, integrity in (({"sha256": "9" * 64}, "digest_mismatch"),
                                  ({"startLine": 2, "endLine": 2}, "out_of_range")):
            for predicted in (False, True):
                with self.subTest(integrity=integrity, predicted=predicted):
                    graph, reference = fixture()
                    reference["assertions"][0]["evidence"][0].update(change)
                    if not predicted:
                        del graph["concepts"][CONTRACT]
                    report = compare(graph, reference, blob=lambda *args: TEXT)["families"]["contract"]
                    self.assertEqual((report["referenceDenominator"], report["predictionDenominator"]), (0, 0))
                    self.assertEqual((report["matched"], report["missing"], report["incorrect"]), ([], [], []))
                    self.assertIsNone(report["recall"])
                    excluded, = report["unscored"]
                    self.assertEqual(excluded["side"], "reference")
                    self.assertEqual(excluded["evidence"][0]["integrity"], integrity)
                    self.assertEqual(len(report["unresolved"]), int(predicted))

    def test_valid_missing_reference_counts_with_or_without_a_blob_reader(self):
        del self.graph["concepts"][CONTRACT]
        for blob, integrity in ((None, "not_rehashed"), (lambda *args: TEXT, "verified_digest")):
            with self.subTest(integrity=integrity):
                report = self.families(blob=blob)["contract"]
                self.assertEqual((report["referenceDenominator"], report["recall"]), (1, 0.0))
                missing, = report["missing"]
                self.assertEqual(missing["id"], "service declaration")
                self.assertEqual(missing["evidence"][0]["integrity"], integrity)

    def test_broader_proof_requires_rehashing_both_spans(self):
        text = TEXT + "next line\n"
        self.graph["evidence"][proof(REPO)["id"]].update(
            endLine=2, contentDigest=hashlib.sha256(text.strip().encode()).hexdigest())
        unresolved = self.families()["contract"]
        self.assertEqual(len(unresolved["unresolved"]), 1)
        verified = self.families(blob=lambda *args: text)["contract"]
        self.assertEqual(len(verified["matched"]), 1)
        self.assertEqual(verified["matched"][0]["proofModes"], ["bounded_range_coverage"])
        self.reference["assertions"][0]["evidence"][0]["sha256"] = "3" * 64
        self.assertEqual(len(self.families(blob=lambda *args: text)["contract"]["unresolved"]), 1)

    def test_whole_file_coverage_is_rehashed_and_limited_to_pilot_predicates(self):
        response = edge("response", "RESPONSE_SCHEMA", OP, SCHEMA, typed=True)
        self.graph["assertions"][response["id"]] = response
        self.reference["assertions"].append(reference("get response", "RESPONSE_SCHEMA", OP, SCHEMA))
        self.reference["completeRelations"].append("RESPONSE_SCHEMA")
        self.use_whole_file()
        families = self.families(blob=lambda *args: TEXT)
        for family, count in (("contract", 1), ("operation", 1), ("schema", 2), ("association", 2)):
            self.assertEqual(len(families[family]["matched"]), count)
            self.assertTrue(all(row["proofModes"] == ["whole_file_coverage"] for row in families[family]["matched"]))
        self.assertEqual({row["prediction"]["graphType"] for row in families["association"]["matched"]},
                         {"REQUEST_SCHEMA", "RESPONSE_SCHEMA"})
        self.assertEqual(families["association"]["unresolved"][0]["predictions"][0]["graphType"], "DECLARES_OPERATION")
        for family, count in (("implementation", 1), ("call", 2), ("deployment", 2)):
            self.assertEqual(families[family]["matched"], [])
            self.assertEqual(len(families[family]["unresolved"]), count)
        for family in ("contract", "operation", "schema", "association"):
            unverified = self.families()[family]
            self.assertEqual(unverified["matched"], [])
            self.assertEqual(unverified["referenceDenominator"], families[family]["referenceDenominator"])
            self.assertEqual(len(unverified["unresolved"]), unverified["referenceDenominator"])

    def test_whole_file_coverage_cannot_cross_repository_snapshot_or_path(self):
        self.use_whole_file()
        original = self.graph["evidence"][proof(REPO)["id"]]
        for change in ({"path": "also-verified.txt"}, {"snapshotId": proof(OTHER)["snapshotId"]},
                       {"repositoryId": OTHER, "snapshotId": proof(OTHER)["snapshotId"]}):
            with self.subTest(change=change):
                self.graph["evidence"][original["id"]] = {**original, **change}
                report = self.families(blob=lambda *args: TEXT)["contract"]
                self.assertEqual((report["referenceDenominator"], report["recall"]), (1, 0))
                self.assertEqual(len(report["unresolved"]), 1)
                self.assertFalse(report["matched"])
        self.graph["evidence"][original["id"]] = original
        # Both records remain independently rehashable, but the reference uses the peer repository.
        self.reference["assertions"][0]["evidence"][0]["repositoryId"] = OTHER
        report = self.families(blob=lambda *args: TEXT)["contract"]
        self.assertEqual(len(report["unresolved"]), 1)
        self.assertFalse(report["matched"])

    def test_whole_file_coverage_needs_intact_digests_and_a_valid_line_anchor(self):
        self.use_whole_file()
        citation = self.graph["evidence"][proof(REPO)["id"]]
        content_digest = citation["contentDigest"]
        citation["contentDigest"] = "9" * 64
        report = self.families(blob=lambda *args: TEXT)["contract"]
        self.assertEqual((report["referenceDenominator"], len(report["unresolved"])), (1, 1))
        self.assertFalse(report["matched"])
        self.assertEqual(report["unresolved"][0]["predictions"][0]["evidence"][0]["integrity"], "digest_mismatch")
        citation["contentDigest"] = content_digest

        anchor = self.reference["assertions"][0]["evidence"][0]
        original = anchor.copy()
        for change in ({"sha256": "9" * 64}, {"startLine": 0}, {"endLine": None}, {"endLine": 2}):
            with self.subTest(change=change):
                anchor.update({**original, **change})
                report = self.families(blob=lambda *args: TEXT)["contract"]
                self.assertEqual((report["referenceDenominator"], report["predictionDenominator"]), (0, 0))
                self.assertFalse(report["matched"])
                self.assertEqual(len(report["unresolved"]), 1)
                self.assertEqual(report["unscored"][0]["side"], "reference")

    def test_whole_file_coverage_does_not_validate_wrong_relation_direction_or_detached_proof(self):
        self.use_whole_file()
        target = self.graph["assertions"]["edge:request"]
        for changes in ({"type": "RESPONSE_SCHEMA"}, {"from": SCHEMA, "to": OP}, {"evidenceIds": []}):
            with self.subTest(changes=changes):
                self.graph["assertions"]["edge:request"] = {**target, **changes}
                report = self.families(blob=lambda *args: TEXT)["association"]
                self.assertFalse(report["matched"])
                self.assertEqual(report["referenceDenominator"], 2)

    def test_exact_whole_file_anchor_keeps_existing_unrehashed_behavior(self):
        self.use_whole_file()
        anchor = self.reference["assertions"][0]["evidence"][0]
        anchor.update(startLine=None, endLine=None, sha256=hashlib.sha256(TEXT.encode()).hexdigest())
        matched, = self.families()["contract"]["matched"]
        self.assertEqual(matched["proofModes"], ["exact_anchor"])

    def test_proof_modes_prefer_exact_and_require_every_anchor(self):
        text = TEXT + "second line\n"
        citation = self.graph["evidence"][proof(REPO)["id"]]
        exact = {**citation, "id": "ev:exact"}
        self.graph["evidence"][exact["id"]] = exact
        self.graph["concepts"][CONTRACT]["evidenceIds"].append(exact["id"])
        citation.update(startLine=None, endLine=None, contentDigest=hashlib.sha256(text.encode()).hexdigest())
        anchors = self.reference["assertions"][0]["evidence"]
        anchors.append({**anchors[0], "startLine": 2, "endLine": 2,
                        "sha256": hashlib.sha256(b"second line").hexdigest()})
        report = self.families(blob=lambda *args: text)["contract"]
        self.assertEqual(report["matched"][0]["proofModes"], ["exact_anchor", "whole_file_coverage"])
        anchors[-1]["path"] = "also-verified.txt"
        report = self.families(blob=lambda *args: text)["contract"]
        self.assertFalse(report["matched"])
        self.assertEqual((report["referenceDenominator"], len(report["unresolved"])), (1, 1))

    def test_archived_invisible_schema_gets_comparable_match(self):
        folder = ARCHIVE / "deterministic"
        reference_inventory = load(ARCHIVE / "reference-graph.json")
        graph, result, contribution = (load(folder / name) for name in
                                       ("published-graph.json", "result.json", "contribution.json"))
        historic = runpy.run_path(str(ARCHIVE / "score.py"))["score"]
        # Only semantic key construction is observed here; parity is replayed with real pinned blobs.
        before = historic(graph, result, contribution, reference_inventory, lambda _: "")
        document = next(row for row in reference_inventory["assertions"] if
                        row["kind"] == "schema" and row["subject"] == "hipstershop.ChargeRequest")
        source = document["evidence"][-1]
        repo = result["repo"]
        scope = snapshot_identity(SimpleNamespace(enterprise=result["publication"]["enterpriseId"],
                                                  repository_id=repo, commit=reference_inventory["sourcePin"]))
        schema_props = {"namespace": "hipstershop", "name": "ChargeRequest", "version": ""}
        identity = asset_id("schema", repo, schema_props)
        altered = copy.deepcopy(graph)
        altered["evidence"]["ev:probe"] = {"id": "ev:probe", "repositoryId": repo, "snapshotId": scope,
                                           "contentDigest": source["sha256"], **source}
        altered["concepts"][identity] = {**node(identity, "DataContract", repo, schema_props, repo=repo, typed=True),
                                          "evidenceIds": ["ev:probe"]}
        after = historic(altered, result, contribution, reference_inventory, lambda _: "")
        self.assertEqual(after["graph"]["conceptKinds"]["DataContract"], 1)
        self.assertEqual(before["layers"]["L4"]["correct"], after["layers"]["L4"]["correct"])
        scores = compare(altered, reference_inventory, archive_result=result)["families"]["schema"]
        self.assertEqual([row["reference"]["id"] for row in scores["matched"]], [document["id"]])
        self.assertEqual(scores["referenceDenominator"], 32)


if __name__ == "__main__":
    unittest.main()
