"""Run BENCH-02 via the production CLI dispatcher. This process never loads the reference model."""

import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
from functools import wraps
import hashlib
import json
import os
from pathlib import Path
import platform
import secrets
import subprocess
import sys
from time import perf_counter
import tracemalloc
from unittest.mock import patch

from kge_v5 import lifecycle, runtime
from kge_v5.__main__ import Commands, parser
from kge_v5.adaptive_execution import adaptive_contract
from kge_v5.cli_host import LocalHost
from kge_v5.evidence import SnapshotReader
from kge_v5.execution import ingestion_settings
from kge_v5.agents import RoleBudget
from kge_v5.mechanism_catalog import MECHANISMS, mechanism_fingerprint, mechanism_versions
from kge_v5.ontology import ModelError
from kge_v5.registry import RegistryError, _digest


PIN = "c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712"
URL = "https://github.com/GoogleCloudPlatform/microservices-demo"
OBJECTIVE = ("Acquire comprehensive technical and architectural knowledge of this application, including its "
             "structure, components, interfaces, data contracts, implementations, dependencies, configuration, "
             "infrastructure and interactions.")
# Administrative translation of the supplied objective. No technologies, names or expected facts enter the run.
CATEGORIES = ("structure", "api", "call", "resolution", "build", "configuration", "delivery", "verification", "runtime")
MODES = ("deterministic", "combined", "adaptive", "declarative")
GRANTS = {
    "operator": "guide_ingestion use_guided_session propose_registry propose_source_scope bind_local_source "
                "resume_source_onboarding read_local_source review_change stage_change include_registry_revision "
                "read_publication_history refresh_source generate_candidates verify_candidates read_acquisition use_acquisition",
    "reviewer": "approve_registry review_registry review_source_approval approve_source_scope review_source_scope "
                "approve_change review_change resume_source_onboarding read_local_source",
    "publisher": "publish_change publish_source_revision",
    "reader": "query_knowledge query_concept query_assertion query_binding query_evidence query_coverage "
              "query_engineering query_reference_state export_explorer explorer_concept explorer_assertion explorer_binding "
              "explorer_evidence explorer_coverage explorer_engineering explorer_reference_state request_scoped_context "
              "harness_concept harness_assertion harness_binding harness_evidence harness_coverage harness_engineering",
}


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True, sort_keys=True) + "\n", encoding="utf-8")


def git(root, *args):
    return subprocess.check_output(["git", "-c", f"safe.directory={root.as_posix()}", "-C", str(root), *args],
                                   stderr=subprocess.DEVNULL).decode("utf-8").strip()


def engine_digest(root):
    return _digest({path.relative_to(root).as_posix(): hashlib.sha256(
        path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for path in sorted((root / "kge_v5").rglob("*.py"))})


class ModeRun:
    def __init__(self, mode, root, output, checkout):
        self.mode, self.root, self.output, self.checkout = mode, root, output, checkout
        self.output.mkdir(parents=True, exist_ok=False)
        root.mkdir()
        self.workspace = root / "knowledge"
        self.state = root / "state"
        self.transcript = []
        self.host = {"enterpriseId": "enterprise:benchmark", "workspace": str(self.workspace),
                     "stateDirectory": str(self.state), "principals": {}, "models": {}}
        self.tokens = {key: secrets.token_hex(32) for key in GRANTS}
        for actor, token in self.tokens.items():
            self.host["principals"][actor] = {"tokenSha256": hashlib.sha256(token.encode()).hexdigest(),
                                               "grants": dict.fromkeys(GRANTS[actor].split(), True)}

    def command(self, actor, *args, error=None):
        metrics = {"readerCalls": 0, "sourceBytes": 0, "gitBlobBytes": 0, "sourcePaths": set(),
                   "phasesSeconds": defaultdict(float), "phaseCalls": Counter()}
        read = SnapshotReader._read

        def measure_read(reader, locator):
            metrics["readerCalls"] += 1
            metrics["sourcePaths"].add(locator.path)
            text = read(reader, locator)
            metrics["sourceBytes"] += len(text.encode("utf-8"))
            metrics["gitBlobBytes"] += reader._files[locator.path]
            return text

        def timed(fn, name):
            @wraps(fn)
            def wrapper(*a, **kw):
                start = perf_counter()
                metrics["phaseCalls"][name] += 1
                try:
                    return fn(*a, **kw)
                finally:
                    metrics["phasesSeconds"][name] += perf_counter() - start
            return wrapper

        start = perf_counter()
        tracemalloc.reset_peak()
        with ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, {"KGE_ACCESS_TOKEN": self.tokens[actor]}))
            stack.enter_context(patch.object(SnapshotReader, "_read", measure_read))
            for host, name, label in ((lifecycle, "preflight", "preflight"), (runtime, "extract_snapshot", "extraction"),
                                      (runtime, "execute_declarative_job", "declarative"),
                                      (runtime, "stage_contribution", "repositoryReconciliation"),
                                      (lifecycle, "reconcile", "batchReconciliation"),
                                      (runtime, "review_extraction", "combinedVerification"),
                                      (runtime, "execute_adaptive_job", "adaptiveInvestigation")):
                stack.enter_context(patch.object(host, name, timed(getattr(host, name), label)))
            options = parser().parse_args(["--json", "--workspace", str(self.workspace), "--host-config", "isolated",
                                           *map(str, args)])
            commands = Commands(LocalHost(self.host, self.workspace))
            try:
                result = commands.run(options)
                actual_error = None
            except (RegistryError, ModelError) as exc:
                actual_error = exc.code
                result = {"error": exc.code, "fields": exc.fields}
        peak = tracemalloc.get_traced_memory()[1]
        record = {"actor": actor, "command": list(map(str, args)), "result": result,
                  "metrics": {**metrics, "sourcePaths": sorted(metrics["sourcePaths"]),
                              "elapsedSeconds": perf_counter() - start, "pythonPeakBytes": peak}}
        self.transcript.append(record)
        if actual_error != error:
            save(self.output / "transcript.json", self.transcript)
            raise RuntimeError((args, actual_error, error))
        return result

    def scope(self, repo):
        proposed = self.command("operator", "scope", "propose", repo, PIN)
        self.command("reviewer", "scope", "review", proposed["id"])
        return self.command("reviewer", "scope", "approve", proposed["id"], proposed["digest"])["approvalId"]

    def registry(self, proposal):
        self.command("reviewer", "registry", "review", proposal["id"])
        self.command("reviewer", "registry", "approve", proposal["id"], proposal["digest"])

    def run(self):
        draft = self.command("operator", "guide", "start", "--source", URL, "--objective", OBJECTIVE)
        repo, session = draft["intake"]["sources"][0]["repositoryId"], draft["id"]
        mode_args = ["--mode", self.mode]
        self.command("operator", "guide", "preflight", session)
        mode_response = self.command("operator", "guide", "resume", session, *mode_args)
        self.registry(self.command("operator", "guide", "registry", session))
        approval = self.scope(repo)
        self.command("operator", "scope", "bind", repo, self.checkout, "--expected-origin", URL)
        strict = self.command("operator", "guide", "preflight", session, approval)
        structure = self.command("operator", "guide", "structure", session, approval)
        decisions = [candidate["id"] for candidate in structure["candidates"]
                     if candidate["resolution"] == "NEW_PROPOSED" and candidate["evidenceIds"]
                     and (candidate.get("deployableDeclaration") or candidate.get("independentDeclaration"))]
        if decisions:
            options = [part for item in decisions for part in ("--accept", item)]
            self.registry(self.command("operator", "guide", "structure-propose", session, approval, *options))
            approval = self.scope(repo)
        manifest = self.root / "administrative-categories.json"
        save(manifest, {"knowledgeRequirements": [{"category": item, "repositoryId": repo} for item in CATEGORIES]})
        # Probe role configuration in model modes without specifying any real model, endpoint or credential.
        profile = ["--profile", "benchmark-unconfigured"] if self.mode in {"combined", "adaptive"} else []
        self.command("operator", "guide", "resume", session, "--manifest", manifest, *profile)
        plan = self.command("operator", "guide", "preflight", session, approval)
        result = {"mode": self.mode, "repo": repo, "session": session, "initialQuestions": draft["questions"],
                  "questionsAfterMode": mode_response["questions"], "initialInterpretation": draft.get("objectiveInterpretation"),
                  "strictPreflight": strict, "normalizedCategories": list(CATEGORIES), "structuralReview": structure,
                  "acceptedEngineCandidateIds": decisions, "ready": plan,
                  "approvedCapabilities": self.command("operator", "acquisition", "list", repo),
                  "modelCalls": 0, "inputTokens": 0, "outputTokens": 0, "investigationIterations": 0}
        if not plan["readyForGeneration"]:
            return {**result, "status": "BLOCKED", "blockers": [row for row in plan["checks"] if row["status"] != "PASS"]}
        executed = self.command("operator", "guide", "run", session, plan["planDigest"])
        result["completed"] = executed["completed"]
        proposal = executed["proposalId"]
        result["stagedAssessment"] = self.command("operator", "guide", "assess", session)
        self.command("publisher", "knowledge", "publish", proposal, error="APPROVAL_REQUIRED")
        review = self.command("reviewer", "knowledge", "review", proposal)
        self.command("reviewer", "knowledge", "approve", proposal, review["digest"])
        result["publication"] = self.command("publisher", "knowledge", "publish", proposal)
        result["assessment"] = self.command("operator", "guide", "assess", session)
        revision = result["publication"]["revision"].split(":")[1]
        file = self.state / "publication" / "revisions" / f"{revision}.json"
        (self.output / "published-graph.json").write_bytes(file.read_bytes())
        staged = self.state / "publication" / "proposals" / (proposal.split(":")[1] + ".json")
        contribution = json.loads(staged.read_bytes())["contributions"][repo]
        save(self.output / "contribution.json", contribution)
        result["consumption"] = self.consume(repo)
        return {**result, "status": "PUBLISHED", "graphBytes": file.stat().st_size}

    def consume(self, repo):
        output = {"hierarchy": self.command("reader", "expand", repo),
                  "interfaces": self.command("reader", "search", "", "--kind", "InterfaceContract"),
                  "operations": self.command("reader", "search", "", "--kind", "InterfaceOperation"),
                  "engineering": self.command("reader", "engineering", repo),
                  "connections": self.command("reader", "connections", repo, "--direction", "outgoing")}
        output["context"] = {question: self.command("reader", "context", "objective", repo, question)
                             for question in ("What applications and modules exist?", "What interfaces does each component expose?",
                                              "What components depend on each other?", "Which operations are implemented by which source symbols?",
                                              "What data contracts are associated with each operation?", "What infrastructure supports the application?",
                                              "What is the downstream impact of changing a shared interface?",
                                              "Which relationships have insufficient evidence?", "Which knowledge requirements remain unresolved?")}
        self.command("reader", "explore", repo, "--output", self.output / "explorer.html")
        return output


def main():
    args = argparse.ArgumentParser()
    args.add_argument("checkout", type=Path)
    args.add_argument("scratch", type=Path)
    args.add_argument("output", type=Path)
    options = args.parse_args()
    checkout, scratch, out = (path.resolve() for path in (options.checkout, options.scratch, options.output))
    engine = Path.cwd().resolve()
    assert git(checkout, "rev-parse", "HEAD") == PIN and not git(checkout, "status", "--porcelain")
    assert git(checkout, "remote", "get-url", "origin") == URL
    scratch.mkdir()
    out.mkdir(exist_ok=True)
    baseline = {"head": git(engine, "rev-parse", "HEAD"), "branch": git(engine, "branch", "--show-current"),
                "productionDigest": engine_digest(engine), "workingTree": git(engine, "status", "--porcelain").splitlines(),
                "pin": PIN, "origin": URL, "sourceTree": git(checkout, "rev-parse", "HEAD^{tree}"),
                "trackedFiles": len(git(checkout, "ls-files").splitlines()), "modelProviders": [],
                "modelAuthorization": "No approved live profile or model egress supplied", "platform": platform.platform(),
                "python": sys.version.split()[0], "ontologyVersions": ["1.0", "1.1", "1.2"],
                "mechanisms": mechanism_versions(), "mechanismFingerprint": mechanism_fingerprint(),
                "mechanismDeclarations": [{"id": item.id, "version": item.version, "categories": item.categories}
                                          for item in MECHANISMS.declarations],
                "verification": adaptive_contract(), "declarativeProof": "approved-declarative-proof/1",
                "budgets": {mode: ingestion_settings(mode, "benchmark-unconfigured" if mode in {"adaptive", "combined"}
                                                       else None, RoleBudget(), 500, 30, None)["limits"] for mode in MODES}}
    save(out / "baseline.json", baseline)
    tracemalloc.start()
    for mode in MODES:
        started = perf_counter()
        run = ModeRun(mode, scratch / mode, out / mode, checkout)
        try:
            result = run.run()
        finally:
            save(run.output / "transcript.json", run.transcript)
        save(run.output / "result.json", {**result, "elapsedSeconds": perf_counter() - started})
        print(mode, result["status"], flush=True)
    assert engine_digest(engine) == baseline["productionDigest"]


if __name__ == "__main__":
    main()
