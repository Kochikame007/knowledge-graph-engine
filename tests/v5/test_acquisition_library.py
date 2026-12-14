"""Governed immutable acquisition capability storage and compatibility."""

from pathlib import Path
import json
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from kge_v5.__main__ import Commands, parser
from kge_v5.acquisition.acquisition_library import AcquisitionLibrary
from kge_v5.graph.publication import _atomic
from kge_v5.sources.registry import RegistryError


ENTERPRISE = "enterprise:capability-fixture"
REPOSITORY = "repo:first"
OTHER = "repo:second"
PUBLIC = {"level": "PUBLIC"}
PUBLIC_SPEC = {"classification": "PUBLIC_SPECIFICATION", "referenceDigest": "1" * 64}
VALIDATION = {"fixtureDigest": "2" * 64, "resultDigest": "3" * 64}


def literal_sequence(*items):
    return [{"capture": item[1:]} if item.startswith("$") else item for item in items]


def program():
    return {"namespace": {"shape": "statement", "match": literal_sequence("unit", "$namespace")},
            "import": {"shape": "statement", "match": literal_sequence("bring", "$path")},
            "interface": {"shape": "block", "match": literal_sequence("portal", "$name")},
            "schema": {"shape": "block", "match": literal_sequence("shape", "$name")},
            "operation": {"shape": "statement", "match": literal_sequence("verb", "$name", "(", "$request", ")",
                                                                       "->", "$response")}}


def rule(purpose, scope=None, provenance=None, forms=None):
    return {"schemaVersion": 1, "kind": "rule", "purpose": purpose, "interpreterVersion": 1,
            "scope": scope or PUBLIC, "provenance": provenance or PUBLIC_SPEC, "validation": VALIDATION,
            "forms": forms or program()}


def capability(extraction, verification, scope=None, provenance=None, release=1):
    return {"schemaVersion": 1, "kind": "capability", "identity": "capability:portable-contracts", "release": release,
            "scope": scope or PUBLIC, "provenance": provenance or PUBLIC_SPEC, "validation": VALIDATION,
            "interpreterVersion": 1, "ontologyVersions": ["1.1", "1.2"], "requiredTools": ["list", "read"],
            "applicability": {"formats": [".fixture"], "technology": "contract-fixture", "version": "1",
                              "signature": ["edition", "v1", ";"], "constructTokens": ["portal"]},
            "extractionRule": extraction, "verificationRule": verification, "limitations": ["STATIC_SUBSET"]}


def policy(actor, operation, scope):
    if scope[0] != ENTERPRISE:
        return False
    if operation == "stage_acquisition":
        return actor in {"extractor", "proof-author", "steward"}
    if operation in {"approve_acquisition", "reject_acquisition", "deprecate_acquisition", "revoke_acquisition"}:
        return actor in {"reviewer", "steward"}
    if operation == "read_acquisition":
        return actor in {"extractor", "proof-author", "steward", "reviewer", "operator"}
    if operation == "use_acquisition":
        return actor == "operator"
    return False


def stage_approved(library, manifest, author):
    proposed = library.stage(manifest, actor=author, policy=policy)
    library.approve(proposed["id"], proposed["digest"], actor="reviewer", policy=policy)
    return proposed


def install(library, scope=None, provenance=None):
    extract = stage_approved(library, rule("EXTRACTION", scope, provenance), "extractor")
    proof = stage_approved(library, rule("VERIFICATION", scope, provenance), "proof-author")
    return stage_approved(library, capability(extract["id"], proof["id"], scope, provenance), "steward")


class AcquisitionLibraryTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.state = Path(temporary.name)
        self.library = AcquisitionLibrary(self.state, ENTERPRISE)

    def select(self, library=None, *, repo=REPOSITORY, actor="operator", suffix=".fixture", tokens=None, version=1):
        return (library or self.library).select(repo, "operation", suffix,
            ("edition", "v1", ";", "portal") if tokens is None else tokens,
            interpreter_version=version, ontology_version="1.1", actor=actor, policy=policy)

    def test_immutable_version_persists_and_selection_requires_source_compatibility(self):
        installed = install(self.library)
        reopened = AcquisitionLibrary(self.state, ENTERPRISE)
        found, = self.select(reopened)
        self.assertEqual(found["capability"]["id"], installed["id"])
        self.assertEqual(found["capability"]["manifest"], installed["manifest"])
        self.assertEqual(reopened.get(installed["id"], actor="operator", policy=policy)["status"], "APPROVED")
        self.assertEqual(self.select(reopened, repo=OTHER)[0]["fingerprint"], found["fingerprint"])
        for variants in ({"suffix": ".other"}, {"tokens": ("edition", "v1", ";")},
                         {"tokens": ("edition", "v2", ";", "portal")}, {"version": 2}):
            self.assertEqual(self.select(reopened, **variants), [])

    def test_unapproved_rejected_deprecated_and_revoked_are_not_executable(self):
        extracted = stage_approved(self.library, rule("EXTRACTION"), "extractor")
        verified = stage_approved(self.library, rule("VERIFICATION"), "proof-author")
        data = capability(extracted["id"], verified["id"])
        draft = self.library.stage(data, actor="steward", policy=policy)
        self.assertEqual(self.select(), [])
        with self.assertRaisesRegex(RegistryError, "SELF_APPROVAL"):
            self.library.approve(draft["id"], draft["digest"], actor="steward", policy=policy)
        with self.assertRaisesRegex(RegistryError, "APPROVAL_MISMATCH"):
            self.library.approve(draft["id"], "0" * 64, actor="reviewer", policy=policy)
        self.library.reject(draft["id"], draft["digest"], actor="reviewer", policy=policy)
        self.assertEqual(self.select(), [])
        live = stage_approved(self.library, {**data, "release": 2}, "steward")
        self.assertEqual(len(self.select()), 1)
        self.library.deprecate(live["id"], live["digest"], actor="reviewer", policy=policy)
        self.assertEqual(self.select(), [])
        active = stage_approved(self.library, {**data, "release": 3}, "steward")
        self.library.revoke(verified["id"], verified["digest"], actor="reviewer", policy=policy)
        self.assertEqual(self.select(), [])
        self.assertEqual(self.library.get(active["id"], actor="operator", policy=policy)["status"], "APPROVED")

    def test_restricted_capability_cannot_escape_repository_or_policy(self):
        scope = {"level": "REPOSITORY", "repositoryId": REPOSITORY}
        origin = {"classification": "APPLICATION_SPECIFIC", "referenceDigest": "1" * 64}
        installed = install(self.library, scope, origin)
        self.assertEqual(self.select(repo=OTHER), [])
        self.assertEqual(self.select(actor="stranger"), [])
        self.assertEqual(self.select()[0]["capability"]["id"], installed["id"])
        with self.assertRaisesRegex(RegistryError, "INVALID_ACQUISITION_SCOPE"):
            self.library.stage(rule("EXTRACTION", PUBLIC, origin), actor="extractor", policy=policy)
        with self.assertRaisesRegex(RegistryError, "ACCESS_DENIED"):
            self.library.get(installed["id"], actor="stranger", policy=policy)

    def test_rule_authorship_and_content_integrity_fail_closed(self):
        extract = stage_approved(self.library, rule("EXTRACTION"), "extractor")
        same_author = stage_approved(self.library, rule("VERIFICATION"), "extractor")
        with self.assertRaisesRegex(RegistryError, "INDEPENDENT_VERIFICATION_REQUIRED"):
            self.library.stage(capability(extract["id"], same_author["id"]), actor="steward", policy=policy)
        installed = install(self.library)
        rule_file = self.state / "rule" / (extract["digest"] + ".json")
        _atomic(rule_file, {**extract, "manifest": {**extract["manifest"], "purpose": "VERIFICATION"}})
        with self.assertRaisesRegex(RegistryError, "ACQUISITION_STORE_CORRUPT"):
            self.select()
        self.assertEqual(self.library.get(installed["id"], actor="operator", policy=policy)["id"], installed["id"])

    def test_schema_rejects_executable_unbounded_or_untyped_rules(self):
        for defect in ({"execute": "python"}, {"forms": {**program(), "operation": {"shape": "statement",
                "match": ["verb"] * 257}}}, {"forms": {**program(), "operation": {"shape": "statement",
                "match": literal_sequence("verb", "$name", "$unsafe", "$response")}}},
                {"forms": {**program(), "operation": {"shape": "statement", "match": ["verb", {"exec": "shell"}]}}}):
            with self.subTest(defect=defect), self.assertRaises(RegistryError):
                self.library.stage({**rule("EXTRACTION"), **defect}, actor="extractor", policy=policy)

    def test_approval_tampering_and_scope_narrowing_are_enforced(self):
        installed = install(self.library)
        allowed = lambda actor, operation, scope: policy(actor, operation, scope) and (
            operation != "use_acquisition" or scope[-1] == REPOSITORY)
        self.assertEqual(self.library.select(OTHER, "operation", ".fixture",
            ("edition", "v1", ";", "portal"), interpreter_version=1, ontology_version="1.1",
            actor="operator", policy=allowed), [])
        approval = self.state / "decisions" / "approved" / (installed["digest"] + ".json")
        _atomic(approval, {"actor": "steward", "recordId": installed["id"]})
        with self.assertRaisesRegex(RegistryError, "ACQUISITION_STORE_CORRUPT"):
            self.select()

    def test_cli_stage_review_and_approval_use_separate_authorities(self):
        commands = Commands.__new__(Commands)
        commands.acquisition = self.library
        commands.runtime = SimpleNamespace(protected_values=())
        manifest_path = self.state / "manifest.json"
        manifest_path.write_text(json.dumps(rule("EXTRACTION")), encoding="utf-8")

        def run(actor, *arguments):
            commands.auth = {"actor": actor, "policy": policy}
            args = parser().parse_args(["--workspace", str(self.state), "--host-config", "test-host.json",
                                        "acquisition", *arguments])
            return commands.run(args)

        staged = run("extractor", "stage", str(manifest_path))
        with self.assertRaisesRegex(RegistryError, "ACCESS_DENIED"):
            run("extractor", "approve", staged["id"], staged["digest"])
        self.assertEqual(run("reviewer", "review", staged["id"])["status"], "PROPOSED")
        self.assertEqual(run("reviewer", "approve", staged["id"], staged["digest"])["status"], "APPROVED")
