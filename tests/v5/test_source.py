import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from kge_v5.sources.registry import RegistryError, approve_registry, setup
from kge_v5.sources.onboarding import SourceOnboarding
from kge_v5.sources.source import (
    LocalBinding, approve_source_scope, discover_local_source, propose_source_scope,
)


ENTERPRISE = "enterprise:test"
REPO = "repo:polyglot"
ORIGIN = "https://fixture.invalid/org/polyglot.git"
FIXTURE = (Path(__file__).resolve().parents[2]
           / "KGE-implementation-pack-v5/KGE-implementation-pack-v5/fixtures/portability/polyglot")


def git(root, *args):
    result = subprocess.run(
        ["git", "-C", str(root), *args],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True,
    )
    return result.stdout.decode().strip()


class SourceFixture:
    fixture_path = FIXTURE

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.workspace = Path(directory.name).resolve()
        self.root = self.workspace / "source"
        shutil.copytree(self.fixture_path, self.root)
        (self.root / ".env.private").write_text("fixture only", encoding="utf-8")
        git(self.root, "init", "--quiet")
        git(self.root, "config", "user.name", "Fixture")
        git(self.root, "config", "user.email", "fixture@example.invalid")
        git(self.root, "config", "core.hooksPath", str(self.workspace / "disabled-hooks"))
        git(self.root, "config", "core.autocrlf", "false")
        git(self.root, "remote", "add", "origin", ORIGIN)
        git(self.root, "add", "--force", ".")
        git(self.root, "commit", "--quiet", "-m", "Fixture")
        self.commit = git(self.root, "rev-parse", "HEAD")
        self.binding = LocalBinding(REPO, self.root, ORIGIN)
        self.authorized_root = self.root
        self.known = self.workspace / "knowledge"
        self.known.mkdir()
        request = {
            "enterpriseId": ENTERPRISE,
            "appCodes": [{"id": "appcode:local", "code": "001"}],
            "repositories": [{"id": REPO, "name": "Local fixture", "appCodeId": "appcode:local"}],
        }
        plan = setup(self.known, request, actor="operator", policy=self.policy)
        approve_registry(self.known, plan, plan["digest"], actor="reviewer", policy=self.policy)
        self.scope = self.approve(self.commit)

    def policy(self, actor, operation, scope):
        allowed = {
            "propose_registry": ("operator", ENTERPRISE),
            "approve_registry": ("reviewer", ENTERPRISE),
            "propose_source_scope": ("operator", (ENTERPRISE, REPO)),
            "approve_source_scope": ("reviewer", (ENTERPRISE, REPO, self.commit)),
            "read_local_source": ("operator", (ENTERPRISE, REPO, self.commit, self.authorized_root)),
        }
        return allowed.get(operation) == (actor, scope)

    def approve(self, commit):
        request = propose_source_scope(self.known, ENTERPRISE, REPO, commit,
                                       actor="operator", policy=self.policy)
        return approve_source_scope(self.known, request, request["digest"],
                                    actor="reviewer", policy=self.policy)

    def discover(self, scope=None, binding=None, **kwargs):
        return discover_local_source(
            self.known, self.scope if scope is None else scope,
            self.binding if binding is None else binding, actor="operator", policy=self.policy, **kwargs,
        )


class SourceTests(SourceFixture, unittest.TestCase):
    def test_persisted_approval_and_binding_resume_in_a_new_host_instance(self):
        state = self.workspace / "machine-state"

        def policy(actor, operation, scope):
            if operation == "bind_local_source":
                return actor == "operator" and scope == (ENTERPRISE, REPO, self.root)
            if operation == "resume_source_onboarding":
                return actor == "operator" and scope[0] == ENTERPRISE
            return self.policy(actor, operation, scope)

        onboarding = SourceOnboarding(self.known, state, ENTERPRISE)
        onboarding.bind(self.binding, actor="operator", policy=policy)
        proposal = propose_source_scope(self.known, ENTERPRISE, REPO, self.commit,
                                        actor="operator", policy=policy)
        approval = onboarding.approve(proposal, proposal["digest"], actor="reviewer", policy=policy)
        reopened = SourceOnboarding(self.known, state, ENTERPRISE)
        with self.assertRaisesRegex(RegistryError, "^ACCESS_DENIED$"):
            reopened.resume(approval, actor="stranger", policy=policy)
        scope, binding = reopened.resume(approval, actor="operator", policy=policy)
        result = self.discover(scope, binding)
        self.assertEqual(result["commit"], self.commit)
        self.assertNotIn(str(self.root), (self.known / "config/scope.json").read_text(encoding="utf-8"))


    def test_repo_only_polyglot_candidates_from_pinned_checkout(self):
        result = self.discover()
        self.assertEqual(result["repositoryId"], REPO)
        self.assertEqual(result["commit"], self.commit)
        self.assertEqual([module["path"] for module in result["moduleCandidates"]],
                         ["python", "typescript"])
        self.assertNotIn(".env.private", repr(result))
        self.assertEqual(result["excludedCount"], 1)
        self.assertFalse(result["truncated"])
        self.assertTrue(self.discover(max_entries=1)["truncated"])
        registry = (self.known / "config/scope.json").read_text(encoding="utf-8")
        self.assertNotIn(str(self.root), registry)
        self.assertFalse((self.known / "knowledge").exists())

    def test_missing_source_approval_and_unapproved_sibling_denied_before_source_access(self):
        with self.assertRaisesRegex(RegistryError, "^SOURCE_SCOPE_REQUIRED$"):
            discover_local_source(self.known, None, self.binding, actor="operator", policy=self.policy)
        sibling = LocalBinding(REPO, self.workspace / "nonexistent")
        with self.assertRaisesRegex(RegistryError, "^ACCESS_DENIED$"):
            self.discover(binding=sibling)

    def test_missing_root_or_wrong_origin_never_falls_back(self):
        with self.assertRaisesRegex(RegistryError, "^SOURCE_IDENTITY_MISMATCH$"):
            self.discover(binding=LocalBinding(REPO, self.root, "https://fixture.invalid/wrong"))
        self.authorized_root = self.workspace / "nonexistent"
        with self.assertRaisesRegex(RegistryError, "^SOURCE_NOT_FOUND$"):
            self.discover(binding=LocalBinding(REPO, self.authorized_root))

    def test_dirty_checkout_and_drift_are_rejected(self):
        untracked = self.root / "untracked"
        untracked.touch()
        with self.assertRaisesRegex(RegistryError, "^DIRTY_CHECKOUT$"):
            self.discover()
        untracked.unlink()
        git(self.root, "commit", "--quiet", "--allow-empty", "-m", "Moved HEAD")
        with self.assertRaisesRegex(RegistryError, "^REVISION_UNAVAILABLE$"):
            self.discover()

    def test_relocated_host_binding_preserves_repository_identity(self):
        relocated = self.workspace / "relocated"
        self.root.rename(relocated)
        self.authorized_root = relocated
        result = self.discover(binding=LocalBinding(REPO, relocated, ORIGIN))
        self.assertEqual((result["repositoryId"], result["commit"]), (REPO, self.commit))

    def test_committed_symlink_is_rejected_without_opening_target(self):
        target = self.root / "target-text"
        target.write_text("../outside", encoding="utf-8")
        blob = git(self.root, "hash-object", "-w", str(target))
        target.unlink()
        git(self.root, "update-index", "--add", "--cacheinfo", f"120000,{blob},escape")
        git(self.root, "config", "core.symlinks", "false")
        git(self.root, "checkout-index", "--force", "--", "escape")
        git(self.root, "commit", "--quiet", "-m", "Tracked link")
        self.commit = git(self.root, "rev-parse", "HEAD")
        with self.assertRaisesRegex(RegistryError, "^UNSAFE_PATH$"):
            self.discover(scope=self.approve(self.commit))

    def test_ignored_dependency_link_is_counted_without_requiring_a_target(self):
        target = self.root / "target-text"
        target.write_text("../.venv/site-packages/dependency", encoding="utf-8")
        blob = git(self.root, "hash-object", "-w", str(target))
        target.unlink()
        git(self.root, "update-index", "--add", "--cacheinfo", f"120000,{blob},tools/dependency")
        git(self.root, "config", "core.symlinks", "false")
        git(self.root, "checkout-index", "--force", "--", "tools/dependency")
        git(self.root, "commit", "--quiet", "-m", "Ignored dependency link")
        self.commit = git(self.root, "rev-parse", "HEAD")
        discovered = self.discover(scope=self.approve(self.commit))
        self.assertEqual(discovered["excludedDependencyLinks"], 1)
        self.assertNotIn("tools/dependency", {item["path"] for item in discovered["files"]})
        self.assertFalse((self.root / ".venv").exists())

    def test_approved_binding_still_rejects_directory_redirection(self):
        link = self.workspace / "redirected"
        if os.name == "nt":
            subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(self.root)],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        else:
            link.symlink_to(self.root, target_is_directory=True)
        self.authorized_root = link
        with self.assertRaisesRegex(RegistryError, "^UNSAFE_PATH$"):
            self.discover(binding=LocalBinding(REPO, link, ORIGIN))

    def test_unknown_revision_input_and_tampered_approval(self):
        with self.assertRaisesRegex(RegistryError, "^REVISION_UNAVAILABLE$"):
            propose_source_scope(self.known, ENTERPRISE, REPO, "main",
                                 actor="operator", policy=self.policy)
        request = propose_source_scope(self.known, ENTERPRISE, REPO, self.commit,
                                       actor="operator", policy=self.policy)
        with self.assertRaisesRegex(RegistryError, "^APPROVAL_MISMATCH$"):
            approve_source_scope(self.known, request, "different", actor="reviewer", policy=self.policy)
