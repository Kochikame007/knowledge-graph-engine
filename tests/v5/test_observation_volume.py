"""Qualification for observation processing independent of retained audit records."""

import unittest

from kge_v5.sources.evidence import SnapshotReader
from kge_v5.acquisition.extraction import extract_snapshot
from kge_v5.acquisition.mechanisms import Adapter, CorrelationBudget, CorrelationResult, Correlator, MechanismRegistry
from test_source import SourceFixture, git


class ObservationVolumeTests(SourceFixture, unittest.TestCase):
    def run_volume(self, count, units, *, dependency=False):
        first = count // 2
        for name, entries in (("a.volume", range(first)), ("z.volume", range(first, count))):
            (self.root / name).write_text(" ".join(f"call{index}" for index in entries) + "\n", encoding="utf-8")
        git(self.root, "add", "a.volume", "z.volume")
        git(self.root, "commit", "--allow-empty", "-m", "Declare independent volume fixture")
        self.commit = git(self.root, "rev-parse", "HEAD")
        self.scope = self.approve(self.commit)
        reader = SnapshotReader(self.known, self.scope, self.binding, actor="operator", policy=self.policy)
        seen = []

        def parse(_, text):
            return [{"kind": "source.callable", "subject": label, "attributes": {},
                     "sourceSpans": [[1, 1]]} for label in text.split()]

        def correlate(inputs, _):
            seen.extend(item["subject"] for item in inputs)
            self.assertEqual(seen[0], "call0")
            self.assertEqual(seen[-1], f"call{count - 1}")
            self.assertEqual(len({row["anchorEvidenceId"] for row in inputs}), 2)
            outputs = ()
            if dependency:
                first_id = inputs[0]["anchorEvidenceId"]
                outputs = ({"kind": "source.invocation", "subject": f"{seen[0]}->{seen[-1]}",
                            "attributes": {}, "anchorEvidenceId": first_id,
                            "evidenceIds": [first_id, inputs[-1]["anchorEvidenceId"]]},)
            return CorrelationResult(candidates=outputs, processed=tuple(range(len(inputs))))

        def consume(inputs, evidence):
            index, pair = next((index, item) for index, item in enumerate(inputs)
                               if item["kind"] == "source.invocation")
            self.assertEqual(pair["subject"], f"call0->call{count - 1}")
            self.assertEqual({evidence[key]["path"] for key in pair["evidenceIds"]}, {"a.volume", "z.volume"})
            return CorrelationResult(processed=(index,))

        declaration = Adapter("volume-fixture", "1", lambda path: path.suffix == ".volume", parse)
        join = Correlator("volume-join", "1", 1, correlate, ("extension",), consumes=("source.callable",),
                          produces=("source.invocation",))
        successor = Correlator("volume-successor", "1", 2, consume, ("extension",), requires=(join.id,),
                               consumes=("source.invocation",), inputs=("source.invocation",))
        mechanisms = (join, successor) if dependency else (join,)
        return extract_snapshot(reader, mechanisms=MechanismRegistry((declaration,), mechanisms,
                                CorrelationBudget(units=units))), seen

    def test_audit_capacity_does_not_truncate_correlation(self):
        for count in (127, 256, 260, 1000):
            with self.subTest(count=count):
                result, seen = self.run_volume(count, 4000)
                outcome, = result["correlationCoverage"]["outcomes"]
                self.assertEqual(len(seen), count)
                self.assertEqual((outcome["status"], outcome["eligible"], outcome["processed"], outcome["unresolved"]),
                                 ("EXECUTED", count, count, 0))
                audit = result["acquisitionObservations"]
                self.assertEqual(len(audit["records"]), min(count, 256))
                self.assertEqual(audit["omittedRecords"], max(0, count - 256))

    def test_processing_and_working_set_budgets_defer_explicitly(self):
        for units, admitted in ((300, 300), (1100, 1000)):
            with self.subTest(units=units):
                result, seen = self.run_volume(1000, units)
                self.assertEqual(seen, [] if admitted < 1000 else [f"call{i}" for i in range(1000)])
                audit = result["acquisitionObservations"]
                processing = audit["processing"]
                self.assertEqual(processing["declarationEmissions"], 1000)
                self.assertEqual(processing["admittedDeclarations"], admitted)
                self.assertEqual(processing["deferredDeclarations"], 1000 - admitted)
                outcome, = result["correlationCoverage"]["outcomes"]
                self.assertEqual((outcome["status"], outcome["eligible"], outcome["processed"], outcome["unresolved"]),
                                 ("DEFERRED_BUDGET", admitted, 0, admitted))
                self.assertEqual(outcome["deferredBeforeCorrelation"], 1000 - admitted)
                if admitted < 1000:
                    self.assertEqual({row["path"] for row in processing["continuation"]}, {"a.volume", "z.volume"})

    def test_dependent_mechanism_receives_result_from_both_source_files(self):
        result, seen = self.run_volume(1000, 4000, dependency=True)
        first, second = result["correlationCoverage"]["outcomes"]
        self.assertEqual(len(seen), 1000)
        self.assertEqual((first["processed"], second["processed"]), (1000, 1))
        self.assertEqual(second["status"], "EXECUTED")
