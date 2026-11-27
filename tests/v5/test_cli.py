"""Exercise the CLI through distinct authenticated processes and a clean workspace."""

import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import unittest

from test_end_to_end import PROVIDER, _fixture_git
from test_source import git


class CliTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.workspace = self.root / "workspace"
        self.host = self.root / "host.json"
        grants = {
            "operator": ("propose_registry", "propose_source_scope", "bind_local_source",
                         "resume_source_onboarding", "read_local_source", "plan_ingestion",
                         "queue_approved_source", "run_ingestion", "read_ingestion", "review_change",
                         "stage_change", "include_registry_revision", "read_publication_history", "stage_rollback",
                         "discover_repositories", "list_repository_metadata", "control_ingestion", "refresh_source"),
            "reviewer": ("review_registry", "approve_registry", "review_source_scope", "review_source_approval",
                         "approve_source_scope", "approve_change", "reject_change"),
            "publisher": ("publish_change", "publish_source_revision", "publish_rollback"),
            "reader": ("query_knowledge", "query_concept", "query_assertion", "query_binding", "query_evidence",
                       "query_coverage", "query_engineering", "request_context", "request_knowledge_update",
                       "harness_concept", "harness_assertion", "harness_binding", "harness_evidence",
                       "harness_coverage", "harness_engineering", "export_explorer", "explorer_concept", "explorer_assertion",
                       "explorer_evidence", "explorer_binding", "explorer_coverage"),
        }
        self.tokens = {name: secrets.token_hex(32) for name in grants}
        self.write(self.host, {
            "enterpriseId": "enterprise:cli", "workspace": str(self.workspace),
            "stateDirectory": str(self.root / "state"),
            "principals": {name: {"tokenSha256": hashlib.sha256(self.tokens[name].encode()).hexdigest(),
                                  "grants": dict.fromkeys(operations, True)}
                           for name, operations in grants.items()},
            "inventory": {"type": "fixture", "host": "github.com", "organization": "sample",
                          "pages": [{"cursor": None, "repositories": [
                              {"id": 1, "name": "001-consumer", "owner": "sample", "archived": False,
                               "fork": False, "disabled": False, "isTemplate": False},
                              {"id": 2, "name": "001-provider", "owner": "sample", "archived": False,
                               "fork": False, "disabled": False, "isTemplate": False},
                          ], "nextCursor": None}]},
        })

    @staticmethod
    def write(path, value):
        path.write_text(json.dumps(value), encoding="utf-8")

    def cli(self, actor, *args, error=None):
        process = subprocess.run([
            sys.executable, "-B", "-m", "kge_v5", "--workspace", str(self.workspace),
            "--host-config", str(self.host), "--json", *map(str, args),
        ], env={**os.environ, "KGE_ACCESS_TOKEN": self.tokens.get(actor, "")},
            capture_output=True, timeout=60, text=True)
        if error is not None:
            self.assertNotEqual(process.returncode, 0)
            self.assertEqual(json.loads(process.stderr)["error"], error)
            return None
        self.assertEqual(process.returncode, 0, process.stderr)
        return json.loads(process.stdout)

    def approve_source(self, repo, commit):
        request = self.cli("operator", "scope", "propose", repo, commit)
        reviewed = self.cli("reviewer", "scope", "review", request["id"])
        self.assertEqual(reviewed["digest"], request["digest"])
        return self.cli("reviewer", "scope", "approve", request["id"], reviewed["digest"])["approvalId"]

    def publish(self, proposal):
        reviewed = self.cli("operator", "knowledge", "review", proposal)
        self.cli("publisher", "knowledge", "publish", proposal, error="APPROVAL_REQUIRED")
        self.cli("reviewer", "knowledge", "approve", proposal, reviewed["digest"])
        return self.cli("publisher", "knowledge", "publish", proposal)

    def test_cli_onboards_publishes_refreshes_and_rolls_back(self):
        self.cli("guest", "setup", error="AUTHENTICATION_REQUIRED")
        self.cli("operator", "setup", "--non-interactive", error="NEEDS_INPUT")
        self.assertFalse((self.workspace / "config" / "scope.json").exists())
        manifest = self.root / "manifest.json"
        self.write(manifest, {
            "appCodes": [{"id": "appcode:shared", "code": "001"}],
            "journeys": [{"id": f"journey:{i}", "name": i, "discoveryRefs": [f"discovery:{i}"]}
                         for i in ("alpha", "beta")],
            "discoveries": [{"id": f"discovery:{i}", "name": i, "appCodeRefs": ["appcode:shared"]}
                            for i in ("alpha", "beta")],
            "applications": [{"id": f"app:{name}", "name": name, "appCodeId": "appcode:shared"}
                             for name in ("consumer", "provider")],
            "repositories": [{"id": f"repo:{name}", "name": name, "appCodeId": "appcode:shared"}
                             for name in ("consumer", "provider")],
            "modules": [{"id": f"module:{name}", "name": name, "applicationId": f"app:{name}",
                         "repositoryId": f"repo:{name}", "sourcePath": "."} for name in ("consumer", "provider")],
            "repositoryDiscovery": {"provider": "github", "host": "github.com", "organization": "sample",
                                    "delimiter": "-", "caseSensitive": True},
            "providerMappings": [{"serviceKey": "switch-provider", "applicationId": "app:provider"}],
        })
        request = self.cli("operator", "setup", "--manifest", manifest, "--non-interactive")
        self.cli("operator", "registry", "approve", request["id"], request["digest"], error="ACCESS_DENIED")
        self.cli("reviewer", "registry", "review", request["id"])
        self.cli("reviewer", "registry", "approve", request["id"], request["digest"])
        approvals, commits = [], {}
        discovery = self.cli("operator", "discover", "repositories", "--app-code", "001")
        self.assertEqual({row["disposition"] for row in discovery["repositories"]}, {"candidate"})
        for name in ("consumer", "provider"):
            root = self.root / name
            commits[name] = _fixture_git(root, name)
            self.cli("operator", "scope", "bind", "repo:" + name, root)
            approvals.append(self.approve_source("repo:" + name, commits[name]))
        plan = self.cli("operator", "ingest", "plan", *approvals, "--mode", "deterministic")
        staged = self.cli("operator", "ingest", "next", plan["id"], *approvals)["jobs"][0]
        alternative = self.cli("operator", "ingest", "plan", approvals[0], "--mode", "deterministic",
                               "--max-files", 400)
        other = self.cli("operator", "ingest", "next", alternative["id"], approvals[0])["jobs"][0]
        reviewed_other = self.cli("operator", "knowledge", "review", other["proposalId"])
        self.cli("reviewer", "knowledge", "approve", other["proposalId"], reviewed_other["digest"])
        review = self.cli("operator", "knowledge", "review", staged["proposalId"])
        self.assertTrue(review["unresolvedReferences"])
        initial = self.publish(staged["proposalId"])
        self.cli("publisher", "knowledge", "publish", other["proposalId"], error="STALE_BASE")
        self.cli("reviewer", "knowledge", "reject", other["proposalId"])
        rejected = self.cli("operator", "ingest", "next", alternative["id"], approvals[0])["jobs"][0]
        self.assertEqual(rejected["state"], "REJECTED")
        self.assertEqual(self.cli("operator", "ingest", "status", plan["id"])["jobs"][0]["state"],
                         "AWAITING_APPROVAL")
        next_job = self.cli("operator", "ingest", "next", plan["id"], *approvals)["jobs"][1]
        self.publish(next_job["proposalId"])
        self.assertTrue(self.cli("reader", "search", "/eligibility", "--kind", "APIOperation")["items"])
        self.assertTrue(self.cli("reader", "engineering", "app:consumer", "--category", "build")["items"])
        context = self.cli("reader", "context", "resolve", "discovery:alpha", "app:consumer",
                           "--engineering-category", "delivery")
        self.assertTrue(context["engineering"])
        self.assertTrue(context["evidence"])
        self.assertEqual(self.cli("reader", "context", "request", "discovery:alpha", "refresh")["status"], "REQUESTED")
        output = self.root / "explorer.html"
        self.cli("reader", "explore", "journey:alpha", "journey:beta", "--output", output)
        self.assertIn("journey:beta", output.read_text(encoding="utf-8"))

        root = self.root / "provider"
        source = root / PROVIDER
        source.write_text(source.read_text(encoding="utf-8").replace('"/eligibility"', '"/assessment"'),
                          encoding="utf-8")
        git(root, "commit", "-am", "Change fixture endpoint")
        approval = self.approve_source("repo:provider", git(root, "rev-parse", "HEAD"))
        plan = self.cli("operator", "refresh", "plan", approval, commits["provider"], "--mode", "deterministic")
        self.assertTrue(plan["refresh"]["requiresReview"])
        staged = self.cli("operator", "refresh", "run", plan["id"], approval)["jobs"][0]
        self.publish(staged["proposalId"])
        self.assertTrue(self.cli("reader", "search", "/assessment", "--kind", "APIOperation")["items"])
        rollback = self.cli("operator", "rollback", "propose", initial["revision"])
        result = self.publish(rollback["id"])
        self.assertEqual(result["revision"], initial["revision"])
        self.assertEqual(self.cli("operator", "history")[0]["kind"], "rollback")

        shared = self.root / "new-journey.json"
        self.write(shared, {"journeys": [{"id": "journey:third", "name": "Third", "discoveryRefs": ["discovery:alpha"]}]})
        request = self.cli("operator", "setup", "--manifest", shared)
        self.cli("reviewer", "registry", "approve", request["id"], request["digest"])
        approval = self.approve_source("repo:consumer", commits["consumer"])
        plan = self.cli("operator", "ingest", "plan", approval, "--mode", "deterministic")
        job = self.cli("operator", "ingest", "next", plan["id"], approval)["jobs"][0]
        self.assertEqual(job["execution"]["operation"], "reuse")
        self.publish(job["proposalId"])
        self.assertTrue(self.cli("reader", "expand", "journey:third"))

    def test_cli_handles_unrelated_repository_and_invalid_binding(self):
        manifest = self.root / "different-domain.json"
        self.write(manifest, {
            "appCodes": [{"id": "appcode:green", "code": "498"}],
            "applications": [{"id": "app:plants", "name": "Plants", "appCodeId": "appcode:green"}],
            "repositories": [{"id": "repo:garden", "name": "Garden", "appCodeId": "appcode:green"}],
        })
        request = self.cli("operator", "setup", "--manifest", manifest)
        self.cli("reviewer", "registry", "approve", request["id"], request["digest"])
        root = self.root / "plants"
        root.mkdir()
        (root / "inventory.py").write_text(
            'from fastapi import FastAPI\napp = FastAPI()\n@app.get("/plants")\ndef plants(): return []\n',
            encoding="utf-8")
        git(root, "init", "--quiet")
        git(root, "config", "user.name", "Fixture")
        git(root, "config", "user.email", "fixture@example.invalid")
        git(root, "config", "core.autocrlf", "false")
        git(root, "config", "commit.gpgsign", "false")
        git(root, "config", "core.hooksPath", str(self.root / "disabled-hooks"))
        git(root, "add", ".")
        git(root, "commit", "--quiet", "-m", "Garden fixture")
        self.cli("reader", "scope", "bind", "repo:garden", root, error="ACCESS_DENIED")
        self.cli("operator", "scope", "bind", "repo:garden", self.root / "no-such-directory")
        approval = self.approve_source("repo:garden", git(root, "rev-parse", "HEAD"))
        self.cli("operator", "ingest", "plan", approval, error="NEEDS_INPUT")
        cancelled = self.cli("operator", "ingest", "plan", approval, "--mode", "deterministic", "--max-files", 5)
        stopped, = self.cli("operator", "ingest", "resume", cancelled["id"], "repo:garden", "--action", "cancel")["jobs"]
        self.assertEqual(stopped["state"], "CANCELLED")
        plan = self.cli("operator", "ingest", "plan", approval, "--mode", "deterministic")
        failed, = self.cli("operator", "ingest", "next", plan["id"], approval)["jobs"]
        self.assertEqual(failed["diagnostic"], "SOURCE_NOT_FOUND")
        self.cli("operator", "scope", "bind", "repo:garden", root)
        self.cli("operator", "ingest", "resume", plan["id"], "repo:garden")
        pending, = self.cli("operator", "ingest", "next", plan["id"], approval)["jobs"]
        self.assertEqual(pending["state"], "AWAITING_APPROVAL", pending.get("diagnostic"))
        self.publish(pending["proposalId"])
        self.assertTrue(self.cli("reader", "search", "/plants", "--kind", "APIOperation")["items"])
        self.assertFalse(self.cli("reader", "search", "/accounts", "--kind", "APIOperation")["items"])
