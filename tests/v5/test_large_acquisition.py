"""Exercise the production guided queue over a reviewed 50-repository scope."""

import json
import os
from pathlib import Path
import shutil
import time
import unittest
from unittest.mock import patch

from kge_v5.__main__ import Commands, parser
from kge_v5.cli_host import LocalHost
from kge_v5.graph.compiler import canonical_json, compile_graph
from kge_v5.sources.evidence import SnapshotReader
from kge_v5.acquisition.extraction import extract_snapshot
from kge_v5.graph.reconcile import reconcile
from kge_v5.sources.registry import RegistryError, _load
from test_end_to_end import _fixture_git
from test_source import git
import test_cli


class LargeAcquisitionTests(unittest.TestCase):
    setUp = test_cli.CliTests.setUp
    cli = test_cli.CliTests.cli
    write = staticmethod(test_cli.CliTests.write)

    def command(self, actor="operator", config=None):
        with patch.dict(os.environ, {"KGE_ACCESS_TOKEN": self.tokens[actor]}):
            return Commands(LocalHost(config or json.loads(self.host.read_text(encoding="utf-8")), self.workspace))

    def invoke(self, command, *args):
        return command.run(parser().parse_args(["--workspace", str(self.workspace), "--host-config", str(self.host),
                                                "--json", *map(str, args)]))

    def sources(self, repositories, picks):
        checkouts = {}
        for fixture in sorted(set(picks.values())):
            path = self.root / fixture
            commit = _fixture_git(path, "provider" if fixture == "opaque" else fixture)
            if fixture == "opaque":
                git(path, "rm", "-r", "src")
                (path / "notes.opaque").write_text("No supported source declaration.\n", encoding="utf-8")
                git(path, "add", "notes.opaque")
                stamp = "2026-01-02T00:00:00Z"
                with patch.dict(os.environ, {"GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp}):
                    git(path, "commit", "-m", "Replace fixture with an unsupported format")
                commit = git(path, "rev-parse", "HEAD")
            checkouts[fixture] = (path, commit)
        manifest = self.root / "registry.json"
        app_code = "appcode:scale"
        self.write(manifest, {"appCodes": [{"id": app_code, "code": "SCALE"}],
                              "repositories": [{"id": repo, "name": "Shared API" if pick == "provider" else repo,
                                                "appCodeId": app_code, "ownershipMode": "repository"}
                                               for repo, pick in picks.items()],
                              "providerMappings": [{"serviceKey": "switch-provider",
                                                    "repositoryId": repositories[-2]}]})
        operator, reviewer = self.command(), self.command("reviewer")
        proposal = self.invoke(operator, "setup", "--manifest", manifest)
        self.invoke(reviewer, "registry", "approve", proposal["id"], proposal["digest"])
        approved, intake = {}, []
        for repo in repositories:
            path, commit = checkouts[picks[repo]]
            self.invoke(operator, "scope", "bind", repo, path)
            staged = self.invoke(operator, "scope", "propose", repo, commit)
            approved[repo] = self.invoke(reviewer, "scope", "approve", staged["id"], staged["digest"])["approvalId"]
            intake.append({"repositoryId": repo, "location": str(path), "commit": commit})
        return intake, approved

    def start(self, command, intake):
        manifest = self.root / "objective.json"
        self.write(manifest, {"mode": "deterministic", "objective": "Describe repository architecture",
                              "sources": intake})
        draft = self.invoke(command, "guide", "start", "--manifest", manifest)
        digest = draft["objectiveInterpretation"]["reviewDigest"]
        self.invoke(command, "guide", "resume", draft["id"], "--objective-review", digest)
        return draft["id"]

    def publish(self, proposal, config):
        operator = self.command(config=config)
        reviewer = self.command("reviewer", config)
        publisher = self.command("publisher", config)
        staged = self.invoke(operator, "knowledge", "review", proposal)
        with self.assertRaisesRegex(RegistryError, "APPROVAL_REQUIRED"):
            self.invoke(publisher, "knowledge", "publish", proposal)
        self.invoke(reviewer, "knowledge", "approve", proposal, staged["digest"])
        publication = self.invoke(publisher, "knowledge", "publish", proposal)
        return operator.store._graph(publication["revision"])

    def test_fifty_repositories_recover_and_publish_identical_cross_batch_knowledge(self):
        repos = [f"repo:scale-{index:02d}" for index in range(50)]
        first, early_provider, provider, last = (repos[index] for index in (0, 5, 48, 49))
        intake, approvals = self.sources(repos, dict.fromkeys(repos, "opaque") | {
            first: "consumer", early_provider: "provider", provider: "provider", last: "consumer",
        })
        config = json.loads(self.host.read_text(encoding="utf-8"))
        alternate = {**config, "assessmentBatchSize": 9, "stateDirectory": str(self.root / "alternate")}
        shutil.copytree(Path(config["stateDirectory"]) / "source", Path(alternate["stateDirectory"]) / "source")
        captures = []
        for state, expected_batches, execution in (
                (config, [16, 16, 16, 2], repos), (alternate, [9, 9, 9, 9, 9, 5], repos[::-1])):
            operator = self.command(config=state)
            session = self.start(operator, intake)
            measurements = {"extractionSeconds": 0, "reconciliationSeconds": 0,
                            "assessmentInventoryReaders": 0, "assessmentEvidenceReads": 0}
            original_read = SnapshotReader._read

            def counted_read(reader, locator):
                measurements["assessmentEvidenceReads"] += 1
                return original_read(reader, locator)

            started = time.perf_counter()
            with (patch("kge_v5.orchestration.lifecycle.SnapshotReader", wraps=SnapshotReader) as reader,
                  patch.object(SnapshotReader, "_read", counted_read)):
                for index in range(len(expected_batches)):
                    operator = self.command(config=state)
                    supplied = approvals.values() if index == 0 else ()
                    ready = self.invoke(operator, "guide", "preflight", session, *supplied)
                    assessed = sum(expected_batches[:index + 1])
                    self.assertEqual(ready["assessment"]["assessed"], assessed)
                    self.assertEqual(ready["assessment"]["pending"], 50 - assessed)
                    self.assertEqual(ready["objectiveReadiness"]["assessedRequirements"], assessed * 6)
                    self.assertEqual(reader.call_count, assessed)
                    if assessed < 50:
                        self.assertFalse(ready["readyForGeneration"])
                        self.assertIsNone(ready["planDigest"])
                        self.assertIn("REPOSITORY_ASSESSMENT_PENDING", ready["objectiveReadiness"]["reasons"])
                        with self.assertRaisesRegex(RegistryError, "INVALID_TRANSITION"):
                            self.invoke(operator, "guide", "run", session, "unreviewed")
                measurements["assessmentInventoryReaders"] = reader.call_count
            measurements["assessmentSeconds"] = time.perf_counter() - started
            self.assertEqual([row["assessed"] for row in ready["assessment"]["batchProgress"]], expected_batches)
            self.assertTrue(ready["readyForGeneration"])
            self.assertTrue(ready["detailsTruncated"])
            self.assertLessEqual(len(ready["jobs"]), 16)
            self.assertIn("REQUIRED_CAPABILITY_UNSUPPORTED", ready["objectiveReadiness"]["reasons"])
            run = ("guide", "run", session, ready["planDigest"])

            def measured(label, function):
                def call(*args, **kwargs):
                    tick = time.perf_counter()
                    try:
                        return function(*args, **kwargs)
                    finally:
                        measurements[label] += time.perf_counter() - tick
                return call

            measurements["reusedCompletedAtRestart"] = 0
            started = time.perf_counter()
            with (patch("kge_v5.orchestration.runtime.extract_snapshot", side_effect=measured("extractionSeconds", extract_snapshot)),
                  patch("kge_v5.orchestration.lifecycle.reconcile", side_effect=measured("reconciliationSeconds", reconcile))):
                for index, repo in enumerate(execution):
                    if index == 3 and state is config:
                        with patch.object(operator.runtime, "stage", side_effect=RegistryError("CONTROLLED_FAILURE")):
                            with self.assertRaisesRegex(RegistryError, "CONTROLLED_FAILURE"):
                                self.invoke(operator, *run, "--repository", repo)
                        before_retry = self.cli("operator", "guide", "status", session)
                        self.assertEqual(before_retry["progress"]["failedJobs"], 1)
                        measurements["reusedCompletedAtRestart"] = before_retry["progress"]["completedJobs"]
                        self.assertEqual(measurements["reusedCompletedAtRestart"], 3)
                        self.assertEqual(self.invoke(operator, "history"), [])
                        operator = self.command(config=state)
                    if state is config and repo == last:
                        self.invoke(operator, "guide", "defer", session, repo)
                        blocked = self.invoke(operator, *run)
                        self.assertEqual(blocked["progress"]["deferredJobs"], 1)
                        self.assertEqual(blocked["progress"]["publicationState"], "NOT_STAGED")
                        self.assertIn("REPOSITORY_JOB_DEFERRED", blocked["progress"]["objectiveReadiness"]["reasons"])
                        self.assertEqual(self.invoke(operator, "history"), [])
                        self.invoke(operator, "guide", "retry", session, repo)
                    complete = self.invoke(operator, *run, "--repository", repo)
                    if index == 0:
                        record = operator.guided.read(session, **operator.auth)
                        contribution = record["completed"][repo]["contribution"]
                        initial = compile_graph(reconcile(_load(self.workspace, operator.enterprise),
                                                          {repo: contribution}, ledger=operator.store.verification_ledger))
                        unresolved, = initial["unresolvedReferences"]
                        original = initial["concepts"][unresolved["referenceId"]]
                        self.assertEqual(original["properties"]["path"], "/eligibility")
                        self.assertTrue(original["evidenceIds"])
                        self.assertFalse(initial["bindings"])
                self.assertEqual(complete["progress"]["completedJobs"], 50)
                self.assertEqual(complete["state"], "AWAITING_APPROVAL")
            measurements["executionSeconds"] = time.perf_counter() - started
            graph = self.publish(complete["proposalId"], state)
            self.assertEqual(graph["concepts"][original["id"]]["evidenceIds"], original["evidenceIds"])
            self.assertEqual(graph["unresolvedReferences"], [])
            self.assertEqual(len(graph["bindings"]), 2)
            endpoint_owners = set()
            for binding in graph["bindings"].values():
                reference = graph["concepts"][binding["referenceId"]]
                endpoint = graph["concepts"][binding["apiId"]]
                endpoint_owners.add(endpoint["ownerId"])
                self.assertEqual((endpoint["properties"]["method"], endpoint["properties"]["path"]),
                                 ("POST", "/eligibility"))
                for concept, filename, declaration in ((reference, "EligibilityClient.java", "@FeignClient"),
                                                        (endpoint, "EligibilityController.java", "@PostMapping")):
                    citations = [graph["evidence"][key] for key in concept["evidenceIds"]]
                    self.assertTrue(any(item["path"].endswith(filename) for item in citations))
                    location = next(Path(source["location"]) for source in intake
                                    if source["repositoryId"] == citations[0]["repositoryId"])
                    self.assertIn(declaration, next(location.rglob(filename)).read_text(encoding="utf-8"))
            self.assertEqual(endpoint_owners, {provider})
            self.assertEqual({row["ownerId"] for row in graph["concepts"].values() if row["kind"] == "APIOperation"
                              and row["properties"]["path"] == "/eligibility"}, {early_provider, provider})
            observed = self.invoke(operator, "guide", "assess", session)
            self.assertEqual(observed["status"], "PUBLISHED")
            self.assertEqual(observed["completeness"], "PARTIAL")
            self.assertGreater(observed["openRequiredRequirementCount"], 0)
            self.assertEqual(observed["progress"]["publicationState"], "PUBLISHED")
            record = operator.guided.read(session, **operator.auth)
            measurements.update(assessmentBatchSizes=expected_batches, order="ascending" if state is config else "descending",
                                sessionBytes=operator.guided._path(session).stat().st_size,
                                queueBytes=next((Path(state["stateDirectory"]) / "queue" / "guided").glob("*.json")).stat().st_size,
                                graphBytes=len(canonical_json(graph).encode("utf-8")), graphRevision=graph["revision"],
                                pins={source["repositoryId"]: source["commit"] for source in intake})
            self.assertEqual(len(record["completed"]), 50)
            if state is config:
                self.assertEqual(record["attempts"][execution[3]], 2)
            captures.append((graph, measurements))
        self.assertEqual(canonical_json(captures[0][0]), canonical_json(captures[1][0]))
        if output := os.environ.get("KGE_AR03_S_EVIDENCE"):
            self.write(Path(output), {"repositories": len(repos), "bindings": 2,
                                      "canonicalEquivalent": True, "runs": [row for _, row in captures]})

    def test_multibatch_checkpoints_cannot_bypass_current_approvals_or_plan_changes(self):
        repos = ["repo:test-0", "repo:test-1", "repo:test-2"]
        intake, approvals = self.sources(repos, dict.fromkeys(repos, "provider"))
        config = json.loads(self.host.read_text(encoding="utf-8"))
        config["assessmentBatchSize"] = 1
        self.write(self.host, config)
        operator = self.command(config=config)

        def begin(sources=intake):
            session = self.start(operator, sources)
            return session, self.invoke(operator, "guide", "preflight", session, *(
                approvals[source["repositoryId"]] for source in sources))

        def finish(session, remaining):
            for _ in range(remaining):
                ready = self.invoke(operator, "guide", "preflight", session)
            self.assertTrue(ready["readyForGeneration"])
            return ready["planDigest"]

        session, checkpoint = begin()
        self.assertEqual(checkpoint["assessment"]["assessed"], 1)
        self.assertEqual(self.cli("operator", "guide", "status", session)["progress"]["pending"], 2)
        resumed = self.cli("operator", "guide", "preflight", session)
        self.assertEqual(resumed["assessment"]["assessed"], 2)
        digest = finish(session, 1)
        self.invoke(operator, "guide", "run", session, digest)
        source_approval = Path(config["stateDirectory"]) / "source" / "approvals" / (approvals[repos[0]].split(":")[1] + ".json")
        held = source_approval.with_suffix(".held")
        source_approval.rename(held)
        try:
            with self.assertRaisesRegex(RegistryError, "PLAN_STALE"):
                self.invoke(operator, "guide", "run", session, digest)
            unavailable = self.invoke(operator, "guide", "preflight", session)
            self.assertEqual(unavailable["assessment"]["denied"], 1)
            self.assertEqual(unavailable["assessment"]["assessed"], 2)
            self.assertFalse(unavailable["readyForGeneration"])
            self.assertEqual(self.invoke(operator, "history"), [])
        finally:
            held.rename(source_approval)
        digest = finish(session, 1)
        with patch("kge_v5.orchestration.lifecycle.mechanism_fingerprint", return_value="changed-mechanisms"):
            with self.assertRaisesRegex(RegistryError, "PLAN_STALE"):
                self.invoke(operator, "guide", "run", session, digest)
            restarted = self.invoke(operator, "guide", "preflight", session)
            self.assertEqual(restarted["assessment"]["assessed"], 1)
            self.assertEqual(restarted["assessment"]["pending"], 2)
        changed_budget = self.command(config={**config, "assessmentBatchSize": 2})
        changed = self.invoke(changed_budget, "guide", "preflight", session)
        self.assertEqual(changed["assessment"]["assessed"], 2)
        self.assertEqual(changed["assessment"]["pending"], 1)
        with patch("kge_v5.orchestration.lifecycle.SnapshotReader", wraps=SnapshotReader) as reader:
            fresh = self.invoke(changed_budget, "guide", "preflight", session)
        self.assertEqual(reader.call_count, 1)
        self.assertTrue(fresh["readyForGeneration"])
        self.assertEqual(self.invoke(changed_budget, "guide", "status", session)["progress"]["completedJobs"], 0)
        self.invoke(changed_budget, "guide", "run", session, fresh["planDigest"])
        self.invoke(changed_budget, "guide", "cancel", session)
        with self.assertRaisesRegex(RegistryError, "INVALID_TRANSITION"):
            self.invoke(changed_budget, "guide", "run", session, fresh["planDigest"])
        self.assertEqual(self.invoke(changed_budget, "history"), [])

        stale, _ = begin()
        stale_digest = finish(stale, 2)
        publishable, ready = begin(intake[:1])
        staged = self.invoke(operator, "guide", "run", publishable, ready["planDigest"])
        denied = json.loads(json.dumps(config))
        denied["principals"]["operator"]["grants"]["read_local_source"] = False
        with self.assertRaisesRegex(RegistryError, "PLAN_STALE"):
            self.invoke(self.command("publisher", denied), "knowledge", "publish", staged["proposalId"])
        self.assertEqual(self.invoke(operator, "history"), [])
        self.publish(staged["proposalId"], config)
        with self.assertRaisesRegex(RegistryError, "PLAN_STALE"):
            self.invoke(operator, "guide", "run", stale, stale_digest)
        renewed, _ = begin()
        renewed_digest = finish(renewed, 2)
        registration = self.root / "revised-registry.json"
        self.write(registration, {"appCodes": [{"id": "appcode:another", "code": "ANOTHER"}]})
        proposal = self.invoke(operator, "setup", "--manifest", registration)
        self.invoke(self.command("reviewer", config), "registry", "approve", proposal["id"], proposal["digest"])
        with self.assertRaisesRegex(RegistryError, "PLAN_STALE"):
            self.invoke(operator, "guide", "run", renewed, renewed_digest)
        refused = self.invoke(operator, "guide", "preflight", renewed)
        self.assertEqual(refused["assessment"]["denied"], 3)
        self.assertFalse(refused["readyForGeneration"])
        self.assertEqual(len(self.invoke(operator, "history")), 1)
