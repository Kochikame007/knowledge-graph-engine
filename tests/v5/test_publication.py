import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from kge_v5.graph.publication import RevisionStore
from kge_v5.graph.git_audit import GitPublicationAudit
from kge_v5.orchestration.queue import IngestionQueue
from kge_v5.sources.registry import RegistryError
from kge_v5.graph.reconcile import reconcile
from kge_v5.sources.source import approve_source_scope, propose_source_scope
from test_reconcile import MAPPING, REGISTRY, contribution


ENTERPRISE = REGISTRY["enterpriseId"]
REGISTRY_REVISION = "fixture-registry"


def policy(actor, operation, scope):
    return actor in {
        "propose_source_scope": {"operator"}, "approve_source_scope": {"reviewer"},
        "stage_change": {"operator"}, "include_registry_revision": {"operator"},
        "review_change": {"operator", "reviewer"}, "approve_change": {"reviewer"},
        "publish_change": {"publisher"}, "publish_source_revision": {"publisher"},
        "read_revision": {"reader"}, "read_publication_history": {"reader", "operator"},
        "plan_ingestion": {"operator"}, "queue_approved_source": {"operator"},
        "read_ingestion": {"operator"}, "run_ingestion": {"operator"},
        "control_ingestion": {"operator"}, "reject_change": {"operator", "reviewer"},
        "stage_rollback": {"operator"}, "publish_rollback": {"publisher"},
        "write_publication_audit": {"operator"},
    }.get(operation, ())


class PublicationFixture:
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.workspace = Path(directory.name)
        config = self.workspace / "config"
        config.mkdir()
        (config / "scope.json").write_text(json.dumps({
            **REGISTRY, "schemaVersion": "1.0", "revision": REGISTRY_REVISION,
        }), encoding="utf-8")
        self.store = RevisionStore(self.workspace / "runtime", ENTERPRISE)
        self.queue = IngestionQueue(self.workspace / "queue", self.workspace, ENTERPRISE, self.store)
        self.consumer = contribution("consumer", [
            {"kind": "call.observed", "handler": "accounts", "serviceKey": "eligibility",
             "method": "POST", "path": "/eligibility", "callSite": "accounts:1"},
        ])
        self.provider = contribution("provider", [
            {"kind": "api.operation", "method": "POST", "path": "/eligibility", "handler": "eligible"},
        ])
        self.scope_a = self.scope("repo:consumer", "a" * 40)
        self.scope_b = self.scope("repo:provider", "b" * 40)

    def scope(self, repository, commit):
        proposal = propose_source_scope(self.workspace, ENTERPRISE, repository, commit,
                                        actor="operator", policy=policy)
        return approve_source_scope(self.workspace, proposal, proposal["digest"], actor="reviewer", policy=policy)

    def proposal(self, name="consumer", base=None):
        candidate = {"repo:consumer": self.consumer}
        if name == "provider":
            candidate["repo:provider"] = self.provider
        model = reconcile(REGISTRY, candidate, provider_mappings=[MAPPING])
        scope = self.scope_a if name == "consumer" else self.scope_b
        return self.store.propose(model, scope, base_revision=base, actor="operator", policy=policy)

    def approve(self, proposal):
        self.store.approve(proposal["id"], proposal["digest"], actor="reviewer", policy=policy)

    def publish(self, proposal):
        return self.store.publish(proposal["id"], actor="publisher", policy=policy)

    def active(self):
        return self.store.published(actor="reader", policy=policy)


class PublicationTests(PublicationFixture, unittest.TestCase):
    def test_git_audit_recovers_after_pointer_switch_and_sync_is_idempotent(self):
        repository = self.workspace / "audit"
        repository.mkdir()
        for args in (("init", "--quiet"), ("config", "user.name", "Fixture"),
                     ("config", "user.email", "fixture@example.invalid")):
            subprocess.run(["git", "-C", str(repository), *args], check=True, capture_output=True)
        initial = self.proposal()
        self.approve(initial)
        published = self.publish(initial)
        audit = GitPublicationAudit(repository)
        self.assertEqual(audit.sync(self.store, actor="operator", policy=policy), 1)
        self.assertEqual(audit.sync(self.store, actor="operator", policy=policy), 0)
        snapshot = subprocess.check_output(["git", "-C", str(repository), "show",
                                            f"{audit.ref}:snapshot.json"])
        record = json.loads(snapshot)
        self.assertEqual(record["publication"], published)
        self.assertEqual(record["graph"]["revision"], published["revision"])
    def test_publish_consumer_then_provider_and_reader_pins_revision(self):
        consumer = self.proposal()
        self.assertIsNone(self.active())
        with self.assertRaisesRegex(RegistryError, "^APPROVAL_REQUIRED$"):
            self.publish(consumer)
        self.approve(consumer)
        first = self.publish(consumer)
        pinned = self.active()
        self.assertEqual(pinned["bindings"], {})
        provider = self.proposal("provider", first["revision"])
        self.approve(provider)
        second = self.publish(provider)
        self.assertEqual(len(self.active()["bindings"]), 1)
        self.assertEqual(pinned["revision"], first["revision"])
        audit = list(self.store.history(actor="reader", policy=policy))
        self.assertEqual([entry["revision"] for entry in audit], [second["revision"], first["revision"]])

    def test_pointer_failure_keeps_published_snapshot_and_allows_retry(self):
        consumer = self.proposal()
        self.approve(consumer)
        first = self.publish(consumer)
        provider = self.proposal("provider", first["revision"])
        self.approve(provider)
        with patch.object(self.store, "_switch", side_effect=OSError("fixture simulated interruption")):
            with self.assertRaises(OSError):
                self.publish(provider)
        self.assertEqual(self.active()["revision"], first["revision"])
        second = self.publish(provider)
        self.assertEqual(self.publish(provider), second)
        self.assertEqual(len(list(self.store.history(actor="reader", policy=policy))), 2)

    def test_failed_review_and_stale_proposal_cannot_publish(self):
        consumer = self.proposal()
        with self.assertRaisesRegex(RegistryError, "^ACCESS_DENIED$"):
            self.store.approve(consumer["id"], consumer["digest"], actor="operator", policy=policy)
        with self.assertRaisesRegex(RegistryError, "^APPROVAL_MISMATCH$"):
            self.store.approve(consumer["id"], "unsafe", actor="reviewer", policy=policy)
        alternate_model = reconcile(REGISTRY, {})
        stale = self.store.propose(alternate_model, self.scope_a, base_revision=None,
                                   actor="operator", policy=policy, diff={"alternate": True})
        self.approve(stale)
        self.approve(consumer)
        first = self.publish(consumer)
        with self.assertRaisesRegex(RegistryError, "^STALE_BASE$"):
            self.publish(stale)
        self.assertEqual(self.active()["revision"], first["revision"])

    def test_superseded_source_permission_blocks_before_writing_pointer(self):
        consumer = self.proposal()
        self.approve(consumer)
        with self.assertRaisesRegex(RegistryError, "^ACCESS_DENIED$"):
            self.store.publish(consumer["id"], actor="publisher",
                               policy=lambda actor, op, scope: op != "publish_source_revision" and policy(actor, op, scope))
        self.assertIsNone(self.active())


class QueueTests(PublicationFixture, unittest.TestCase):
    def test_same_snapshot_reused_after_membership_only_registry_change(self):
        consumer = self.proposal()
        self.approve(consumer)
        self.publish(consumer)
        path = self.workspace / "config" / "scope.json"
        registry = json.loads(path.read_text(encoding="utf-8"))
        registry["discoveries"].append({"id": "discovery:added", "appCodeRefs": ["appcode:shared"]})
        registry["revision"] = "membership-update"
        path.write_text(json.dumps(registry), encoding="utf-8")
        scope = self.scope("repo:consumer", self.scope_a.commit)
        plan = self.queue.create([scope], actor="operator", policy=policy)
        result = self.queue.run_next(plan["id"], lambda *_: self.fail("re-extracted a shared source"),
                                     actor="operator", policy=policy)
        self.assertEqual(result["jobs"][0]["state"], "REUSED")

    def test_recover_after_publish_before_queue_status_and_reuse_snapshot(self):
        plan = self.queue.create([self.scope_a], actor="operator", policy=policy)
        called = []

        def work(job, revision):
            called.append((job["repositoryId"], revision))
            return self.proposal()["id"]

        pending = self.queue.run_next(plan["id"], work, actor="operator", policy=policy)
        proposal = self.store.review(pending["jobs"][0]["proposalId"], actor="reviewer", policy=policy)
        self.approve(proposal)
        self.publish(proposal)
        pending = self.queue.status(plan["id"], actor="operator", policy=policy)
        self.assertEqual(pending["jobs"][0]["state"], "AWAITING_APPROVAL")
        resumed = self.queue.run_next(plan["id"], work, actor="operator", policy=policy)
        self.assertEqual(resumed["jobs"][0]["state"], "PUBLISHED")
        self.assertEqual(called, [("repo:consumer", REGISTRY_REVISION)])
        self.assertEqual(len(list(self.store.history(actor="reader", policy=policy))), 1)

    def test_rejection_leaves_graph_intact_and_deferred_job_can_resume(self):
        plan = self.queue.create([self.scope_a], actor="operator", policy=policy)
        self.queue.change_job(plan["id"], "repo:consumer", "defer", actor="operator", policy=policy)
        self.queue.change_job(plan["id"], "repo:consumer", "retry", actor="operator", policy=policy)
        pending = self.queue.run_next(plan["id"], lambda *_: self.proposal()["id"], actor="operator", policy=policy)
        rejected = self.queue.change_job(plan["id"], "repo:consumer", "reject", actor="operator", policy=policy)
        self.assertEqual(rejected["jobs"][0]["state"], "REJECTED")
        with self.assertRaisesRegex(RegistryError, "^PROPOSAL_REJECTED$"):
            self.store.publish(pending["jobs"][0]["proposalId"], actor="publisher", policy=policy)
        self.assertIsNone(self.active())
