"""Focused checks for the deterministic structure adapter and resolution contract."""

from pathlib import PurePosixPath
from types import SimpleNamespace
import unittest

from kge_v5.graph.reconcile import _registry_graph
from kge_v5.sources.registry import RegistryError
from kge_v5.sources.structure import contribution_evidence, discover, repository_name, selection


REPO = "repo:sample"
DOCUMENTATION = {"README.md": "# Application\n", "service/README.md": "# Service\n"}


def fixture(*names):
    files = {"skaffold.yaml": "apiVersion: skaffold/v3\nkind: Config\nbuild:\n  artifacts:\n"}
    deployments = []
    for name in names:
        label = PurePosixPath(name).name
        files["skaffold.yaml"] += f"  - image: {label}\n    context: {name}\n"
        files[f"{name}/Dockerfile"] = "FROM scratch\n"
        files[f"{name}/package.json"] = "{}\n"
        deployments.append(f"apiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: {label}\n"
                           f"spec:\n  template:\n    spec:\n      containers:\n      - image: {label}\n")
    files["deploy.yaml"] = "---\n".join(deployments)
    return files


class Reader:
    def __init__(self, files, snapshot="snap:one"):
        self._files = files
        self._protected_values = ()
        self._scope = SimpleNamespace(repository_id=REPO)
        self.snapshot_id = snapshot
        technologies = {"package.json": "npm", "go.mod": "go", "Cargo.toml": "cargo"}
        manifests = {}
        for file in files:
            path = PurePosixPath(file)
            if technology := technologies.get(path.name):
                manifests.setdefault(path.parent.as_posix(), []).append({"path": file, "technology": technology})
        self.inventory = {"repositoryId": REPO, "truncated": False,
                          "files": [{"path": file} for file in files],
                          "moduleCandidates": [{"path": path, "manifests": entries}
                                               for path, entries in manifests.items()]}

    def read(self, locator):
        return self._files[locator.path]


def registry():
    return {"repositories": [{"id": REPO, "name": "sample", "ownershipMode": "repository"}],
            "applications": [], "modules": []}


class StructureTests(unittest.TestCase):
    def test_documentation_manifest_and_unsupported_build_are_partial(self):
        docs = discover(Reader(DOCUMENTATION), registry())
        self.assertEqual(docs["status"], "NO_STRUCTURE_OBSERVED")
        self.assertEqual(docs["candidates"], [])
        report = discover(Reader({**DOCUMENTATION, "service/package.json": "{}", "native/Cargo.toml": ""}), registry())
        self.assertFalse(report["completeTopology"])
        native, service = report["candidates"]
        self.assertEqual(native["resolution"], "UNSUPPORTED_CLASSIFICATION")
        self.assertIn("PARTIAL_ECOSYSTEM_INTERPRETATION", report["coverageGaps"])
        self.assertEqual(service["resolution"], "INSUFFICIENT_EVIDENCE")
        with self.assertRaisesRegex(RegistryError, "STRUCTURE_NOT_APPROVABLE"):
            selection(report, {service["id"]: "ACCEPT"})
        changes, provenance = selection(report, {native["id"]: "DEFER", service["id"]: "REJECT"})
        self.assertEqual(changes, {"applications": [], "modules": []})
        self.assertEqual(provenance, {})

    def test_ambiguous_and_untrusted_build_inputs_cannot_establish_identity(self):
        files = fixture("worker", "tools/worker")
        result = discover(Reader(files), registry())
        self.assertTrue(all(item["resolution"] == "AMBIGUOUS_IDENTITY" for item in result["candidates"]))
        files = fixture("worker")
        for unsafe in ("../worker", "/worker", "C:/worker", "worker\\.."):
            changed = {**files, "skaffold.yaml": files["skaffold.yaml"].replace("context: worker", f"context: {unsafe}")}
            candidate, = discover(Reader(changed), registry())["candidates"]
            self.assertFalse(candidate["deployableDeclaration"], unsafe)
        unsafe_name = {**files, "deploy.yaml": files["deploy.yaml"].replace("name: worker", 'name: "<script>"')}
        candidate, = discover(Reader(unsafe_name), registry())["candidates"]
        self.assertFalse(candidate["deployableDeclaration"])
        self.assertEqual(repository_name({"kind": "GIT_URL", "location": "https://example.invalid/%3Cscript%3E.git",
                                          "repositoryId": REPO}), "Repository sample")

    def test_existing_ownership_conflict_and_nested_proposals_fail_closed(self):
        files = fixture("worker", "worker/helper")
        result = discover(Reader(files), registry())
        with self.assertRaisesRegex(RegistryError, "CONFLICTING_OWNERSHIP"):
            selection(result, {item["id"]: "ACCEPT" for item in result["candidates"]})
        known = registry()
        known["applications"] = [{"id": "app:foreign", "repositoryId": "repo:other"}]
        known["modules"] = [{"id": "module:existing", "applicationId": "app:foreign",
                             "repositoryId": REPO, "sourcePath": "worker"}]
        result = discover(Reader(files), known)
        self.assertTrue(all(item["resolution"] == "CONFLICTING_OWNERSHIP" for item in result["candidates"]))

    def test_incremental_resolution_preserves_identity_and_surfaces_changed_proof(self):
        files = fixture("worker")
        known = registry()
        observed = discover(Reader(files), known)
        candidate, = observed["candidates"]
        self.assertEqual(observed, discover(Reader(dict(reversed(list(files.items())))), known))
        changes, provenance = selection(observed, {candidate["id"]: "ACCEPT"})
        known.update(changes, structuralProvenance=provenance)
        known["appCodes"] = [{"id": "appcode:one", "code": "ONE"}]
        known["applications"][0]["appCodeRefs"] = ["appcode:one"]
        same, = discover(Reader(files, "snap:two"), known)["candidates"]
        self.assertEqual(same["evidenceStatus"], "CURRENT")
        self.assertEqual(same["resolution"], "EXISTING_MATCH")
        self.assertEqual(same["ownership"], candidate["ownership"])
        self.assertNotEqual(same["evidenceIds"], candidate["evidenceIds"])
        new, old = discover(Reader(fixture("second", "worker"), "snap:three"), known)["candidates"]
        self.assertEqual(new["resolution"], "NEW_PROPOSED")
        self.assertEqual(old["ownership"], candidate["ownership"])
        self.assertEqual(old["evidenceStatus"], "CHANGED")
        renamed, missing = discover(Reader(fixture("moved/worker"), "snap:four"), known)["candidates"]
        self.assertEqual(renamed["diagnostics"], ["POSSIBLE_PATH_RENAME"])
        self.assertEqual(missing["evidenceStatus"], "MISSING")
        by_entity, proofs, diagnostics = contribution_evidence(Reader(DOCUMENTATION), known)
        self.assertEqual(by_entity, {key: [] for key in set(candidate["ownership"].values()) - {REPO}})
        self.assertEqual(proofs, {})
        self.assertIn("STRUCTURAL_EVIDENCE_REVIEW_REQUIRED", diagnostics)
        projected, _ = _registry_graph(known, by_entity)
        self.assertEqual({item["id"] for item in projected}, {"appcode:one", *candidate["ownership"].values()})
