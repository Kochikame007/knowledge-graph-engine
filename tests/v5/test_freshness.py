import unittest

from kge_v5.orchestration.freshness import FreshnessOverlay, compare_repository_inventory, refresh_proposal
from kge_v5.graph.reconcile import stage_contribution
from test_publication import ENTERPRISE, PublicationFixture, policy
from test_reconcile import REGISTRY, contribution
from test_source import REPO, SourceFixture, git


class FreshnessTests(SourceFixture, unittest.TestCase):
    def test_changed_files_map_to_scoped_evidence_without_editing_graph(self):
        previous = self.commit
        target = self.root / "python/main.py"
        target.write_text(target.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
        git(self.root, "add", "python/main.py")
        git(self.root, "mv", "typescript/package.json", "typescript/renamed.json")
        git(self.root, "commit", "--quiet", "-m", "Fixture refresh")
        self.commit = git(self.root, "rev-parse", "HEAD")
        self.scope = self.approve(self.commit)

        def allowed(actor, operation, scope):
            if operation == "refresh_source":
                return actor == "operator" and scope[1:] == (REPO, previous, self.commit)
            return self.policy(actor, operation, scope)

        graph = {"revision": "rev:fixture",
                 "evidence": {
                     "ev:old": {"repositoryId": REPO, "path": "python/main.py"},
                     "ev:related": {"repositoryId": REPO, "path": "typescript/routes.ts"},
                     "ev:foreign": {"repositoryId": "repo:other", "path": "python/main.py"},
                 },
                 "indexes": {"evidence": {"ev:old": [{"kind": "concepts", "id": "rule:one"}]}},
                 "concepts": {"rule:one": {"properties": {"claimClass": "normative"}}}}
        report = refresh_proposal(self.known, graph, self.scope, self.binding, previous,
                                  actor="operator", policy=allowed)
        self.assertEqual(report["state"], "stale")
        self.assertIn({"status": "M", "path": "python/main.py"}, report["changes"])
        self.assertIn({"status": "R", "path": "typescript/renamed.json",
                       "previousPath": "typescript/package.json"}, report["changes"])
        self.assertEqual(report["impactedEvidenceIds"], ["ev:old", "ev:related"])
        self.assertIn("typescript/routes.ts", report["reextractPaths"])
        self.assertNotIn("typescript/package.json", report["reextractPaths"])
        self.assertEqual(report["normativeConflicts"], ["rule:one"])
        self.assertEqual(graph["revision"], "rev:fixture")

    def test_inventory_absence_is_unknown_and_rename_keeps_provider_identity(self):
        known = [{"providerId": "gh:old", "name": "old"}, {"providerId": "gh:absent", "name": "absent"}]
        scan = {"completeness": "incomplete", "repositories": [
            {"providerId": "gh:old", "name": "new", "disposition": "candidate"},
            {"providerId": "gh:new", "name": "added", "disposition": "candidate"},
        ]}
        result = compare_repository_inventory(known, scan)
        self.assertEqual(result["completeness"], "incomplete")
        self.assertEqual({item["providerId"]: item["disposition"] for item in result["changes"]}, {
            "gh:old": "rename_review", "gh:absent": "availability_unknown", "gh:new": "new_candidate",
        })


class RuntimeRollbackTests(PublicationFixture, unittest.TestCase):
    def test_explicit_retired_paths_apply_only_to_updated_repository(self):
        existing = {"repo:consumer": self.consumer, "repo:provider": self.provider}
        candidate = contribution("consumer", [], incomplete=True)
        staged = stage_contribution(REGISTRY, existing, candidate, retired_paths=["consumer.py"])
        self.assertTrue(staged["diff"]["concepts"]["retired"])
        self.assertEqual(staged["contributions"]["repo:provider"], self.provider)

    def test_restore_is_a_new_publication_and_does_not_assert_freshness(self):
        first_proposal = self.proposal()
        self.approve(first_proposal)
        first = self.publish(first_proposal)
        second_proposal = self.proposal("provider", first["revision"])
        self.approve(second_proposal)
        second = self.publish(second_proposal)
        proposal = self.store.propose_rollback(first["revision"], actor="operator", policy=policy)
        self.approve(proposal)
        rollback = self.publish(proposal)
        self.assertEqual(self.active()["revision"], first["revision"])
        self.assertNotEqual(rollback["publicationId"], first["publicationId"])
        self.assertEqual(rollback["previousPublicationId"], second["publicationId"])
        self.assertEqual(rollback["restoresPublicationId"], first["publicationId"])
        overlay = FreshnessOverlay(self.workspace / "runtime", ENTERPRISE)
        self.assertEqual(overlay.status("repo:consumer", active=rollback, actor="reader",
                                        policy=lambda *_: True)["state"], "unknown")
