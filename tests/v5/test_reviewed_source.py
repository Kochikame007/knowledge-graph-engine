"""Disposable controls for exact native source reads and Java authority."""

from dataclasses import replace
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from types import MappingProxyType
import unittest
from unittest.mock import patch

from kge_v5.acquisition.extraction import extract_snapshot
from kge_v5.proof.direct_http_admission import admit_spring_get_slots
from kge_v5.proof.verification import VerificationLedger
from kge_v5.sources import evidence, source
from kge_v5.sources.evidence import EvidenceRegistry, Locator, ReviewedInventory, SnapshotReader
from kge_v5.sources.registry import RegistryError, _load, approve_registry, setup
from kge_v5.sources.source import LocalBinding, SourceScope, discover_local_source
from test_direct_angular_http import SERVER
from test_source import git


class ReviewedSourceTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.enterprise, self.repo = "enterprise:reviewed", "repo:server"
        self.auth = {"actor": "operator", "policy": lambda *_: True}
        proposal = setup(self.workspace, {"enterpriseId": self.enterprise, "repositories": [
            {"id": self.repo, "name": "Catalog"}]}, **self.auth)
        approve_registry(self.workspace, proposal, proposal["digest"], actor="reviewer", policy=self.auth["policy"])

    def fixture(self, additional=None):
        checkout = self.root / "checkout"
        checkout.mkdir()
        files = {"CatalogController.java": SERVER.encode(), "outside.txt": b"OUTSIDE",
                 "guide.pdf": b"x" * (1024 * 1024 + 1), **(additional or {})}
        for name, data in files.items():
            (checkout / name).write_bytes(data)
        git(checkout, "init", "--quiet", "--object-format=sha1")
        git(checkout, "config", "core.autocrlf", "false")
        git(checkout, "config", "core.hooksPath", str(self.root / "disabled-hooks"))
        git(checkout, "config", "user.name", "Fixture")
        git(checkout, "config", "user.email", "fixture@example.invalid")
        git(checkout, "add", "--", ".")
        env = {**os.environ, "GIT_AUTHOR_DATE": "2025-01-01T00:00:00Z",
               "GIT_COMMITTER_DATE": "2025-01-01T00:00:00Z"}
        subprocess.run(["git", "-C", str(checkout), "-c", "commit.gpgsign=false", "commit", "--quiet",
                        "-m", "Fixture"], env=env, check=True)
        commit = git(checkout, "rev-parse", "HEAD")
        self.binding = LocalBinding(self.repo, checkout)
        revision = _load(self.workspace, self.enterprise)["revision"]
        self.scope = SourceScope(self.enterprise, revision, self.repo, commit, "reviewer")
        contents = {name: (git(checkout, "rev-parse", f"HEAD:{name}"), len(data)) for name, data in files.items()}
        java = {name for name in files if name.endswith(".java") and len(files[name]) <= 1024 * 1024}
        eligible = [data for data in files.values() if len(data) <= 1024 * 1024]
        return ReviewedInventory(MappingProxyType({name: contents[name] for name in java}),
                                 MappingProxyType({"guide.pdf": contents["guide.pdf"]}),
                                 frozenset(java), len(eligible), sum(map(len, eligible)))

    def reader(self, reviewed, protected_values=()):
        return SnapshotReader(self.workspace, self.scope, self.binding, reviewed=reviewed, max_entries=108,
                              protected_values=protected_values, **self.auth)

    def spring_slot(self, additional, *, protected_values=()):
        reviewed = self.fixture(additional)
        reader = self.reader(reviewed, protected_values)
        ledger = VerificationLedger(self.root / "ledger", self.enterprise)
        baseline = extract_snapshot(reader, ledger=ledger, paths=reviewed.content)
        return reader, baseline, admit_spring_get_slots(reader, baseline, ledger)

    def test_spring_structure_accepts_unrelated_redaction_and_keeps_citations_redacted(self):
        decoy = "fabricated-unrelated-value"
        support = f'package example;\nclass Support {{ String password = "{decoy}"; }}\n'
        controller = SERVER.replace('return "";', f'String password = "{decoy}"; return "";', 1)
        reader, baseline, proven = self.spring_slot({"Support.java": support.encode(),
                                                     "CatalogController.java": controller.encode()})
        detail, = [row for row in proven["candidates"] if row.get("springGetSlot")]
        self.assertEqual(detail["path"], "/units/{unit-id}")
        self.assertEqual(proven["evidence"], baseline["evidence"])
        for reference in detail["evidenceIds"]:
            cited = EvidenceRegistry().read_verified(reader, proven["evidence"][reference])
            self.assertIn("[REDACTED]", cited)
            self.assertNotIn(decoy, cited)
        self.assertNotIn(decoy, str(proven))

    def test_spring_structure_withholds_for_a_hidden_overlapping_get(self):
        hidden = '@GetMapping("/classified-fixture")'
        competitor = SERVER.replace("UnitController", "OtherController")
        competitor = competitor[:competitor.index("    @GetMapping")] + (
            f'    {hidden}\n    public String hidden() {{ return ""; }}\n}}\n')
        _, baseline, proven = self.spring_slot({"OtherController.java": competitor.encode()}, protected_values=(hidden,))
        self.assertTrue(any(row["path"] == "OtherController.java" and row["state"] == "INSPECTED"
                            for row in baseline["coverage"]))
        self.assertFalse(any(row.get("handler") == "hidden" for row in baseline["candidates"]))
        self.assertEqual(proven, baseline)

    def test_spring_structure_withholds_for_a_hidden_package_type(self):
        hidden = "public class String"
        _, baseline, proven = self.spring_slot({"String.java": f"package example;\n{hidden} {{}}\n".encode()},
                                                protected_values=(hidden,))
        self.assertTrue(any(row["path"] == "String.java" and row["state"] == "INSPECTED"
                            for row in baseline["coverage"]))
        self.assertEqual(proven, baseline)

    def test_spring_structure_cannot_restore_a_redacted_decisive_parameter(self):
        _, baseline, proven = self.spring_slot({}, protected_values=("String value",))
        self.assertTrue(any(row.get("handler") == "getUnit" for row in baseline["candidates"]))
        self.assertEqual(proven, baseline)

    def test_spring_structure_rechecks_scope_and_does_not_offer_raw_source(self):
        allowed = True
        self.auth["policy"] = lambda *_: allowed
        reviewed = self.fixture()
        reader = self.reader(reviewed)
        ledger = VerificationLedger(self.root / "ledger", self.enterprise)
        baseline = extract_snapshot(reader, ledger=ledger, paths=reviewed.content)
        detail, = [row for row in baseline["candidates"] if row.get("handler") == "getUnit"]
        candidate = ("CatalogController.java", detail)
        self.assertEqual(reader.reviewed_spring_get_slots([candidate]), (True,))
        original = evidence._git

        def changed_tree(root, *args, **kwargs):
            if args[0] == "ls-tree":
                return b""
            if args[0] == "cat-file":
                self.fail("structural proof reached blob read after metadata mismatch")
            return original(root, *args, **kwargs)

        with patch.object(evidence, "_git", side_effect=changed_tree):
            with self.assertRaisesRegex(RegistryError, "REVIEWED_INVENTORY_MISMATCH"):
                reader.reviewed_spring_get_slots([candidate])
        allowed = False
        with patch.object(evidence, "_git", side_effect=AssertionError("Git reached after denial")):
            with self.assertRaisesRegex(RegistryError, "ACCESS_DENIED"):
                reader.reviewed_spring_get_slots([candidate])
        allowed = True
        proposal = setup(self.workspace, {"enterpriseId": self.enterprise, "repositories": [
            {"id": self.repo, "name": "Catalog"}, {"id": "repo:other", "name": "Other"}]}, **self.auth)
        approve_registry(self.workspace, proposal, proposal["digest"], actor="reviewer", policy=self.auth["policy"])
        with patch.object(evidence, "_git", side_effect=AssertionError("Git reached with stale authority")):
            with self.assertRaisesRegex(RegistryError, "REGISTRY_STALE_BASE"):
                reader.reviewed_spring_get_slots([candidate])

    def test_reviewed_cap_counts_eligible_files_and_keeps_raw_bound(self):
        size = 1024 * 1024 + 1
        reviewed = self.fixture({"appendix.docx": b"x" * size,
                                 **{f"metadata-{index:03}.txt": b"metadata" for index in range(106)}})
        root = self.binding.root
        document = git(root, "rev-parse", "HEAD:appendix.docx")
        reviewed = replace(reviewed, excluded=MappingProxyType({**reviewed.excluded, "appendix.docx": (document, size)}))
        self.assertEqual(reviewed.file_count, 108)
        reader = self.reader(reviewed)
        self.assertEqual(len(reader.inventory["files"]), 108)
        self.assertEqual(reader.inventory["excludedCount"], 2)
        self.assertFalse(reader.inventory["truncated"])
        legacy = discover_local_source(self.workspace, self.scope, self.binding, max_entries=108, **self.auth)
        self.assertTrue(legacy["truncated"])

        entries, truncated = source._tree(root, self.scope.commit, 110 * 4096)
        self.assertFalse(truncated)
        self.assertEqual(len(entries), 110)
        exclusion = next(row for row in entries if row.endswith(b"\tappendix.docx"))
        eligible = next(row for row in entries if row.endswith(b"\toutside.txt"))
        additional = eligible.replace(b"\toutside.txt", b"\textra.txt")
        (root / "extra.txt").write_bytes(b"OUTSIDE")
        variants = {
            "excess eligible with raw count unchanged": [additional if row == exclusion else row for row in entries],
            "excess raw": [*entries, additional],
            "changed exclusion blob": [row.replace(document.encode(), b"0" * 40) if row == exclusion else row
                                       for row in entries],
            "changed exclusion size": [row.replace(str(size).encode(), str(size + 1).encode()) if row == exclusion else row
                                       for row in entries],
            "unexpected exclusion": [row.replace(b"\tappendix.docx", b"\tunknown.docx") if row == exclusion else row
                                     for row in entries],
        }
        for label, rows in variants.items():
            with (self.subTest(label=label), patch.object(source, "_tree", return_value=(rows, False)) as tree,
                  patch.object(source, "_git", wraps=source._git) as git_call):
                with self.assertRaisesRegex(RegistryError, "REVIEWED_INVENTORY_MISMATCH"):
                    self.reader(reviewed)
                tree.assert_called_once_with(root, self.scope.commit, 110 * 4096)
                self.assertFalse(any(call.args[1] in {"cat-file", "status"} for call in git_call.call_args_list))

    def test_path_and_metadata_denied_before_any_blob_read(self):
        reviewed = self.fixture()
        reader = self.reader(reviewed)
        citations = EvidenceRegistry()
        known = Locator("CatalogController.java")
        record = citations.record(reader, known)
        for operation in (lambda: reader.read(Locator("outside.txt")),
                          lambda: citations.verify(reader, {**record, "path": "outside.txt"}),
                          lambda: reader.read(Locator("guide.pdf")),
                          lambda: reader.for_model(known, "fixture-provider")):
            with self.subTest(operation=operation), patch.object(evidence, "_git", wraps=evidence._git) as git_call:
                with self.assertRaises(RegistryError) as denied:
                    operation()
                self.assertIn(denied.exception.code, {"REVIEWED_SOURCE_READ_DENIED", "MODEL_EGRESS_DENIED"})
                git_call.assert_not_called()

        original = evidence._git
        object_id, size = reviewed.content[known.path]
        for changed in (f"100644 blob {'0' * 40} {size}\t{known.path}\0".encode(),
                        f"100644 blob {object_id} {size + 1}\t{known.path}\0".encode(),
                        b""):
            def git_trap(root, *args, **kwargs):
                if args[0] == "ls-tree":
                    return changed
                if args[0] in {"cat-file", "status"}:
                    self.fail("content read or worktree inspection after invalid metadata")
                return original(root, *args, **kwargs)

            with self.subTest(changed=changed), patch.object(evidence, "_git", side_effect=git_trap):
                with self.assertRaisesRegex(RegistryError, "REVIEWED_INVENTORY_MISMATCH"):
                    citations.verify(reader, record)
        self.assertTrue(citations.verify(self.reader(reviewed), record))
        self.assertEqual(reader.reviewed_usage(), {"reads": 1, "rawBytes": size})

    def test_content_is_checked_against_git_blob_identity(self):
        reviewed = self.fixture()
        locator = Locator("CatalogController.java")
        reader = self.reader(reviewed)
        pinned = reader.read(locator)
        (self.binding.root / locator.path).write_text("different working-tree bytes", encoding="utf-8")
        self.assertEqual(self.reader(reviewed).read(locator), pinned)
        with self.assertRaisesRegex(RegistryError, "DIRTY_CHECKOUT"):
            SnapshotReader(self.workspace, self.scope, self.binding, **self.auth)

        original = evidence._git
        object_id, size = reviewed.content[locator.path]

        def corrupt_blob(root, *args, **kwargs):
            if args == ("cat-file", "blob", object_id):
                return b"x" * size
            return original(root, *args, **kwargs)

        with patch.object(evidence, "_git", side_effect=corrupt_blob):
            with self.assertRaisesRegex(RegistryError, "EVIDENCE_CHANGED"):
                reader.read(locator)

    def test_excluded_java_unknown_document_and_truncation_withhold_metadata(self):
        reviewed = self.fixture({"Hidden.java": b"x" * (1024 * 1024 + 1)})
        oid = git(self.binding.root, "rev-parse", "HEAD:Hidden.java")
        for exclusions in (reviewed.excluded, MappingProxyType({**reviewed.excluded, "Hidden.java": (oid, 1024 * 1024 + 1)})):
            malformed = replace(reviewed, excluded=exclusions)
            with self.subTest(exclusions=exclusions), patch.object(source, "_git", wraps=source._git) as git_call:
                with self.assertRaisesRegex(RegistryError, "REVIEWED_INVENTORY_MISMATCH"):
                    self.reader(malformed)
                self.assertFalse(any(call.args[1] in {"cat-file", "status"} for call in git_call.call_args_list))
        with patch.object(source, "_tree", return_value=([], True)):
            with self.assertRaisesRegex(RegistryError, "REVIEWED_INVENTORY_MISMATCH"):
                self.reader(reviewed)

    def test_missing_or_unsupported_java_withholds_despite_reviewed_document(self):
        reviewed = self.fixture({"Uninspectable.java": b"\xff"})
        for invalid in (replace(reviewed, excluded=MappingProxyType({})),
                        replace(reviewed, java_paths=frozenset({"CatalogController.java"})),
                        replace(reviewed, content=MappingProxyType({"CatalogController.java":
                                                                    reviewed.content["CatalogController.java"]}))):
            with self.subTest(invalid=invalid), patch.object(source, "_git", wraps=source._git) as git_call:
                with self.assertRaisesRegex(RegistryError, "REVIEWED_INVENTORY_MISMATCH"):
                    self.reader(invalid)
                self.assertFalse(any(call.args[1] == "cat-file" for call in git_call.call_args_list))
        reader = self.reader(reviewed)
        ledger = VerificationLedger(self.root / "ledger", self.enterprise)
        baseline = extract_snapshot(reader, ledger=ledger, paths=reviewed.content)
        self.assertTrue(any(row["path"] == "Uninspectable.java" and row["state"] == "UNSUPPORTED"
                            for row in baseline["coverage"]))
        self.assertEqual(admit_spring_get_slots(reader, baseline, ledger), baseline)
