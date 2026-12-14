"""Contract tests using independent declarations in pinned synthetic source."""

from copy import deepcopy
from dataclasses import replace
import unittest

from kge_v5.graph.compiler import compile_graph
from kge_v5.sources.evidence import EvidenceRegistry, Locator, SnapshotReader
from kge_v5.acquisition.extraction import extract_snapshot
from kge_v5.acquisition.mechanism_catalog import MECHANISMS
from kge_v5.acquisition.mechanisms import Adapter, CorrelationResult, Correlator, MechanismRegistry
from kge_v5.acquisition.observations import ObservationBatch, producer
from kge_v5.graph.reconcile import prepare_contribution, reconcile
from kge_v5.sources.registry import RegistryError, _digest, _load
from kge_v5.proof.verification import VerificationLedger
from test_source import ENTERPRISE, REPO, SourceFixture, git


def fixture_callables(path, text):
    prefix = "fn " if path.suffix == ".alpha" else "routine "
    return [{"kind": "source.callable", "subject": line[len(prefix):].split("(", 1)[0],
             "attributes": {"arity": 1}, "sourceSpans": [[number, number]]}
            for number, line in enumerate(text.splitlines(), 1) if line.startswith(prefix)]


def fixture_adapter(identity, strategy="DETERMINISTIC", parse=fixture_callables):
    return Adapter(identity, "1", lambda path: path.suffix in {".alpha", ".beta"}, parse, strategy=strategy)


class ObservationTests(SourceFixture, unittest.TestCase):
    def add_fixture(self):
        (self.root / "one.alpha").write_text("fn resolve(item)\nfn resolve(other)\n", encoding="utf-8")
        (self.root / "two.beta").write_text("routine resolve(value)\n", encoding="utf-8")
        git(self.root, "add", "one.alpha", "two.beta")
        git(self.root, "commit", "--quiet", "-m", "Add neutral fixture declarations")
        self.commit = git(self.root, "rev-parse", "HEAD")
        self.scope = self.approve(self.commit)
        return self.reader()

    def reader(self):
        return SnapshotReader(self.known, self.scope, self.binding, actor="operator", policy=self.policy)

    def test_neutral_occurrences_equivalence_provenance_and_batch_independence(self):
        reader = self.add_fixture()
        adapters = (fixture_adapter("fixture-native"), fixture_adapter("fixture-source", "GENERIC_SOURCE"),
                    fixture_adapter("fixture-pattern", "DECLARATIVE_PATTERN"))
        registration = MechanismRegistry((*adapters, *MECHANISMS.declarations), MECHANISMS.correlators)
        result = extract_snapshot(reader, mechanisms=registration)
        report = result["acquisitionObservations"]
        records = {key: item for key, item in report["records"].items() if item["kind"] == "source.callable"}
        expected = {("one.alpha", 1), ("one.alpha", 2), ("two.beta", 1)}
        observed = {(report["evidence"][item["anchorEvidenceId"]]["path"],
                     report["evidence"][item["anchorEvidenceId"]]["startLine"]) for item in records.values()}
        self.assertEqual(observed, expected)
        self.assertEqual(set(records), {"observation:" + _digest((1, reader.snapshot_id, "source.callable",
                                                                 "resolve", (path, line, line), 0))
                                        for path, line in expected})
        for item in records.values():
            self.assertEqual(item["attributes"], {"arity": 1})
            self.assertEqual({row["strategy"] for row in item["producers"]},
                             {"DETERMINISTIC", "GENERIC_SOURCE", "DECLARATIVE_PATTERN"})
        legacy_apis = {key for key, item in report["records"].items() if item["kind"] == "api.operation"}
        self.assertTrue(legacy_apis)
        self.assertFalse(legacy_apis & records.keys())
        for source in ("one.alpha", "two.beta"):
            result_subset = extract_snapshot(reader, mechanisms=registration, paths=[source])
            self.assertEqual(set(result_subset["acquisitionObservations"]["records"]),
                             {key for key, item in records.items()
                              if report["evidence"][item["anchorEvidenceId"]]["path"] == source})
        self.assertFalse(report["evidence"].keys() & result["evidence"].keys())
        self.assertFalse(any(item["kind"].startswith("source.") for item in result["candidates"]))

    def test_unresolved_records_bind_prerequisites_and_remain_outside_canonical_evidence(self):
        reader = self.add_fixture()
        adapter = fixture_adapter("fixture-native")

        def normalize(facts, _):
            position = next(index for index, item in enumerate(facts) if item["kind"] == "source.callable")
            original = facts[position]
            return CorrelationResult(({**original, "kind": "source.invocation",
                                       "attributes": {"syntheticForm": "call-site"}},), processed=(position,))

        normalizer = Correlator("fixture-normalize", "1", 1, normalize, ("extension",),
                                consumes=("source.callable",), produces=("source.invocation",))
        blocked = Correlator("fixture-await", "1", 2, lambda *_: self.fail("missing input was ignored"),
                             ("extension",), requires=(normalizer.id,), consumes=("source.invocation",),
                             inputs=("source.invocation", "source.fragment"))
        registration = MechanismRegistry((adapter,), (blocked, normalizer))
        ledger = VerificationLedger(self.workspace / "verification", ENTERPRISE)
        result = extract_snapshot(reader, mechanisms=registration, ledger=ledger)
        acquisition = result["acquisitionObservations"]
        identity, record = next((key, item) for key, item in acquisition["records"].items()
                                if item["kind"] == "source.invocation")
        self.assertTrue(identity.startswith("observation:"))
        self.assertEqual(record["state"], "UNRESOLVED")
        self.assertEqual(record["gaps"], [{"reason": "MISSING_PREREQUISITE", "mechanismId": blocked.id,
                                           "missingKinds": ["source.fragment"], "missingMechanisms": []}])
        self.assertEqual(acquisition["scope"]["snapshotId"], reader.snapshot_id)
        self.assertEqual(acquisition["scope"]["registryRevision"], self.scope.registry_revision)
        proof = acquisition["evidence"][record["anchorEvidenceId"]]
        self.assertTrue(EvidenceRegistry().verify(reader, proof))
        contribution = prepare_contribution(REPO, None, result, ledger=ledger, repository_scope=True)
        graph = compile_graph(reconcile(_load(self.known, ENTERPRISE), {REPO: contribution}, ledger=ledger))
        self.assertEqual(graph["evidence"], {})
        self.assertNotIn("acquisitionObservations", graph)
        self.assertEqual(contribution["acquisitionObservations"]["records"][identity], record)
        modified = deepcopy(result)
        modified["acquisitionObservations"]["records"][identity]["state"] = "OBSERVED"
        with self.assertRaisesRegex(RegistryError, "VERIFICATION_MISMATCH"):
            prepare_contribution(REPO, None, modified, ledger=ledger)

        def forge(facts, _):
            return CorrelationResult(({"kind": "api.operation", "method": "GET", "path": "/made-up",
                                       "evidenceIds": facts[0]["evidenceIds"]},), processed=(0,))

        unsafe = replace(normalizer, correlate=forge, produces=("api.operation",))
        with self.assertRaisesRegex(RegistryError, "UNSUPPORTED_OBSERVATION_INTERPRETATION"):
            extract_snapshot(reader, mechanisms=MechanismRegistry((adapter,), (unsafe,)))

    def test_conflicts_malformed_payload_and_foreign_snapshot_fail_closed(self):
        before = self.reader()
        historical = EvidenceRegistry().record(before, Locator("python/main.py", 1, 1))
        reader = self.add_fixture()

        def disagree(path, text):
            return [{**fact, "attributes": {"arity": 2}} for fact in fixture_callables(path, text)]

        registration = MechanismRegistry((fixture_adapter("fixture-native"),
                                          fixture_adapter("fixture-other", "GENERIC_SOURCE", disagree)))
        result = extract_snapshot(reader, mechanisms=registration)
        self.assertEqual(result["candidates"], [])
        records = result["acquisitionObservations"]["records"]
        self.assertEqual(len(records), 3)
        for item in records.values():
            self.assertEqual(item["state"], "CONFLICTING")
            self.assertEqual(item["attributes"], {})
            self.assertEqual(item["attributeDigests"], sorted(_digest({"arity": arity}) for arity in (1, 2)))
        fragment = {"kind": "source.callable", "subject": "resolve", "attributes": {},
                    "evidenceIds": [historical["id"]]}
        with self.assertRaisesRegex(RegistryError, "INVALID_OBSERVATION_EVIDENCE"):
            ObservationBatch(self.scope, reader.snapshot_id).add(fragment, {historical["id"]: historical}, ())

        for update, expected in (
            ({"kind": "source.unknown"}, "INVALID_OBSERVATION"),
            ({"attributes": {"large": "x" * 3072}}, "OBSERVATION_BUDGET_EXCEEDED"),
            ({"evidenceIds": [historical["id"]]}, "INVALID_OBSERVATION"),
            ({"sourceSpans": [[0, 1]]}, "INVALID_LOCATOR"),
            ({"subject": None}, "INVALID_OBSERVATION"),
            ({"attributes": {"secret": "not allowed"}}, "SENSITIVE_INTAKE"),
        ):
            with self.subTest(expected=expected, keys=update.keys()):
                adapter = fixture_adapter("fixture-invalid", parse=lambda path, text: [
                    {**fact, **update} for fact in fixture_callables(path, text)])
                with self.assertRaisesRegex(RegistryError, expected):
                    extract_snapshot(reader, mechanisms=MechanismRegistry((adapter,)))

    def test_observation_collection_reports_omitted_records_at_its_bound(self):
        reader = self.reader()
        record = EvidenceRegistry().record(reader, Locator("python/main.py", 1, 1))
        batch = ObservationBatch(self.scope, reader.snapshot_id)
        origin = producer("fixture-test", "1", "GENERIC_SOURCE")
        for occurrence in range(260):
            batch.add({"kind": "source.invocation", "subject": "same-line", "attributes": {},
                       "evidenceIds": [record["id"]], "occurrence": occurrence}, {record["id"]: record}, [origin])
        captured = batch.export()
        self.assertEqual(len(captured["records"]), 256)
        self.assertEqual(captured["omittedRecords"], 4)
