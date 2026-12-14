"""Exercise the CLI through distinct authenticated processes and a clean workspace."""

import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from kge_v5.__main__ import Commands
from kge_v5.agents import RoleAdapter
from kge_v5.cli_host import LocalHost
from kge_v5.execution import AdapterFactory
from kge_v5.graph.conditional_http import literal_service_key
from kge_v5.graph.publication import RevisionStore
from kge_v5.orchestration.direct_http_profile import ExactDirectHttp, SyntheticDirectHttp
from kge_v5.providers.local_http_qualification import NativePetclinicHttp, PETCLINIC_OBJECTIVE
from kge_v5.acquisition.extraction import extract_snapshot
from kge_v5.sources.registry import RegistryError
from test_direct_angular_http import CLIENT, SERVER
from test_end_to_end import PROVIDER, _fixture_git
from test_source import git


class CliTests(unittest.TestCase):
    def test_synthetic_direct_http_rejects_real_origin_and_known_real_tree(self):
        enrollment = {"version": 1, "callerPath": "catalog.service.ts", "objective": "Trace a lookup.",
                      "serviceKey": literal_service_key("localhost", 8080), "limits": {"maxFiles": 30, "timeout": 30}}
        for name, commit, tree in (("caller", "a" * 40, "b" * 40), ("provider", "c" * 40, "d" * 40)):
            enrollment[name] = {"repositoryId": f"repo:{name}", "commit": commit, "tree": tree,
                                "origin": f"https://fixture.invalid/catalog/{name}.git"}
        config = json.loads(self.host.read_text())
        caller = enrollment["caller"]
        for override in ({"origin": "https://github.com/InigoSanz/TFM-Frontend.git"},
                         {"tree": "68200cb41c3edd52e958de53dda11ad004035b41"}):
            with self.subTest(override=override):
                config["syntheticDirectHttp"] = {**enrollment, "caller": {**caller, **override}}
                self.write(self.host, config)
                self.cli("operator", "guide", "status", "session:" + "0" * 64, error="INVALID_LOCAL_HTTP_PROFILE")

    def test_synthetic_direct_http_requires_paired_review_across_processes(self):
        self._paired_direct_http_replay(exact=False)

    def test_exact_direct_http_inventory_is_bound_across_processes(self):
        self._paired_direct_http_replay(exact=True)

    def test_native_browser_workflow(self):
        self._paired_direct_http_replay(exact=False, browser_pilot=True)

    def test_native_workspace_starts_and_finishes_in_browser(self):
        self._paired_direct_http_replay(exact=False, browser_pilot=True, workspace_entry=True)

    def test_exact_native_workspace_uses_reviewed_inventory(self):
        self._paired_direct_http_replay(exact=True, browser_pilot=True, workspace_entry=True)

    def test_native_workspace_unconfirmed_creation_withholds_restart(self):
        self.native_workspace_unresolved = True
        self._paired_direct_http_replay(exact=False, browser_pilot=True, workspace_entry=True)

    def test_native_browser_confirms_only_its_recorded_failure(self):
        self.native_failure_origin = "browser"
        self._paired_direct_http_replay(exact=False, browser_pilot=True)

    def test_native_browser_withholds_an_interleaved_failure(self):
        self.native_failure_origin = "interleaved"
        self._paired_direct_http_replay(exact=False, browser_pilot=True)

    def _paired_direct_http_replay(self, *, exact, browser_pilot=False, workspace_entry=False):
        self.native_transport_trap = True
        config = json.loads(self.host.read_text())
        enterprise = config["enterpriseId"]
        operator = config["principals"]["operator"]["grants"]
        reviewer = config["principals"]["reviewer"]["grants"]
        reader = config["principals"]["reader"]["grants"]
        client, server = "repo:catalog-ui", "repo:catalog-api"
        prior = "repo:prior"
        mapping = {"serviceKey": literal_service_key("localhost", 8080), "repositoryId": server}
        registry = self.root / "registry.json"

        def approve_registry(mappings):
            self.write(registry, {"repositories": [{"id": repo, "name": repo} for repo in (client, server, prior)],
                                  "providerMappings": mappings})
            change = self.cli("operator", "setup", "--manifest", registry, "--non-interactive")
            self.cli("reviewer", "registry", "approve", change["id"], change["digest"])

        approve_registry([mapping] if exact or browser_pilot else [])
        prior_root = self.root / "previous"
        prior_commit = _fixture_git(prior_root, "provider")
        self.cli("operator", "scope", "bind", prior, prior_root)
        prior_approval = self.approve_source(prior, prior_commit)
        manifest = self.root / "intake.json"
        self.write(manifest, {"mode": "deterministic", "sources": [{"repositoryId": prior, "location": str(prior_root)}]})
        if workspace_entry:
            prior_plan = self.cli("operator", "ingest", "plan", prior_approval, "--mode", "deterministic")
            staged, = self.cli("operator", "ingest", "next", prior_plan["id"], prior_approval)["jobs"]
        else:
            session = self.cli("operator", "guide", "start", "--manifest", manifest)["id"]
            ready = self.cli("operator", "guide", "preflight", session, prior_approval)
            staged = self.cli("operator", "guide", "run", session, ready["planDigest"])
        prior_publication = self.publish(staged["proposalId"])
        store = RevisionStore(self.root / "state" / "publication", enterprise)
        active = store._pointer()

        client_path = "catalog.service.ts"
        extents = (("caller", client, client_path, "\n\n" + CLIENT.replace("Unit", "Volume").replace("/units", "/volumes")),
                   ("provider", server, "VolumeController.java",
                    "\n" + SERVER.replace("Unit", "Volume").replace("/units", "/volumes")))
        enrollment = {"version": 1, "callerPath": client_path, "objective": "Trace one volume lookup.",
                      "serviceKey": mapping["serviceKey"], "limits": {"maxFiles": 50, "timeout": 30}}
        inventory = {"version": 1, "mode": "native-only-proposed",
                     "mapping": {"target": "backend", "serviceKey": mapping["serviceKey"]}}
        approvals, sources = [], []
        for role, repo, path, source in extents:
            checkout = self.root / role
            checkout.mkdir()
            (checkout / path).write_text(source, encoding="utf-8", newline="\n")
            origin = f"https://fixture.invalid/catalog/{role}.git"
            git(checkout, "init", "--quiet", "--object-format=sha1")
            git(checkout, "config", "core.autocrlf", "false")
            git(checkout, "config", "core.hooksPath", str(self.root / "disabled-hooks"))
            git(checkout, "config", "user.name", "Fixture")
            git(checkout, "config", "user.email", "fixture@example.invalid")
            git(checkout, "config", "remote.origin.url", origin)
            if exact:
                (checkout / "outside.txt").write_bytes(b"OUTSIDE THE REVIEWED CONTENT")
                if role == "provider":
                    self.forbidden_fixture_value = "fabricated-only-spring-marker"
                    support = f'package example;\nclass Support {{ String password = "{self.forbidden_fixture_value}"; }}\n'
                    (checkout / "Support.java").write_bytes(support.encode())
                exclusions = {"notes.pdf", "appendix.docx"} if role == "caller" else {"notes.pdf"}
                for name in exclusions:
                    (checkout / name).write_bytes(b"x" * (1024 * 1024 + 1))
                if role == "caller":
                    for index in range(106):
                        (checkout / f"metadata-{index:03}.txt").write_bytes(b"metadata only")
            git(checkout, "add", "--", ".")
            env = {**os.environ, "GIT_AUTHOR_DATE": "2025-01-01T00:00:00Z",
                   "GIT_COMMITTER_DATE": "2025-01-01T00:00:00Z"}
            subprocess.run(["git", "-C", str(checkout), "-c", "commit.gpgsign=false", "commit", "--quiet",
                            "-m", "Fixture"], env=env, check=True)
            commit = git(checkout, "rev-parse", "HEAD")
            enrollment[role] = {"repositoryId": repo, "origin": origin, "commit": commit,
                                "tree": git(checkout, "rev-parse", "HEAD^{tree}")}
            if exact:
                rows = []
                for line in git(checkout, "ls-tree", "-r", "-l", "HEAD").splitlines():
                    header, filename = line.split("\t")
                    _, _, blob, size = header.split()
                    rows.append({"path": filename, "gitObject": blob, "bytes": int(size)})
                contents = [row for row in rows if row["path"] == path or row["path"] == "Support.java"]
                meta = [row for row in rows if row["path"] not in exclusions]
                inventory["frontend" if role == "caller" else "backend"] = {
                    **{key: enrollment[role][key] for key in ("commit", "origin", "tree")},
                    "baselineContents": contents, "proofContents": contents, "decisive": {"path": path},
                    "excluded": [row for row in rows if row["path"] in exclusions],
                    "inventory": {"files": len(meta), "bytes": sum(row["bytes"] for row in meta)},
                    "contentUpperBound": {"files": len(contents), "bytes": sum(row["bytes"] for row in contents)},
                }
            self.cli("operator", "scope", "bind", repo, checkout, "--expected-origin", origin)
            approvals.append(self.approve_source(repo, commit))
            sources.append({"repositoryId": repo, "location": origin, "commit": commit})
        if exact:
            inventory_path = self.root / "reviewed-inventory.json"
            self.write(inventory_path, inventory)
            original_inventory = inventory_path.read_bytes()
            self.exact_inventory_digest = hashlib.sha256(original_inventory).hexdigest()
            self.exact_blob_ids = {row["gitObject"] for side in ("frontend", "backend")
                                   for row in inventory[side]["baselineContents"]}
            exact_host = {"version": 1, "callerRepositoryId": client, "providerRepositoryId": server,
                          "objective": enrollment["objective"], "inventoryPath": str(inventory_path)}
            config["getabreakExactHttp"] = exact_host
            self.synthetic_workspace_enrollment = enrollment
            with patch("kge_v5.orchestration.direct_http_profile._EXACT_INVENTORY_DIGEST", self.exact_inventory_digest):
                profile = ExactDirectHttp.from_host(enterprise, exact_host)
        else:
            profile = SyntheticDirectHttp.from_host(enterprise, enrollment)
            config["syntheticDirectHttp"] = enrollment
        operator["qualify_guided_http"] = [[*pair, profile.digest] for pair in (profile.caller, profile.provider)]
        reviewer.update(review_native_http_selection=True, approve_native_http_selection=True)
        reader["query_reference_state"] = True
        self.write(self.host, config)
        self.write(manifest, {"mode": "deterministic", "profile": profile.profile, "sources": sources,
                              "objective": profile.objective, "limits": {"maxFiles": profile.max_files,
                                                                        "timeout": profile.timeout},
                              "knowledgeRequirements": [{"repositoryId": client, "category": "call", "format": ".ts"}]})

        def start():
            return self.cli("operator", "guide", "start", "--manifest", manifest)["id"]

        if browser_pilot:
            from native_browser_replay import replay

            replay(self, config, None if workspace_entry else start(), approvals, prior_publication)
            return

        def preflight(session):
            result = self.cli("operator", "guide", "preflight", session, *approvals)
            self.assertTrue(result["readyForGeneration"], result)
            if exact:
                self.assertEqual({job["reviewedInventoryDigest"] for job in result["jobs"]},
                                 {self.exact_inventory_digest})
                caller_job, = [job for job in result["jobs"] if job["repositoryId"] == client]
                self.assertEqual(caller_job["inventory"]["files"], 108)
                self.assertIs(caller_job["inventory"]["truncated"], hasattr(self, "cli_checkout"))
            return result["planDigest"]

        incomplete = start()
        missing = self.cli("operator", "guide", "preflight", incomplete, approvals[0])
        self.assertFalse(missing["readyForGeneration"])
        if not exact:
            unmapped_plan = preflight(incomplete)
            self.cli("operator", "guide", "prepare-native", incomplete, unmapped_plan, error="HTTP_CALLER_UNPROVED")
            approve_registry([mapping])
            self.cli("operator", "guide", "prepare-native", incomplete, unmapped_plan, error="PLAN_STALE")
            approvals = [self.approve_source(row["repositoryId"], row["commit"]) for row in sources]
        denied = start()
        read_grant = operator["read_local_source"]
        operator["read_local_source"] = [[client]]
        self.write(self.host, config)
        denied_plan = self.cli("operator", "guide", "preflight", denied, *approvals)
        self.assertFalse(denied_plan["readyForGeneration"])
        operator["read_local_source"] = read_grant
        self.write(self.host, config)
        stopped_engine = os.environ.get("KGE_STOPPED_BASELINE") if exact else None
        if stopped_engine:
            self.cli_checkout = Path(stopped_engine).resolve()
            try:
                session = start()
                plan = preflight(session)
                stopped_status = self.cli("operator", "guide", "status", session)
                self.assertEqual(stopped_status["state"], "PLAN_REVIEW")
                self.cli("operator", "guide", "prepare-native", session, plan, error="GUIDED_HTTP_SCOPE_MISMATCH")
                self.assertEqual(self.cli("operator", "guide", "status", session), stopped_status)
                self.assertFalse(list((store.verification_ledger.directory / "native-call-request").glob("*.json")))
            finally:
                del self.cli_checkout
            self.assertEqual(self.cli("operator", "guide", "status", session), stopped_status)
            self.assertEqual(store._pointer(), active)
        else:
            session = start()
            plan = preflight(session)
        prepare = "guide", "prepare-native", session, plan
        request = self.cli("operator", *prepare)
        self.assertEqual((request["sessionId"], request["planDigest"]), (session, plan))
        self.assertEqual(self.cli("operator", *prepare), request)
        if exact:
            self.assertEqual(request["reviewedInventoryDigest"], self.exact_inventory_digest)
            for repo, side in ((client, "frontend"), (server, "backend")):
                usage = request["contentUsage"][repo]
                self.assertGreater(usage["reads"], 1)
                self.assertGreater(usage["rawBytes"], inventory[side]["contentUpperBound"]["bytes"])
            self.cli("operator", "guide", "structure", session, approvals[0], error="GUIDED_HTTP_SCOPE_MISMATCH")
        choice, = request["candidates"]
        self.assertEqual((choice["callerRoute"], choice["providerRoute"]), ("/volumes/{unit}", "/volumes/{unit-id}"))
        self.assertEqual((choice["caller"], choice["handler"]), ("VolumeService.fetch", "getVolume"))
        self.assertEqual({row["repositoryId"] for row in choice["citations"]}, {client, server})
        self.assertEqual(request["baseRevision"], prior_publication["revision"])
        self.assertEqual(request["profileDigest"], profile.digest)
        self.cli("reader", "guide", "review-native", request["id"], error="ACCESS_DENIED")
        reviewed = self.cli("reviewer", "guide", "review-native", request["id"])
        self.assertEqual(reviewed["digest"], request["digest"])
        approve = "guide", "approve-native", request["id"]
        self.cli("operator", *approve, reviewed["digest"], choice["id"], error="ACCESS_DENIED")
        self.cli("reviewer", *approve, "0" * 64, choice["id"], error="APPROVAL_MISMATCH")
        approval = self.cli("reviewer", *approve, reviewed["digest"], choice["id"])["approvalId"]
        run = "guide", "run", session, plan
        self.cli("operator", *run, "--repository", server, error="APPROVAL_REQUIRED")
        other_session = start()
        self.cli("operator", "guide", "run", other_session, preflight(other_session), "--native-approval", approval,
                 error="APPROVAL_MISMATCH")
        partial = self.cli("operator", *run, "--repository", server, "--native-approval", approval)
        self.assertEqual(set(partial["completed"]), {server})
        self.assertNotIn("proposalId", partial)
        reviewer["approve_native_http_selection"] = False
        self.write(self.host, config)
        resume = (*run, "--repository", client, "--native-approval", approval)
        self.cli("operator", *resume, error="ACCESS_DENIED")
        self.assertEqual(store._pointer(), active)
        reviewer["approve_native_http_selection"] = True
        self.write(self.host, config)
        if exact:
            inventory_path.write_bytes(original_inventory + b"\n")
            self.cli("operator", *resume, error="REVIEWED_INVENTORY_MISMATCH")
            self.assertEqual(store._pointer(), active)
            inventory_path.write_bytes(original_inventory)
        staged = self.cli("operator", *resume)
        self.assertEqual(store._pointer(), active)
        proposal = staged["proposalId"]
        reviewed = self.cli("operator", "knowledge", "review", proposal)
        self.cli("publisher", "knowledge", "publish", proposal, error="APPROVAL_REQUIRED")
        self.cli("reviewer", "knowledge", "approve", proposal, reviewed["digest"])
        reviewer["approve_native_http_selection"] = False
        self.write(self.host, config)
        self.cli("publisher", "knowledge", "publish", proposal, error="PLAN_STALE")
        self.assertEqual(store._pointer(), active)
        reviewer["approve_native_http_selection"] = True
        self.write(self.host, config)
        publication = self.cli("publisher", "knowledge", "publish", proposal)
        graph = store._graph(publication["revision"])
        binding = choice["binding"]
        self.assertEqual(graph["bindings"][binding["id"]], binding)
        caller = graph["assertions"][binding["assertionId"]]["from"]
        handler, = [edge["to"] for edge in graph["assertions"].values()
                    if edge["from"] == binding["apiId"] and edge["type"] == "HANDLED_BY"]
        collection, = [item["id"] for item in graph["concepts"].values()
                       if item["kind"] == "APIOperation" and item["properties"].get("path") == "/volumes"]
        self.native_graph_only = True
        forward = ("traverse", caller, "--target", handler)
        for query in (forward, ("traverse", handler, "--target", caller, "--direction", "incoming")):
            self.assertFalse(self.cli("reader", *query)["paths"])
            trace, = self.cli("reader", *query, "--include-conditional")["paths"]
            resolution, = trace["resolutions"]
            self.assertEqual(resolution["bindingId"], binding["id"])
            self.assertEqual(resolution["conditions"]["segment"],
                             {"alphabet": "[A-Za-z0-9_-]", "minimum": 1, "maximum": 64})
            self.assertCountEqual(resolution["evidenceIds"], binding["evidenceIds"])
        self.assertFalse(self.cli("reader", "traverse", caller, "--target", collection, "--include-conditional")["paths"])
        reader["query_binding"] = False
        self.write(self.host, config)
        self.assertFalse(self.cli("reader", *forward, "--include-conditional")["paths"])
        if exact:
            for stored in (self.root / "state").rglob("*.json"):
                self.assertNotIn(self.forbidden_fixture_value.encode(), stored.read_bytes(), stored.name)
        reader["query_binding"] = True
        decisive = next(row["id"] for row in choice["citations"] if row["repositoryId"] == server)
        reader["query_evidence"] = [[publication["revision"], key] for key in graph["evidence"]
                                    if key != decisive]
        self.write(self.host, config)
        self.assertFalse(self.cli("reader", *forward, "--include-conditional")["paths"])

    def test_pinned_native_petclinic_requires_exact_review_across_processes(self):
        pins = os.environ.get("KGE_PETCLINIC_PINS")
        if not pins:
            self.skipTest("KGE_PETCLINIC_PINS is required for exact offline replay")
        config = json.loads(self.host.read_text())
        client, server = "repo:angular", "repo:rest"
        enrollment = {"callerRepositoryId": client, "providerRepositoryId": server}
        profile = NativePetclinicHttp.from_host(config["enterpriseId"], enrollment)
        config["petclinicNativeHttp"] = enrollment
        config["principals"]["operator"]["grants"]["qualify_guided_http"] = [list(profile.caller), list(profile.provider)]
        config["principals"]["reviewer"]["grants"].update(review_native_http_selection=True,
                                                         approve_native_http_selection=True)
        config["principals"]["reader"]["grants"].update(query_reference_state=True, explorer_reference_state=True)
        self.write(self.host, config)
        self.native_transport_trap = True
        scope = self.root / "native-registry.json"
        baseline_repo = "repo:prior"
        self.write(scope, {"repositories": [{"id": key, "name": key} for key in (client, server, baseline_repo)],
                           "providerMappings": [{"serviceKey": "http-" + hashlib.sha256(
                               b"http://localhost:9966/petclinic/api/").hexdigest(), "repositoryId": server}]})
        registration = self.cli("operator", "setup", "--manifest", scope, "--non-interactive")
        self.cli("reviewer", "registry", "approve", registration["id"], registration["digest"])
        baseline_root = self.root / "baseline"
        baseline_pin = _fixture_git(baseline_root, "provider")
        self.cli("operator", "scope", "bind", baseline_repo, baseline_root)
        baseline_approval = self.approve_source(baseline_repo, baseline_pin)
        manifest = self.root / "native-intake.json"
        self.write(manifest, {"mode": "deterministic",
                              "sources": [{"repositoryId": baseline_repo, "location": str(baseline_root)}]})
        baseline_id = self.cli("operator", "guide", "start", "--manifest", manifest)["id"]
        baseline_digest = self.cli("operator", "guide", "preflight", baseline_id, baseline_approval)["planDigest"]
        staged = self.cli("operator", "guide", "run", baseline_id, baseline_digest)
        active = self.publish(staged["proposalId"])
        sources, approvals = [], []
        for (repo, pin), name, origin in ((profile.caller, "angular", profile.caller_origin),
                                          (profile.provider, "rest", profile.provider_origin)):
            checkout = self.root / name
            shutil.copytree(Path(pins).resolve() / name, checkout)
            self.assertEqual(git(checkout, "rev-parse", "HEAD"), pin)
            git(checkout, "config", "--local", "remote.origin.url", origin)
            self.cli("operator", "scope", "bind", repo, checkout, "--expected-origin", origin)
            approvals.append(self.approve_source(repo, pin))
            sources.append({"repositoryId": repo, "commit": pin, "location": origin})
        intake = {"mode": "deterministic", "sources": sources, "objective": PETCLINIC_OBJECTIVE,
                  "knowledgeRequirements": [{"repositoryId": client, "category": "call", "format": ".ts"}]}
        self.write(manifest, {**intake, "profile": profile.profile})
        session = self.cli("operator", "guide", "start", "--manifest", manifest)["id"]
        ready = self.cli("operator", "guide", "preflight", session, *approvals)
        self.assertTrue(ready["readyForGeneration"], ready)
        digest = ready["planDigest"]
        store = RevisionStore(self.root / "state" / "publication", config["enterpriseId"])
        self.assertEqual(store._pointer(), active)
        guide_run = "guide", "run", session, digest
        self.cli("operator", *guide_run, "--repository", client, error="APPROVAL_REQUIRED")
        request = self.cli("operator", "guide", "prepare-native", session, digest)
        self.assertEqual(request, self.cli("operator", "guide", "prepare-native", session, digest))
        self.assertEqual(request["objective"], PETCLINIC_OBJECTIVE)
        choice, = request["candidates"]
        self.assertEqual([row["id"] for row in choice["citations"]], choice["evidenceIds"])
        self.cli("reader", "guide", "review-native", request["id"], error="ACCESS_DENIED")
        self.assertEqual(request["digest"], self.cli("reviewer", "guide", "review-native", request["id"])["digest"])
        decision = "guide", "approve-native", request["id"]
        self.cli("operator", *decision, request["digest"], choice["id"], error="ACCESS_DENIED")
        self.cli("reviewer", *decision, request["digest"], "native-call:" + "0" * 64, error="APPROVAL_MISMATCH")
        self.cli("reviewer", *decision, "0" * 64, choice["id"], error="APPROVAL_MISMATCH")
        approval = self.cli("reviewer", *decision, request["digest"], choice["id"])["approvalId"]
        self.cli("operator", *guide_run, "--repository", server)
        self.cli("operator", *guide_run, "--repository", client, "--native-approval", "native-call-approval:" + "0" * 64,
                 error="VERIFICATION_REQUIRED")
        config["principals"]["reviewer"]["grants"]["approve_native_http_selection"] = False
        self.write(self.host, config)
        approved_run = (*guide_run, "--repository", client, "--native-approval", approval)
        self.cli("operator", *approved_run, error="ACCESS_DENIED")
        self.assertEqual(store._pointer(), active)
        config["principals"]["reviewer"]["grants"]["approve_native_http_selection"] = True
        self.write(self.host, config)
        staged = self.cli("operator", *approved_run)
        proof = store._proposal(staged["proposalId"])["contributions"][client]["guidedHttpProof"]
        self.assertEqual((proof["mode"], proof["selectionApproval"]), ("native-operator-reviewed", approval))
        self.assertEqual(store._pointer(), active)
        publication = self.publish(staged["proposalId"])
        graph = store._graph(publication["revision"])
        invocation, = [row for row in graph["assertions"].values() if row.get("angularHttpCaller") == 1]
        binding, = [row for row in graph["bindings"].values() if row["referenceId"] == invocation["to"]]
        handler, = [row for row in graph["assertions"].values()
                    if row["from"] == binding["apiId"] and row["type"] == "HANDLED_BY"]
        self.native_graph_only = True
        for start, end, direction in ((invocation["from"], handler["to"], "outgoing"),
                                      (handler["to"], invocation["from"], "incoming")):
            trace = self.cli("reader", "traverse", start, "--target", end, "--direction", direction,
                             "--type", "INVOKES", "--type", "HANDLED_BY")
            self.assertEqual(len(trace["paths"]), 1)
        export = self.root / "native-pilot.html"
        self.cli("reader", "explore", invocation["from"], invocation["to"], binding["apiId"], handler["to"],
                 "--output", export)
        exported = re.search(r'id="explorer-data" type="application/json">([^<]*)</script>',
                             export.read_text(encoding="utf-8"))
        payload = json.loads(exported[1])
        self.assertEqual(payload["revision"], publication["revision"])
        self.assertEqual(payload["proof"][invocation["id"]]["selectionMode"], "native-operator-reviewed")
        self.assertNotIn("properties", payload["proof"][invocation["id"]])
        self.assertNotIn(approval, exported[1])
        print(f"Native CLI Petclinic {publication['revision']}, reader export sha256 {hashlib.sha256(export.read_bytes()).hexdigest()}")

    def test_acquisition_objective_review_and_governed_publication_assessment(self):
        root = self.root / "acquisition-source"
        commit = _fixture_git(root, "provider")
        repo = "repo:acquisition"
        manifest = self.root / "objective.json"
        sources = [{"repositoryId": repo, "location": str(root)}]
        self.write(manifest, {"sources": sources, "objective": "Describe repository architecture",
                              "mode": "deterministic"})
        draft = self.cli("operator", "guide", "start", "--manifest", manifest)
        session = draft["id"]
        objective = draft["objectiveInterpretation"]
        self.assertEqual(objective["status"], "PROPOSED")
        self.assertEqual(len(objective["categories"]), 6)
        self.cli("operator", "guide", "resume", session, "--objective-review", "wrong",
                 error="OBJECTIVE_REVIEW_MISMATCH")
        reviewed = self.cli("operator", "guide", "resume", session, "--objective-review", objective["reviewDigest"])
        self.assertEqual(reviewed["objectiveInterpretation"]["status"], "REVIEWED")
        registration = self.cli("operator", "guide", "registry", session)
        self.cli("reviewer", "registry", "approve", registration["id"], registration["digest"])
        self.cli("operator", "scope", "bind", repo, root)
        missing = self.cli("operator", "guide", "preflight", session)
        self.assertIn("SOURCE_AUTHORIZATION_REQUIRED", missing["objectiveReadiness"]["reasons"])
        approval = self.approve_source(repo, commit)
        profile = self.cli("operator", "guide", "preflight", session, approval)
        self.assertTrue(profile["readyForGeneration"])
        self.assertEqual(profile["objectiveReadiness"]["assessedRequirements"], 6)
        self.write(manifest, {"knowledgeRequirements": [
            {"repositoryId": repo, "category": "api"},
            {"repositoryId": repo, "category": "runtime", "required": False},
            {"repositoryId": repo, "category": "delivery", "deferred": True},
            {"repositoryId": repo, "category": "configuration"},
        ]})
        self.cli("operator", "guide", "resume", session, "--manifest", manifest)
        plan = self.cli("operator", "guide", "preflight", session, approval)
        self.assertTrue(plan["readyForGeneration"])
        self.assertIn("REQUIRED_REQUIREMENT_DEFERRED", plan["objectiveReadiness"]["reasons"])
        planned = self.cli("operator", "guide", "assess", session)
        self.assertEqual(planned["status"], "PLANNED")
        staged = self.cli("operator", "guide", "run", session, plan["planDigest"])
        inspected = self.cli("operator", "guide", "assess", session)
        self.assertEqual(inspected["status"], "INSPECTED")
        self.assertTrue(all("evidenceIds" not in item for item in inspected["requirements"]))
        publication = self.publish(staged["proposalId"])
        assessment = self.cli("operator", "guide", "assess", session)
        self.assertEqual(assessment["publication"]["revision"], publication["revision"])
        rows = {row["category"]: row for row in assessment["requirements"]}
        self.assertEqual(rows["api"]["observation"], "VERIFIED_POSITIVE")
        self.assertTrue(rows["api"]["evidenceIds"])
        self.assertEqual(rows["runtime"]["status"], "UNSUPPORTED")
        self.assertFalse(rows["runtime"]["required"])
        self.assertEqual(rows["delivery"]["status"], "DEFERRED")
        self.assertEqual(assessment["completeness"], "PARTIAL")
        self.assertIn(rows["delivery"]["requirementId"], assessment["openRequiredRequirementIds"])
        self.assertNotIn(rows["runtime"]["requirementId"], assessment["openRequiredRequirementIds"])
        self.cli("reader", "guide", "assess", session, error="ACCESS_DENIED")
        self.write(manifest, {"sources": sources, "mode": "deterministic"})
        followup = self.cli("operator", "guide", "start", "--manifest", manifest)["id"]
        reusable = self.cli("operator", "guide", "preflight", followup, approval)
        self.assertEqual(reusable["jobs"][0]["action"], "REUSE")
        with patch.dict(os.environ, {"KGE_ACCESS_TOKEN": self.tokens["operator"]}):
            commands = Commands(LocalHost(json.loads(self.host.read_text()), self.workspace))
        def partial_extraction(reader, **options):
            return extract_snapshot(reader, **{**options, "paths": ()})

        with (patch("kge_v5.orchestration.lifecycle.mechanism_fingerprint", return_value="changed-contract"),
              patch("kge_v5.orchestration.runtime.mechanism_fingerprint", return_value="changed-contract"),
              patch("kge_v5.acquisition.extraction.mechanism_fingerprint", return_value="changed-contract"),
              patch("kge_v5.orchestration.runtime.extract_snapshot", side_effect=partial_extraction)):
            changed = commands._guide(SimpleNamespace(action="preflight", id=followup, approvals=[approval]))
            commands._guide(SimpleNamespace(action="run", id=followup, digest=changed["planDigest"]))
        self.assertEqual(changed["jobs"][0]["action"], "REFRESH")
        self.assertNotEqual(changed["jobs"][0]["fingerprint"], reusable["jobs"][0]["fingerprint"])
        refreshed = commands.guided.read(followup, **commands.auth)["completed"][repo]["contribution"]
        self.assertFalse(refreshed["complete"])
        self.assertEqual(refreshed["engineeringCandidates"], [])
        self.assertEqual(refreshed["mechanismFingerprint"], "changed-contract")
        if target := os.environ.get("KGE_AR02_R_SYNTHETIC_EVIDENCE"):
            self.write(Path(target), {"sourcePin": commit, "objectiveProposal": objective, "profilePlan": profile,
                                      "preflight": plan, "planned": planned, "inspected": inspected,
                                      "publication": publication, "assessment": assessment})
        config = json.loads(self.host.read_text())
        config["principals"]["operator"]["grants"]["read_local_source"] = False
        self.write(self.host, config)
        self.cli("operator", "guide", "assess", session, error="ASSESSMENT_STALE")

    def test_guided_acquisition_uses_existing_authorized_plan_and_reports_unsupported_scope(self):
        root = self.root / "planning"
        _fixture_git(root, "provider")
        (root / "wire").mkdir()
        (root / "wire" / "go.mod").write_text("module sample/wire\n", encoding="utf-8")
        (root / "wire" / "contract.proto").write_text('syntax = "proto3";\n', encoding="utf-8")
        git(root, "add", ".")
        git(root, "commit", "-m", "Add unsupported protocol declaration")
        commit = git(root, "rev-parse", "HEAD")
        repo = "repo:objective"
        manifest = self.root / "acquisition.json"
        self.write(manifest, {"objective": "Identify declared interfaces", "mode": "deterministic",
                              "sources": [{"repositoryId": repo, "location": str(root)}],
                              "knowledgeRequirements": [{"repositoryId": repo, "category": "api"}]})
        session = self.cli("operator", "guide", "start", "--manifest", manifest)["id"]
        registration = self.cli("operator", "guide", "registry", session)
        self.cli("reviewer", "registry", "approve", registration["id"], registration["digest"])
        self.cli("operator", "scope", "bind", repo, root)
        missing = self.cli("operator", "guide", "preflight", session)
        self.assertFalse(missing["readyForGeneration"])
        self.assertEqual(missing["jobs"], [])
        approval = self.approve_source(repo, commit)
        plan = self.cli("operator", "guide", "preflight", session, approval)
        self.assertTrue(plan["readyForGeneration"], plan)
        rows = {row["path"]: row for row in plan["jobs"][0]["acquisition"]["requirements"][0]["scopes"]}
        self.assertEqual(rows["."]["status"], "READY_FOR_INSPECTION")
        self.assertEqual(rows["wire"]["status"], "UNSUPPORTED_CAPABILITY")
        self.assertEqual(rows["wire"]["followUp"], "REQUEST_COVERAGE")
        self.assertEqual(self.cli("operator", "history"), [])
        config = json.loads(self.host.read_text())
        config["principals"]["operator"]["grants"]["read_local_source"] = False
        self.write(self.host, config)
        self.cli("operator", "guide", "run", session, plan["planDigest"], error="PLAN_STALE")
        blocked = self.cli("operator", "guide", "preflight", session, approval)
        self.assertFalse(blocked["readyForGeneration"])
        self.assertEqual(blocked["jobs"], [])

    def test_structural_registry_review_requires_exact_source_and_publishes_evidence(self):
        root = self.root / "src-fixture"
        _fixture_git(root, "provider")
        module = root / "worker"
        module.mkdir()
        (module / "go.mod").write_text("module example/worker\n", encoding="utf-8")
        (module / "package.json").write_text('{"name":"worker"}\n', encoding="utf-8")
        (module / "Dockerfile").write_text("FROM scratch\n", encoding="utf-8")
        (root / "skaffold.yaml").write_text(
            "apiVersion: skaffold/v3\nkind: Config\nbuild:\n  artifacts:\n"
            "  - image: worker\n    context: worker\n", encoding="utf-8")
        (root / "deploy.yaml").write_text(
            "apiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: worker\nspec:\n"
            "  template:\n    spec:\n      containers:\n      - name: worker\n        image: worker\n",
            encoding="utf-8")
        git(root, "add", ".")
        git(root, "commit", "--quiet", "-m", "Add declared build and deployment")
        commit = git(root, "rev-parse", "HEAD")
        session = self.cli("operator", "guide", "start", "--source", root, "--mode", "deterministic")
        session_id = session["id"]
        repo = session["intake"]["sources"][0]["repositoryId"]
        registration = self.cli("operator", "guide", "registry", session_id)
        self.assertEqual(registration["changes"]["repositories"][0]["name"], "src-fixture")
        self.cli("reviewer", "registry", "approve", registration["id"], registration["digest"])
        self.cli("operator", "scope", "bind", repo, root)
        approval = self.approve_source(repo, commit)
        report = self.cli("operator", "guide", "structure", session_id, approval)
        candidate, = [item for item in report["candidates"] if item["path"] == "worker"]
        self.assertEqual(candidate["resolution"], "NEW_PROPOSED")
        self.assertEqual(len(candidate["evidenceIds"]), 5)
        proposal = self.cli("operator", "guide", "structure-propose", session_id, approval, "--accept", candidate["id"])
        self.cli("reviewer", "registry", "review", proposal["id"], error="ACCESS_DENIED")
        config = json.loads(self.host.read_text())
        config["principals"]["reviewer"]["grants"].update(read_local_source=True, resume_source_onboarding=True)
        self.write(self.host, config)
        self.cli("reviewer", "registry", "review", proposal["id"])
        config["principals"]["operator"]["grants"]["read_local_source"] = False
        self.write(self.host, config)
        self.cli("reviewer", "registry", "approve", proposal["id"], proposal["digest"], error="ACCESS_DENIED")
        config["principals"]["operator"]["grants"]["read_local_source"] = True
        self.write(self.host, config)
        (root / "deploy.yaml").write_text("# changed checkout\n", encoding="utf-8")
        self.cli("reviewer", "registry", "approve", proposal["id"], proposal["digest"], error="DIRTY_CHECKOUT")
        git(root, "add", "deploy.yaml")
        git(root, "commit", "--quiet", "-m", "Change deployment")
        self.cli("reviewer", "registry", "approve", proposal["id"], proposal["digest"], error="REVISION_UNAVAILABLE")
        git(root, "checkout", "--detach", commit)
        self.cli("reviewer", "registry", "approve", proposal["id"], proposal["digest"])
        self.cli("reviewer", "registry", "approve", proposal["id"], proposal["digest"], error="REGISTRY_STALE_BASE")
        self.assertEqual(self.cli("operator", "history"), [])
        blocked = self.cli("operator", "guide", "preflight", session_id, approval)
        self.assertFalse(blocked["readyForGeneration"])
        approval = self.approve_source(repo, commit)
        now = self.cli("operator", "guide", "structure", session_id, approval)
        matched, = [item for item in now["candidates"] if item["id"] == candidate["id"]]
        self.assertEqual(matched["ownership"], candidate["ownership"])
        self.assertEqual(matched["resolution"], "EXISTING_MATCH")
        ready = self.cli("operator", "guide", "preflight", session_id, approval)
        self.assertFalse(ready["jobs"][0]["structuralReadiness"]["completeTopology"])
        job = self.cli("operator", "guide", "run", session_id, ready["planDigest"])
        self.publish(job["proposalId"])
        projection = self.cli("reader", "expand", repo)
        components = {item["concept"]["id"]: item["concept"] for item in projection["children"]}
        expected = {"Application": candidate["ownership"]["applicationId"],
                    "Module": candidate["ownership"]["moduleId"]}
        canonical = sorted((item["kind"], item["id"]) for item in components.values() if item["kind"] in expected)
        self.assertEqual(canonical, sorted(expected.items()))
        self.assertTrue(all(components[item]["evidenceIds"] for item in expected.values()))
        manifest = self.root / "repeat.json"
        self.write(manifest, session["intake"])
        again = self.cli("operator", "guide", "start", "--manifest", manifest,
                         "--objective", "Refresh the same source")["id"]
        repeat = self.cli("operator", "guide", "preflight", again, approval)
        self.assertTrue(repeat["readyForGeneration"], repeat)
        self.assertEqual(repeat["jobs"][0]["action"], "REUSE")

    def test_guided_document_and_manifest_normalize_the_same_intent(self):
        document = self.root / "onboarding.md"
        form = {"mode": "combined", "profile": "fixture", "credentialProfileRef": "public-inventory",
                "sources": [{"location": "https://example.invalid/projects/one.git"},
                            {"location": "https://example.invalid/projects/two.git"}],
                "registry": {"appCodes": [{"id": "appcode:sample", "code": "SAMPLE"}]}}
        document.write_text("\n".join([
            "# Onboarding", "Mode: combined", "Profile: fixture", "Credential Profile: public-inventory",
            "Registry: " + json.dumps(form["registry"]), *("Source: " + row["location"] for row in form["sources"]),
        ]), encoding="utf-8")
        manifest = self.root / "onboarding.json"
        self.write(manifest, form)
        structured = self.cli("operator", "guide", "start", "--manifest", manifest)
        interpreted = self.cli("operator", "guide", "start", "--document", document)
        self.assertEqual(structured["intake"], interpreted["intake"])
        self.assertEqual(len(interpreted["provenance"]), 6)
        self.assertEqual(interpreted["questions"], [])

    def test_guided_prefix_selection_requires_inventory_and_exact_source_approval(self):
        manifest = self.root / "prefix.json"
        self.write(manifest, {"appCodes": [{"id": "appcode:fixture", "code": "001"}],
                              "repositoryDiscovery": {"provider": "github", "host": "github.com",
                                                      "organization": "sample", "delimiter": "-", "caseSensitive": True}})
        registration = self.cli("operator", "setup", "--manifest", manifest)
        self.cli("reviewer", "registry", "approve", registration["id"], registration["digest"])
        self.write(manifest, {"sourceMode": "PREFIX_DISCOVERY", "mode": "deterministic"})
        session = self.cli("operator", "guide", "start", "--manifest", manifest)["id"]
        absent = self.cli("operator", "guide", "preflight", session)
        self.assertFalse(absent["readyForGeneration"])
        self.assertFalse((self.root / "state" / "queue" / "guided").exists())
        scanned = self.cli("operator", "guide", "discover", session, "001")
        self.assertEqual([item["name"] for item in scanned["repositories"] if item["disposition"] == "candidate"],
                         ["001-consumer", "001-provider"])
        origin = "https://github.com/sample/001-provider.git"
        source = self.root / "provider"
        commit = _fixture_git(source, "provider")
        git(source, "remote", "add", "origin", origin)
        picked = self.cli("operator", "guide", "resume", session, "--source", origin)
        repo = picked["intake"]["sources"][0]["repositoryId"]
        request = self.cli("operator", "guide", "registry", session)
        self.assertEqual(request["changes"]["repositories"][0]["providerId"], "github:github.com:2")
        self.cli("reviewer", "registry", "approve", request["id"], request["digest"])
        self.cli("operator", "scope", "bind", repo, source, "--expected-origin", origin)
        approval = self.approve_source(repo, commit)
        ready = self.cli("operator", "guide", "preflight", session, approval)
        self.assertTrue(ready["readyForGeneration"], ready)
        self.assertEqual([job["repositoryId"] for job in ready["jobs"]], [repo])

    def test_guided_batch_keeps_valid_checkpoints_and_discards_cancelled_work(self):
        source = self.root / "shared-source"
        commit = _fixture_git(source, "provider")
        manifest = self.root / "batch.json"
        repos = [f"repo:batch-{index}" for index in range(10)]
        self.write(manifest, {"mode": "deterministic", "sources": [
            {"repositoryId": repo, "location": str(source)} for repo in repos
        ]})
        session = self.cli("operator", "guide", "start", "--manifest", manifest)
        registration = self.cli("operator", "guide", "registry", session["id"])
        self.cli("reviewer", "registry", "approve", registration["id"], registration["digest"])
        approvals = []
        for repo in repos:
            self.cli("operator", "scope", "bind", repo, source)
            approvals.append(self.approve_source(repo, commit))
        architecture = self.cli("operator", "guide", "resume", session["id"],
                                "--objective", "Describe repository architecture")
        self.cli("operator", "guide", "resume", session["id"], "--objective-review",
                 architecture["objectiveInterpretation"]["reviewDigest"])
        authorized = self.cli("operator", "guide", "preflight", session["id"], *approvals)
        self.assertTrue(authorized["readyForGeneration"])
        self.assertEqual(authorized["objectiveReadiness"]["assessedRequirements"], 60)
        self.assertTrue(all(len(job["acquisition"]["requirements"]) == 6 for job in authorized["jobs"]))
        self.write(manifest, {"objective": "Batch recovery regression"})
        self.cli("operator", "guide", "resume", session["id"], "--manifest", manifest)
        ready = self.cli("operator", "guide", "preflight", session["id"], *approvals)
        digest = ready["planDigest"]
        for index in range(3):
            status = self.cli("operator", "guide", "run", session["id"], digest)
            self.assertEqual(len(status["completed"]), index + 1)
        state = self.root / "state"
        session_file = state / "sessions" / (session["id"].split(":")[1] + ".json")
        saved_session = json.loads(session_file.read_text())
        self.assertEqual(set(saved_session), {"id", "enterpriseId", "actor", "queuePlanId"})
        queue_file = state / "queue" / "guided" / (saved_session["queuePlanId"].split(":")[1] + ".json")
        checkpoints = json.loads(queue_file.read_text())["completed"]
        self.assertEqual(set(checkpoints), set(repos[:3]))
        with patch.dict(os.environ, {"KGE_ACCESS_TOKEN": self.tokens["operator"]}):
            commands = Commands(LocalHost(json.loads(self.host.read_text()), self.workspace))

        def run_in_process():
            return commands._guide(SimpleNamespace(id=session["id"], digest=digest, action="run"))

        with patch.object(commands.runtime, "stage", side_effect=RegistryError("MODEL_ADAPTER_FAILED")):
            with self.assertRaisesRegex(RegistryError, "MODEL_ADAPTER_FAILED"):
                run_in_process()
        failed = self.cli("operator", "guide", "status", session["id"])
        self.assertEqual(failed["failure"]["repositoryId"], repos[3])
        self.assertEqual(set(failed["completed"]), set(repos[:3]))
        self.assertEqual(self.cli("operator", "history"), [])
        retry = self.cli("operator", "guide", "run", session["id"], digest)
        self.assertEqual(set(retry["completed"]), set(repos[:4]))
        self.assertEqual(retry["attempts"], dict.fromkeys(repos[:3], 1) | {repos[3]: 2})
        original = commands.runtime.stage

        def late(*args, **kwargs):
            self.cli("operator", "guide", "cancel", session["id"])
            return original(*args, **kwargs)

        with patch.object(commands.runtime, "stage", side_effect=late):
            with self.assertRaisesRegex(RegistryError, "SESSION_STALE"):
                run_in_process()
        cancelled = self.cli("operator", "guide", "status", session["id"])
        self.assertEqual(cancelled["state"], "CANCELLED")
        self.assertEqual(set(cancelled["completed"]), set(repos[:4]))
        self.cli("operator", "guide", "run", session["id"], digest, error="INVALID_TRANSITION")
        self.assertEqual(self.cli("operator", "history"), [])

    def test_local_pilot_status_tracks_interruption_staleness_and_publication(self):
        self.native_transport_trap = True
        config = json.loads(self.host.read_text())
        grant = config["principals"]["operator"]["grants"]
        manifest = self.root / "pilot.json"
        repos = ("repo:eligibility", "repo:eligibility-batch")
        pins = {}
        sources = []
        objective = "Find the cited POST /eligibility operation."
        citation_path = "src/main/java/demo/EligibilityController.java"
        for index, repository in enumerate(repos):
            checkout = self.root / f"checkout-{index}"
            pins[repository] = _fixture_git(checkout, "provider")
            sources.append({"repositoryId": repository, "commit": pins[repository], "location": str(checkout)})
        expected_digest = hashlib.sha256((Path(sources[0]["location"]) / citation_path).read_bytes()).hexdigest()

        def start(selected, goal=objective):
            self.write(manifest, {"objective": goal, "mode": "deterministic", "sources": selected,
                                  "knowledgeRequirements": [{"repositoryId": repos[0], "category": "api"}]})
            return self.cli("operator", "guide", "start", "--manifest", manifest, "--non-interactive")["id"]

        def snapshot(session, name):
            output = self.root / (name + ".html")
            self.cli("operator", "guide", "export-status", session, "--output", output)
            html = output.read_text(encoding="utf-8")
            for value in (*self.tokens.values(), str(self.root), "approvalIds", "contributions", "tokenSha256",
                          "checkout-0", "checkout-1", "public boolean eligible"):
                self.assertNotIn(value, html)
            self.assertNotRegex(html, r"<(?:script|a|form|iframe)\b")
            return output, html

        initial = start(sources)
        registration = self.cli("operator", "guide", "registry", initial)
        self.cli("reviewer", "registry", "approve", registration["id"], registration["digest"])
        approvals = []
        for source in sources:
            repository = source["repositoryId"]
            self.cli("operator", "scope", "bind", repository, source["location"])
            approvals.append(self.approve_source(repository, pins[repository]))
        prior = start(sources[:1])
        prior_plan = self.cli("operator", "guide", "preflight", prior, approvals[0])["planDigest"]
        prior_stage = self.cli("operator", "guide", "run", prior, prior_plan)
        prior_rev = self.publish(prior_stage["proposalId"])["revision"]
        main = initial
        ready = self.cli("operator", "guide", "preflight", main, *approvals)
        self.assertTrue(ready["readyForGeneration"], ready)
        plan = ready["planDigest"]
        stale = start(sources)
        stale_plan = self.cli("operator", "guide", "preflight", stale, *approvals)["planDigest"]

        self.native_graph_only = True
        empty = self.root / "denied.html"
        self.cli("reader", "guide", "export-status", main, "--output", empty, error="ACCESS_DENIED")
        self.assertFalse(empty.exists())
        path_intake = start(sources, f"Find the operation in {sources[0]['location']}")
        _, path_status = snapshot(path_intake, "path-in-objective")
        self.assertNotIn("Find the operation in", path_status)
        _, html = snapshot(main, "ready")
        for value in (objective, *pins.keys(), *pins.values(), plan, prior_rev, "Ready for plan review",
                      f"guide run {main} {plan}"):
            self.assertIn(value, html)
        self.cli("operator", "guide", "export-status", main, "--output", self.root / "ready.html",
                 error="COMMAND_FAILED")
        self.native_graph_only = False
        partial = self.cli("operator", "guide", "run", main, plan)
        self.assertEqual(partial["progress"]["completedJobs"], 1)
        self.native_graph_only = True
        _, html = snapshot(main, "interrupted")
        self.assertIn("In progress", html)
        self.assertIn(f"guide run {main} {plan}", html)
        self.assertEqual(self.cli("operator", "guide", "status", main), partial)
        self.native_graph_only = False
        staged = self.cli("operator", "guide", "run", main, plan)
        self.native_graph_only = True
        _, html = snapshot(main, "staged")
        self.assertIn("Staged for approval", html)
        self.assertIn(f'knowledge review {staged["proposalId"]}', html)
        self.assertEqual(self.cli("operator", "history")[0]["revision"], prior_rev)
        self.native_graph_only = False
        current = self.publish(staged["proposalId"])["revision"]
        self.assertNotEqual(current, prior_rev)

        self.native_graph_only = True
        stale_status = self.cli("operator", "guide", "status", stale)
        stale_output, stale_html = snapshot(stale, "stale")
        self.assertIn("The active published revision changed after review.", stale_html)
        self.assertIn(f"guide preflight {stale}", stale_html)
        self.assertIn(current, stale_html)
        self.assertIn(stale_plan, stale_html)
        self.assertEqual(self.cli("operator", "guide", "status", stale), stale_status)
        self.cli("operator", "guide", "run", stale, stale_plan, error="PLAN_STALE")
        self.assertEqual(self.cli("operator", "history")[0]["revision"], current)
        recovered = self.cli("operator", "guide", "preflight", stale)
        self.assertTrue(recovered["readyForGeneration"])
        self.assertNotEqual(recovered["planDigest"], stale_plan)
        self.assertEqual(recovered["baseRevision"], current)
        current_output, current_html = snapshot(main, "active")
        self.assertIn(f"Active · {current}", current_html)
        operations = self.cli("reader", "search", "/eligibility", "--kind", "APIOperation")["items"]
        self.assertEqual(len(operations), 2)
        operation = next(row for row in operations if row.get("contributionId") == repos[0])
        self.assertEqual((operation["properties"]["method"], operation["properties"]["path"]), ("POST", "/eligibility"))
        self.assertTrue(operation["evidenceIds"])
        explorer = self.root / "reader.html"
        self.cli("reader", "explore", operation["id"], "--output", explorer)
        payload = re.search(r'id="explorer-data" type="application/json">([^<]*)</script>',
                            explorer.read_text(encoding="utf-8"))[1]
        rendered = json.loads(payload)
        self.assertEqual(rendered["revision"], current)
        citations = rendered["views"][operation["id"]]["evidence"]
        self.assertIn((citation_path, expected_digest), {(row["path"], row["contentDigest"]) for row in citations})
        self.cli("operator", "explore", operation["id"], "--output", empty, error="ACCESS_DENIED")
        self.assertFalse(empty.exists())
        reader_grants = config["principals"]["reader"]["grants"]
        reader_grants["export_explorer"] = False
        self.write(self.host, config)
        self.cli("reader", "explore", operation["id"], "--output", empty, error="ACCESS_DENIED")
        self.assertFalse(empty.exists())
        reader_grants["export_explorer"] = True

        grant["read_publication_history"] = False
        self.write(self.host, config)
        _, unavailable = snapshot(main, "history-denied")
        for value in (current, prior_rev, plan, *pins.values(), objective, "Active ·", "Historical ·"):
            self.assertNotIn(value, unavailable)
        self.assertIn("Unavailable", unavailable)
        grant["use_guided_session"] = False
        self.write(self.host, config)
        self.cli("operator", "guide", "export-status", main, "--output", empty, error="ACCESS_DENIED")
        self.assertFalse(empty.exists())
        grant.update(read_publication_history=True, use_guided_session=True)
        self.write(self.host, config)
        self.native_graph_only = False
        rollback = self.cli("operator", "rollback", "propose", prior_rev)
        self.assertEqual(self.publish(rollback["id"])["revision"], prior_rev)
        self.native_graph_only = True
        historic_output, historic_html = snapshot(main, "historical")
        self.assertIn(f"Historical · {current}", historic_html)
        self.assertIn(prior_rev, historic_html)
        self.assertNotIn(f"Active · {current}", historic_html)
        self.assertEqual(self.cli("operator", "history")[0]["revision"], prior_rev)

        if browser := os.environ.get("KGE_PILOT_BROWSER"):
            command = ["node", str(Path(__file__).with_name("pilot_status_browser.cjs")), browser,
                       str(self.root / "browser"), str(stale_output), str(current_output), str(historic_output),
                       str(explorer), current]
            result = subprocess.run(command, capture_output=True, encoding="utf-8", timeout=65)
            self.assertEqual(result.returncode, 0, result.stderr)
            print(result.stdout.strip())
        for artifact in (stale_output, current_output, historic_output, explorer):
            print(f"Local pilot {artifact.name} sha256 {hashlib.sha256(artifact.read_bytes()).hexdigest()}")
        print(f"Local pilot active test revision {current}")

    def test_guided_intake_and_batch_publication(self):
        source = self.root / "source"
        commit = _fixture_git(source, "provider")
        context = self.root / "context.md"
        context.write_text(f"# Investigation\nObjective: Find eligibility\nSource: {source}\n", encoding="utf-8")
        intake = self.cli("operator", "guide", "start", "--document", context)
        self.assertEqual(intake["questions"], ["mode"])
        self.assertEqual([item["line"] for item in intake["provenance"]], [2, 3])
        self.cli("reader", "guide", "start", "--document", context, error="ACCESS_DENIED")
        self.cli("reader", "guide", "status", intake["id"], error="ACCESS_DENIED")
        context.write_text("Objective: password=synthetic-private-value", encoding="utf-8")
        self.cli("operator", "guide", "start", "--document", context, error="SENSITIVE_INTAKE")
        manifest = self.root / "guided.json"
        second = self.root / "other"
        second_commit = _fixture_git(second, "provider")
        self.write(manifest, {"sources": [intake["intake"]["sources"][0], {"location": str(second)}]})
        intake = self.cli("operator", "guide", "resume", intake["id"], "--manifest", manifest,
                          "--mode", "deterministic")
        registration = self.cli("operator", "guide", "registry", intake["id"])
        self.cli("reviewer", "registry", "approve", registration["id"], registration["digest"])
        approvals = []
        for item, revision in zip(intake["intake"]["sources"], (commit, second_commit)):
            repo = item["repositoryId"]
            self.cli("operator", "scope", "bind", repo, item["location"])
            approvals.append(self.approve_source(repo, revision))
        blocked = self.cli("operator", "guide", "preflight", intake["id"], approvals[0])
        self.assertFalse(blocked["readyForGeneration"])
        self.assertEqual(self.cli("operator", "history"), [])
        ready = self.cli("operator", "guide", "preflight", intake["id"], *approvals)
        self.assertTrue(ready["readyForGeneration"], ready)
        self.write(manifest, intake["intake"])
        combined = self.cli("operator", "guide", "start", "--manifest", manifest,
                            "--mode", "combined", "--profile", "fixture")
        with patch.dict(os.environ, {"KGE_ACCESS_TOKEN": self.tokens["operator"]}):
            config = json.loads(self.host.read_text())
            grants = config["principals"]["operator"]["grants"]
            grants.update(generate_candidates=True, verify_candidates=True,
                          model_egress=[[job["repositoryId"], job["commit"], destination]
                                        for index, job in enumerate(ready["jobs"])
                                        for destination in ("generator", "verifier")[:2 - index]])
            commands = Commands(LocalHost(config, self.workspace))
        calls = []
        commands.runtime.adapter_factory = AdapterFactory({"fixture": {
            "generation": lambda: RoleAdapter("generator", "generator", lambda request: calls.append(request), "1"),
            "verification": lambda: RoleAdapter("verifier", "verifier", lambda request: calls.append(request), "1"),
        }})
        blocked = commands._guide(SimpleNamespace(id=combined["id"], approvals=approvals, action="preflight"))
        self.assertFalse(blocked["readyForGeneration"])
        self.assertIn("MODEL_EGRESS_DENIED", {check.get("reason") for check in blocked["checks"]})
        self.cli("operator", "guide", "run", combined["id"], ready["planDigest"], error="INVALID_TRANSITION")
        self.assertEqual(calls, [])
        self.cli("operator", "guide", "run", intake["id"], "wrong", error="PLAN_MISMATCH")
        stage = self.cli("operator", "guide", "run", intake["id"], ready["planDigest"])
        self.assertEqual(stage["state"], "RUNNING")
        self.assertEqual(len(stage["completed"]), 1)
        self.assertEqual(self.cli("operator", "history"), [])
        stage = self.cli("operator", "guide", "run", intake["id"], ready["planDigest"])
        self.assertEqual(stage["state"], "AWAITING_APPROVAL")
        publication = self.publish(stage["proposalId"])
        self.assertEqual(len(publication["sources"]), 2)
        self.assertEqual(self.cli("operator", "guide", "status", intake["id"])["state"], "PUBLISHED")
        self.assertEqual(len(self.cli("reader", "search", "/eligibility", "--kind", "APIOperation")["items"]), 2)
        scope = intake["intake"]["sources"][0]["repositoryId"]
        result = self.cli("reader", "context", "objective", scope, "Find eligibility")
        self.assertTrue(result["evidence"], result)
        self.assertIn("/eligibility", {item.get("properties", {}).get("path") for item in result["concepts"]})
        self.assertEqual(self.cli("reader", "context", "objective", scope, "unknownfeature")["reasons"],
                         ["objective_unsupported"])
        self.cli("operator", "context", "objective", scope, "Find eligibility", error="ACCESS_DENIED")
        self.assertEqual(self.cli("reader", "context", "objective", scope, "Find eligibility",
                                  "--seed", "api:unknown")["outcome"], "blocked")
        self.write(manifest, intake["intake"])
        another = self.cli("operator", "guide", "start", "--manifest", manifest)
        ready = self.cli("operator", "guide", "preflight", another["id"], *approvals)
        self.assertEqual([job["action"] for job in ready["jobs"]], ["REUSE", "REUSE"])
        config = json.loads(self.host.read_text())
        config["principals"]["operator"]["grants"]["stage_change"] = [[ready["jobs"][0]["repositoryId"]]]
        self.write(self.host, config)
        self.cli("operator", "guide", "run", another["id"], ready["planDigest"], error="PLAN_STALE")
        self.assertEqual(self.cli("operator", "history"), [publication])

    def test_repository_only_identity_survives_approved_association_and_detach(self):
        manifest = self.root / "standalone.json"
        names = ("one", "two")
        self.write(manifest, {"repositories": [{"id": f"repo:{name}", "name": name} for name in names]})
        registration = self.cli("operator", "setup", "--manifest", manifest)
        registry = self.cli("reviewer", "registry", "approve", registration["id"], registration["digest"])
        self.assertEqual(registry["schemaVersion"], "1.1")
        approvals, commits = [], {}
        for name in names:
            source = self.root / name
            commits[name] = _fixture_git(source, "provider")
            self.cli("operator", "scope", "bind", f"repo:{name}", source)
            approvals.append(self.approve_source(f"repo:{name}", commits[name]))
        plan = self.cli("operator", "ingest", "plan", *approvals, "--mode", "deterministic")
        for index in range(2):
            job = self.cli("operator", "ingest", "next", plan["id"], *approvals)["jobs"][index]
            self.publish(job["proposalId"])
        technical = {item["id"] for item in self.cli("reader", "search", "/eligibility", "--kind", "APIOperation")["items"]}
        self.assertEqual(len(technical), 2)
        self.assertEqual(self.cli("reader", "search", "--kind", "Enterprise")["items"], [])
        standalone = self.cli("reader", "expand", "repo:one")
        self.assertEqual(standalone["root"]["kind"], "Repository")
        self.assertTrue(any(child["concept"]["kind"] == "EntryPointGroup" for child in standalone["children"]))
        for value in ("appcode:local", None):
            self.write(manifest, {"appCodes": [{"id": "appcode:local", "code": "123"}],
                                  "journeys": [{"id": f"journey:{name}", "name": name,
                                                "discoveryRefs": [f"discovery:{name}"]} for name in names],
                                  "discoveries": [{"id": f"discovery:{name}", "name": name,
                                                   "appCodeRefs": ["appcode:local"]} for name in names],
                                  "associations": [{"id": "repo:one", "field": "appCodeId", "value": value}]})
            registration = self.cli("operator", "setup", "--manifest", manifest)
            self.cli("reviewer", "registry", "approve", registration["id"], registration["digest"])
            approval = self.approve_source("repo:one", commits["one"])
            changed = self.cli("operator", "ingest", "plan", approval, "--mode", "deterministic")
            job = self.cli("operator", "ingest", "next", changed["id"], approval)["jobs"][0]
            self.assertEqual(job["execution"]["operation"], "reuse")
            self.publish(job["proposalId"])
            self.assertEqual({item["id"] for item in self.cli("reader", "search", "/eligibility",
                                                             "--kind", "APIOperation")["items"]}, technical)
            for name in names:
                context = self.cli("reader", "expand", f"discovery:{name}")
                self.assertIn("appcode:local", {child["concept"]["id"] for child in context["children"]})
            app_code = self.cli("reader", "expand", "appcode:local")
            self.assertEqual([child["concept"]["id"] for child in app_code["children"]],
                             ["repo:one"] if value else [])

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
                         "discover_repositories", "list_repository_metadata", "control_ingestion", "refresh_source",
                         "guide_ingestion", "use_guided_session", "read_context_document"),
            "reviewer": ("review_registry", "approve_registry", "review_source_scope", "review_source_approval",
                         "approve_source_scope", "approve_change", "reject_change"),
            "publisher": ("publish_change", "publish_source_revision", "publish_rollback"),
            "reader": ("query_knowledge", "query_concept", "query_assertion", "query_binding", "query_evidence",
                       "query_coverage", "query_engineering", "request_context", "request_knowledge_update",
                       "request_scoped_context",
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

    def exact_git_guard(self):
        if not getattr(self, "exact_inventory_digest", None):
            return ""
        return f"""from unittest.mock import patch
from kge_v5.sources import source, evidence
from kge_v5.orchestration import direct_http_profile
git = source._git
allowed = {sorted(self.exact_blob_ids)!r}
def guarded_git(root, *args, **kwargs):
    if args[0] == 'status' or (args[:2] == ('cat-file', 'blob') and args[2] not in allowed):
        raise AssertionError('read outside the reviewed pinned objects')
    return git(root, *args, **kwargs)
source._git = evidence._git = direct_http_profile._git = guarded_git
patch('kge_v5.orchestration.direct_http_profile._EXACT_INVENTORY_DIGEST', {self.exact_inventory_digest!r}).start()
"""

    def cli(self, actor, *args, error=None):
        entry = ["-m", "kge_v5"]
        if getattr(self, "native_transport_trap", False):
            script = """from unittest.mock import patch
from kge_v5.__main__ import main
message = AssertionError('native pilot accessed a forbidden transport or source reader')
with patch('kge_v5.providers.model_ollama.OllamaProvider._request', side_effect=message), \
     patch('kge_v5.cli_host._transport', side_effect=message), \
     patch('kge_v5.sources.evidence.SnapshotReader.for_model', side_effect=message):
    raise SystemExit(main())
"""
            if getattr(self, "native_graph_only", False):
                script = script.replace("    raise SystemExit(main())",
                                        "    with (patch('kge_v5.sources.evidence.SnapshotReader.read', side_effect=message),\n"
                                        "          patch('kge_v5.sources.evidence.SnapshotReader.reviewed_spring_get_slots',\n"
                                        "                side_effect=message, create=True)):\n"
                                        "        raise SystemExit(main())")
            entry = ["-c", self.exact_git_guard() + script]
        environment = {**os.environ, "KGE_ACCESS_TOKEN": self.tokens.get(actor, "")}
        checkout = getattr(self, "cli_checkout", None)
        if checkout:
            environment["PYTHONPATH"] = str(checkout)
        process = subprocess.run([
            sys.executable, "-B", *entry, "--workspace", str(self.workspace),
            "--host-config", str(self.host), "--json", *map(str, args),
        ], env=environment, cwd=checkout,
            capture_output=True, timeout=180 if getattr(self, "native_transport_trap", False) else 60, text=True)
        if value := getattr(self, "forbidden_fixture_value", None):
            self.assertNotIn(value, process.stdout)
            self.assertNotIn(value, process.stderr)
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
        prior = self.publish(job["proposalId"])
        self.assertTrue(self.cli("reader", "expand", "journey:third"))
        backup = self.root / "approved-registry-backup.json"
        scope_file = self.workspace / "config" / "scope.json"
        backup.write_bytes(scope_file.read_bytes())
        self.assertEqual(json.loads(backup.read_bytes())["schemaVersion"], "1.0")
        before = self.cli("reader", "search", "/accounts", "--kind", "APIOperation")["items"]
        self.write(shared, {"associations": [{"id": "repo:consumer", "field": "appCodeId", "value": None}]})
        request = self.cli("operator", "setup", "--manifest", shared)
        migrated = self.cli("reviewer", "registry", "approve", request["id"], request["digest"])
        self.assertEqual(migrated["schemaVersion"], "1.1")
        with self.subTest("old source approval"):
            self.cli("operator", "ingest", "plan", approval, "--mode", "deterministic", error="REGISTRY_STALE_BASE")
        approval = self.approve_source("repo:consumer", commits["consumer"])
        plan = self.cli("operator", "ingest", "plan", approval, "--mode", "deterministic")
        staged = self.cli("operator", "ingest", "next", plan["id"], approval)["jobs"][0]
        self.assertEqual(staged["execution"]["operation"], "reuse")
        self.publish(staged["proposalId"])
        self.assertEqual(self.cli("reader", "search", "/accounts", "--kind", "APIOperation")["items"], before)
        rollback = self.cli("operator", "rollback", "propose", prior["revision"])
        self.assertEqual(self.publish(rollback["id"])["revision"], prior["revision"])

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
