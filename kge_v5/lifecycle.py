"""Guided intake and readiness over the existing registry, runtime and queue."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
from uuid import uuid4

from kge_v5 import structure
from kge_v5.agents import RoleBudget, validate_roles
from kge_v5.evidence import SnapshotReader, reject_sensitive_intake
from kge_v5.execution import ingestion_settings
from kge_v5.mechanism_catalog import MECHANISMS, mechanism_fingerprint, mechanism_versions
from kge_v5.ingestion_plan import (
    acquisition_requirements, assess_acquisition, interpret_objective, objective_readiness, publication_assessment,
    summarize_assessment,
)
from kge_v5.ontology import ModelError
from kge_v5.publication import _atomic, _file, _locked, _read
from kge_v5.reconcile import reconcile
from kge_v5.registry import RegistryError, _authorize, _digest, _load, _valid_id, repository_ownership


_INTAKE = {"schemaVersion", "objective", "operation", "sourceMode", "sources", "mode",
           "profile", "credentialProfileRef", "requestedViews", "registry", "limits", "acceptIncompleteInventory",
           "knowledgeRequirements"}
_DOCUMENT_FIELDS = {"objective": "objective", "mode": "mode", "operation": "operation",
                    "profile": "profile", "credential profile": "credentialProfileRef"}
_STRUCTURED_DOCUMENT_FIELDS = {"registry": "registry", "requested views": "requestedViews",
                               "knowledge requirements": "knowledgeRequirements"}


def _location(value):
    if not isinstance(value, str) or not value.strip():
        raise RegistryError("INVALID_SCOPE", ("sources.location",))
    value = value.strip()
    if "://" in value:
        try:
            address = urlsplit(value)
            port = address.port
        except ValueError:
            raise RegistryError("INVALID_SCOPE", ("sources.location",)) from None
        if (address.scheme != "https" or not address.hostname or address.username is not None
                or address.password is not None or address.query or address.fragment
                or port == 0 or not address.path.strip("/")):
            raise RegistryError("INVALID_SCOPE", ("sources.location",))
        return "GIT_URL", value
    if not Path(value).is_absolute():
        raise RegistryError("INVALID_SCOPE", ("sources.location",))
    return "LOCAL_PATH", value


def inventory_scope(registry, app_code):
    rule = registry.get("repositoryDiscovery")
    if not rule:
        raise RegistryError("NEEDS_INPUT", ("repositoryDiscovery",))
    pairs = {row["id"]: row["code"] for row in registry["appCodes"] if app_code in (row["code"], row["id"])}
    if not pairs:
        raise RegistryError("NOT_FOUND")
    return rule, pairs


def _inventory_candidate(scan, location):
    kind, location = _location(location)
    if kind != "GIT_URL":
        return None
    url = urlsplit(location)
    if url.port is not None or url.hostname.casefold() != scan["host"].casefold():
        return None
    path = url.path.rstrip("/").removesuffix(".git").casefold()
    matches = [item for item in scan["result"]["repositories"] if item["disposition"] == "candidate"
               and path == ("/" + item["owner"] + "/" + item["name"]).casefold()]
    return matches[0] if len(matches) == 1 else None


def document_intake(path, *, enterprise, actor, policy, protected_values=()):
    locator = Path(path).resolve()
    _authorize(actor, policy, "read_context_document", (enterprise, locator))
    if locator.suffix.casefold() not in {".md", ".txt"}:
        raise RegistryError("INVALID_SCHEMA", ("document",))
    with locator.open("rb") as stream:
        data = stream.read(65537)
    if len(data) > 65536:
        raise RegistryError("BUDGET_EXCEEDED", ("document",))
    try:
        text = data.decode("utf-8")
    except UnicodeError:
        raise RegistryError("INVALID_SCHEMA", ("document",)) from None
    reject_sensitive_intake(text, protected_values)
    digest = hashlib.sha256(data).hexdigest()
    values, provenance = {}, []
    fenced = False
    for index, line in enumerate(text.splitlines(), 1):
        line = line.strip().lstrip(">- ").replace("**", "")
        if line.startswith(("```", "~~~")):
            fenced = not fenced
            continue
        if fenced:
            continue
        key, separator, content = line.partition(":")
        if not separator or not content.strip():
            continue
        key, content = key.strip().casefold(), content.strip().strip("`")
        if key in {"source", "repository", "git url", "local path"}:
            kind, location = _location(content)
            values.setdefault("sources", []).append({"kind": kind, "location": location})
            field = f"sources[{len(values['sources']) - 1}]"
        elif key in _DOCUMENT_FIELDS:
            field = _DOCUMENT_FIELDS[key]
            if field in values and values[field] != content:
                raise RegistryError("DOCUMENT_CONFLICT", (field,))
            values[field] = content
        elif key in _STRUCTURED_DOCUMENT_FIELDS:
            field = _STRUCTURED_DOCUMENT_FIELDS[key]
            try:
                values[field] = json.loads(content)
            except ValueError:
                raise RegistryError("INVALID_SCHEMA", (field,)) from None
        else:
            continue
        provenance.append({"field": field, "line": index, "documentDigest": digest,
                           "origin": "DOCUMENT_ASSERTION", "status": "PROPOSED"})
    return values, provenance


class GuidedSessions:
    def __init__(self, directory, workspace, enterprise, queue, *, protected_values=()):
        self.directory = Path(directory)
        self.workspace = workspace
        self.enterprise = enterprise
        self.queue = queue
        self.protected_values = protected_values

    def _path(self, session):
        return _file(self.directory, session, "session")

    def _read(self, session, actor, policy):
        _authorize(actor, policy, "use_guided_session", (self.enterprise, session))
        record = _read(self._path(session))
        if record.get("id") != session or record.get("enterpriseId") != self.enterprise:
            raise RegistryError("INVALID_SCOPE")
        if record["actor"] != actor:
            raise RegistryError("ACCESS_DENIED")
        if plan_id := record.get("queuePlanId"):
            return self.queue._guided_status(plan_id, session, actor)
        return record

    def _persist(self, record):
        if record.get("queuePlanId") or record.get("readiness", {}).get("readyForGeneration"):
            checkpoint = self.queue._save_guided(record)
            reference = {key: checkpoint[key] for key in ("id", "enterpriseId", "actor", "queuePlanId")}
            if _read(self._path(record["id"]), missing=None) != reference:
                _atomic(self._path(record["id"]), reference)
            return checkpoint
        _atomic(self._path(record["id"]), record)
        return record

    def read(self, session, *, actor, policy):
        return self._read(session, actor, policy)

    def _intake(self, changes, previous, scan=None):
        if not isinstance(changes, dict) or changes.keys() - _INTAKE:
            raise RegistryError("INVALID_SCHEMA", ("intake",))
        reject_sensitive_intake(changes, self.protected_values)
        intake = {**previous, **changes}
        intent = intake.get("operation", "CREATE_OR_EXTEND").upper() if isinstance(
            intake.get("operation", "CREATE_OR_EXTEND"), str) else None
        if intent not in {"CREATE_OR_EXTEND", "CREATE", "ADD", "REFRESH", "EXPLORE"}:
            raise RegistryError("INVALID_SCHEMA", ("operation",))
        intake["operation"] = intent
        if "mode" in intake:
            if intake["mode"] not in ("deterministic", "combined"):
                raise RegistryError("INVALID_INGESTION_MODE")
        if "limits" in intake:
            limits = intake["limits"]
            if not isinstance(limits, dict) or limits.keys() - {"maxFiles", "timeout"}:
                raise RegistryError("INVALID_BUDGET")
            ingestion_settings("deterministic", None, RoleBudget(), limits.get("maxFiles", 500),
                               limits.get("timeout", 30), None)
        if intake.get("sourceMode", "EXPLICIT") not in ("EXPLICIT", "PREFIX_DISCOVERY"):
            raise RegistryError("INVALID_SCHEMA", ("sourceMode",))
        if "acceptIncompleteInventory" in intake and type(intake["acceptIncompleteInventory"]) is not bool:
            raise RegistryError("INVALID_SCHEMA", ("acceptIncompleteInventory",))
        for field in ("profile", "credentialProfileRef"):
            if field in intake and (not isinstance(intake[field], str)
                                    or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", intake[field])):
                raise RegistryError("INVALID_SCHEMA", (field,))
        sources = intake.get("sources", [])
        if not isinstance(sources, list) or len(sources) > 100:
            raise RegistryError("INVALID_SCHEMA", ("sources",))
        existing = {item["location"]: item["repositoryId"] for item in previous.get("sources", [])}
        normalized = {}
        for record in sources:
            if not isinstance(record, dict) or record.keys() - {"kind", "location", "repositoryId", "commit"}:
                raise RegistryError("INVALID_SCHEMA", ("sources",))
            kind, location = _location(record.get("location"))
            if record.get("kind", kind) != kind:
                raise RegistryError("INVALID_SCOPE", ("sources.kind",))
            repo = record.get("repositoryId") or existing.get(location)
            if repo is None:
                candidate = (_inventory_candidate(scan, location)
                             if scan and intake.get("sourceMode") == "PREFIX_DISCOVERY" else None)
                if candidate:
                    registry = _load(self.workspace, self.enterprise)
                    repo = next((item["id"] for item in registry["repositories"]
                                 if item.get("providerId") == candidate["providerId"]
                                 and item.get("providerHost", "").casefold() == scan["host"].casefold()),
                                "repo:" + _digest(candidate["providerId"]))
                elif kind == "GIT_URL":
                    url = urlsplit(location)
                    repo = "repo:" + _digest((url.netloc.casefold(), url.path))
                else:
                    repo = "repo:" + uuid4().hex
            if not _valid_id(repo, "repo"):
                raise RegistryError("INVALID_SCOPE", ("sources.repositoryId",))
            if "commit" in record and (not isinstance(record["commit"], str)
                                       or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", record["commit"])):
                raise RegistryError("INVALID_SCOPE", ("sources.commit",))
            source = {**record, "kind": kind, "location": location, "repositoryId": repo}
            if normalized.setdefault(repo, source) != source:
                raise RegistryError("JOB_CONFLICT")
        intake["sources"] = list(normalized.values())
        if "knowledgeRequirements" in intake:
            intake["knowledgeRequirements"] = acquisition_requirements(intake["knowledgeRequirements"], normalized)
            objective = intake.get("objective")
            if intake["knowledgeRequirements"] and objective is not None and (
                    not isinstance(objective, str) or not objective.strip() or len(objective) > 512):
                raise RegistryError("INVALID_KNOWLEDGE_REQUIREMENTS", ("objective",))
        return intake

    def save(self, changes, *, actor, policy, session=None, document=None, objective_review=None):
        _authorize(actor, policy, "guide_ingestion", self.enterprise)
        if document is not None:
            parsed, provenance = document_intake(document, enterprise=self.enterprise, actor=actor, policy=policy,
                                                protected_values=self.protected_values)
            if any(key in changes and changes[key] != value for key, value in parsed.items()):
                raise RegistryError("DOCUMENT_CONFLICT")
            changes = {**parsed, **changes}
        else:
            provenance = []
        with _locked(self.directory, "sessions.lock"):
            previous = self._read(session, actor, policy) if session else {}
            if previous.get("state") in {"RUNNING", "AWAITING_APPROVAL", "CANCELLED", "FAILED"}:
                raise RegistryError("INVALID_TRANSITION")
            scan = previous.get("inventoryScan")
            intake = self._intake(changes, previous.get("intake", {}), scan)
            proposed, _ = interpret_objective(intake)
            if (objective_review is None and proposed and proposed.get("reviewDigest")
                    and proposed.get("reviewDigest") == previous.get("objectiveReview")):
                objective_review = previous["objectiveReview"]
            interpretation, _ = interpret_objective(intake, objective_review)
            session = session or "session:" + _digest((actor, uuid4().hex))
            questions = []
            if intake["operation"] != "EXPLORE":
                if intake.get("sourceMode") == "PREFIX_DISCOVERY":
                    registry = _load(self.workspace, self.enterprise)
                    if not registry.get("repositoryDiscovery"):
                        questions.append("registry.repositoryDiscovery")
                if not intake["sources"]:
                    questions.append("sources")
                if "mode" not in intake:
                    questions.append("mode")
                elif intake["mode"] == "combined" and not intake.get("profile"):
                    questions.append("profile")
                if intake.get("knowledgeRequirements") and not intake.get("objective"):
                    questions.append("objective")
            record = {"id": session, "enterpriseId": self.enterprise, "actor": actor, "intake": intake,
                      "provenance": previous.get("provenance", []) + provenance,
                      "questions": questions, "state": "NEEDS_INPUT" if questions else "INTAKE_READY"}
            if scan and intake.get("sourceMode") == "PREFIX_DISCOVERY":
                record["inventoryScan"] = scan
            if interpretation:
                record["objectiveInterpretation"] = interpretation
            if objective_review is not None:
                record["objectiveReview"] = objective_review
            _atomic(self._path(session), record)
            return deepcopy(record)

    def update(self, current, *, actor, policy, **updates):
        with _locked(self.directory, "sessions.lock"):
            if self._read(current["id"], actor, policy) != current:
                raise RegistryError("SESSION_STALE")
            return self._persist({**current, **updates})

    def save_readiness(self, current, checked, *, actor, policy):
        previous = current.get("readiness", {})
        retained = set()
        keys = ("baseRevision", "registryRevision", "policyVersion")
        if all(previous.get(key) == checked[key] for key in keys):
            prior_jobs = {job["repositoryId"]: job for job in previous.get("jobs", [])}
            retained = {job["repositoryId"] for job in checked["jobs"]
                        if prior_jobs.get(job["repositoryId"]) == job}
        return self.update(current, actor=actor, policy=policy, readiness=checked,
                           completed={repo: value for repo, value in current.get("completed", {}).items()
                                      if repo in retained},
                           attempts={repo: count for repo, count in current.get("attempts", {}).items()
                                     if repo in retained},
                           state="PLAN_REVIEW" if checked["readyForGeneration"] else "BLOCKED")

    def cancel(self, current, *, actor, policy):
        if current["state"] in {"CANCELLED", "AWAITING_APPROVAL"}:
            raise RegistryError("INVALID_TRANSITION")
        return self.update(current, actor=actor, policy=policy, state="CANCELLED")

    def assess(self, current, runtime, *, actor, policy, policy_version):
        """Assess this session without exposing staged evidence or following unrelated publications."""
        _authorize(actor, policy, "guide_ingestion", self.enterprise)
        ready = current.get("readiness")
        if not ready:
            return {"status": "PLANNED", "objectiveInterpretation": current.get("objectiveInterpretation"),
                    "requirements": []}
        if (ready["policyVersion"] != policy_version
                or _load(self.workspace, self.enterprise)["revision"] != ready["registryRevision"]):
            raise RegistryError("ASSESSMENT_STALE")
        if "objectiveReadiness" not in ready and any(job.get("acquisition") for job in ready["jobs"]):
            raise RegistryError("ASSESSMENT_STALE")
        plan_payload = {key: value for key, value in ready.items() if key not in {"planDigest", "readyForGeneration"}}
        if ready["readyForGeneration"] and ready["planDigest"] != _digest(plan_payload):
            raise RegistryError("ASSESSMENT_STALE")
        graph, publication = None, None
        stored = {}
        if proposal_id := current.get("proposalId"):
            history = list(runtime.store.history(actor=actor, policy=policy))
            active = history[0] if history else None
            if active and active["proposalId"] == proposal_id:
                stored = runtime.store.review(proposal_id, actor=actor, policy=policy)
                graph = runtime.store._graph(active["revision"])
                report = stored["report"]
                if (stored["graph"] != graph or report.get("guidedSessionId") != current["id"]
                        or report.get("planDigest") != ready["planDigest"]):
                    raise RegistryError("ASSESSMENT_STALE")
                publication = {"id": active["publicationId"], "revision": active["revision"]}
            elif any(row["proposalId"] == proposal_id for row in history):
                raise RegistryError("ASSESSMENT_STALE")
        assessments = []
        for job in ready["jobs"]:
            if not job.get("acquisition"):
                continue
            repo = job["repositoryId"]
            scope, binding, reader = structure.preview(runtime, job["approvalId"], actor=actor, policy=policy)
            _authorize(actor, policy, "stage_change", (self.enterprise, repo, scope.commit))
            if (scope.repository_id != repo or reader.snapshot_id != job["snapshotId"]
                    or _digest((str(binding.root.resolve()), binding.expected_origin)) != job["bindingDigest"]):
                raise RegistryError("ASSESSMENT_STALE")
            contribution = (stored["contributions"].get(repo) if graph else
                            current.get("completed", {}).get(repo, {}).get("contribution"))
            if contribution:
                runtime.store.verification_ledger.check_contribution(contribution)
                if contribution["snapshotId"] != job["snapshotId"]:
                    raise RegistryError("ASSESSMENT_STALE")
            elif graph:
                raise RegistryError("ASSESSMENT_STALE")
            assessments.extend(publication_assessment(job, graph, contribution or {}))
        provisional = "INSPECTED" if any(row["status"] == "INSPECTED" for row in assessments) else "PLANNED"
        objective = ready.get("objectiveReadiness")
        return {"status": "PUBLISHED" if graph else provisional,
                "planDigest": ready["planDigest"], "objectiveReadiness": objective,
                "publication": publication, **summarize_assessment(assessments, objective),
                "requirements": assessments}

    def run(self, current, digest, runtime, *, actor, policy, policy_version):
        _authorize(actor, policy, "guide_ingestion", self.enterprise)
        if current["state"] not in {"PLAN_REVIEW", "RUNNING", "FAILED"}:
            raise RegistryError("INVALID_TRANSITION")
        ready = current["readiness"]
        if digest != ready["planDigest"]:
            raise RegistryError("PLAN_MISMATCH")
        with _locked(self.directory, self._path(current["id"]).stem + ".run.lock"):
            approvals = [job["approvalId"] for job in ready["jobs"]]
            checked = preflight(current, approvals, runtime, actor=actor, policy=policy,
                                policy_version=policy_version)
            if checked != ready:
                self.update(current, actor=actor, policy=policy, state="BLOCKED", invalidated=checked)
                raise RegistryError("PLAN_STALE")
            active, previous = runtime.accepted(actor=actor, policy=policy)
            if (active["revision"] if active else None) != ready["baseRevision"]:
                raise RegistryError("PLAN_STALE")
            existing = previous.get("contributions", {})
            completed = current.get("completed", {})
            next_job = next((job for job in ready["jobs"] if job["repositoryId"] not in completed), None)
            if next_job is not None:
                repo = next_job["repositoryId"]
                attempts = {**current.get("attempts", {})}
                attempts[repo] = attempts.get(repo, 0) + 1
                if attempts[repo] > 3:
                    raise RegistryError("RETRY_LIMIT")
                current = self.update(current, actor=actor, policy=policy, state="RUNNING",
                                      attempts=attempts, failure=None)
                checkpoint = {}
                try:
                    scope, binding = runtime.onboarding.resume(next_job["approvalId"], actor=actor, policy=policy)
                    _authorize(actor, policy, "stage_change", (self.enterprise, repo, scope.commit))
                    if next_job["action"] in {"REUSE", "RECONCILE_ONLY"}:
                        candidate = existing[repo]
                        runtime.store.verification_ledger.check_contribution(candidate)
                        checkpoint["operation"] = next_job["action"]
                        checkpoint["correlationCoverage"] = candidate["correlationCoverage"]
                    else:
                        refresh = {repo: next_job["refreshFrom"]} if next_job.get("refreshFrom") else None
                        settings = ingestion_settings(ready["mode"], ready["profile"], RoleBudget(),
                                                      ready["limits"]["maxFiles"], ready["limits"]["timeout"], refresh)
                        staged, _ = runtime.stage(scope, binding, settings, previous, existing, checkpoint.update,
                                                  actor=actor, policy=policy, fingerprint=next_job["fingerprint"],
                                                  configuration=next_job["configuration"])
                        candidate = staged["contributions"][repo]
                except (ModelError, RegistryError) as error:
                    self.update(current, actor=actor, policy=policy, state="FAILED",
                                failure={"repositoryId": repo, "reason": error.code})
                    raise
                completed = {**completed, repo: {"contribution": candidate, "checkpoint": checkpoint}}
                current = self.update(current, actor=actor, policy=policy, completed=completed)
                if len(completed) < len(ready["jobs"]):
                    return self.status(current)
            return self._review_batch(current, ready, runtime, existing, actor=actor, policy=policy)

    def _review_batch(self, current, ready, runtime, existing, *, actor, policy):
        with _locked(self.directory, "sessions.lock"):
            if self._read(current["id"], actor, policy) != current:
                raise RegistryError("SESSION_STALE")
            scopes = [runtime.onboarding.resume(job["approvalId"], actor=actor, policy=policy)[0]
                      for job in ready["jobs"]]
            registry = _load(self.workspace, self.enterprise)
            if registry["revision"] != ready["registryRevision"]:
                raise RegistryError("PLAN_STALE")
            contributions = {**existing, **{repo: item["contribution"]
                                           for repo, item in current["completed"].items()}}
            graph = reconcile(registry, contributions, ledger=runtime.store.verification_ledger)
            proposal = runtime.store.propose(
                graph, scopes[0], base_revision=ready["baseRevision"], actor=actor, policy=policy,
                additional_scopes=scopes[1:], contributions=contributions, registry=registry,
                diff={"guidedSessionId": current["id"], "planDigest": ready["planDigest"]})
            return self.status(self._persist({**current, "state": "AWAITING_APPROVAL", "proposalId": proposal["id"]}))

    @staticmethod
    def status(current):
        return {**current, "completed": {repo: item["checkpoint"]
                                         for repo, item in current.get("completed", {}).items()}}


def preflight(session, approval_ids, runtime, *, actor, policy, policy_version=None):
    """Inspect approved inputs and return a digest-bound plan without starting generation."""
    _authorize(actor, policy, "guide_ingestion", runtime.store.enterprise)
    intake = session["intake"]
    checks, jobs = [], []
    registry = _load(runtime.onboarding.workspace, runtime.store.enterprise)
    active, prior = runtime.accepted(actor=actor, policy=policy)
    accepted = prior.get("contributions", {})
    versions = mechanism_versions()
    mechanism_contract = mechanism_fingerprint()
    limits = {"maxFiles": 500, "timeout": 30, **intake.get("limits", {})}
    if intake.get("mode") and "profile" not in session["questions"]:
        try:
            ingestion_settings(intake["mode"], intake.get("profile"), RoleBudget(),
                               limits["maxFiles"], limits["timeout"], None)
        except RegistryError as error:
            checks.append({"check": "mode", "status": "BLOCKED", "reason": error.code})
    approvals = {}
    for approval in approval_ids:
        try:
            scope, binding = runtime.onboarding.resume(approval, actor=actor, policy=policy)
            if scope.repository_id in approvals:
                raise RegistryError("JOB_CONFLICT")
            approvals[scope.repository_id] = (approval, scope, binding)
        except RegistryError as error:
            checks.append({"check": "sourceApproval", "status": "BLOCKED", "reason": error.code})
    for field in session["questions"]:
        checks.append({"check": field, "status": "NEEDS_INPUT", "reason": "NEEDS_INPUT"})
    if intake["operation"] == "EXPLORE":
        checks.append({"check": "operation", "status": "BLOCKED", "reason": "EXPLORATION_ONLY"})
    intended = {item["repositoryId"]: item for item in intake["sources"]}
    interpretation, requirements = interpret_objective(intake, session.get("objectiveReview"))
    scan = session.get("inventoryScan")
    prefix_scope = intake.get("sourceMode") == "PREFIX_DISCOVERY"
    if prefix_scope:
        try:
            if scan is None:
                raise RegistryError("NEEDS_INPUT")
            rule, pairs = inventory_scope(registry, scan["appCode"])
            if scan["scopeDigest"] != _digest((rule, pairs)):
                raise RegistryError("INVENTORY_STALE")
            if scan["result"]["completeness"] != "complete" and not intake.get("acceptIncompleteInventory"):
                raise RegistryError("INVENTORY_INCOMPLETE")
            checks.append({"check": "prefixInventory", "status": "PASS",
                           "completeness": scan["result"]["completeness"]})
        except RegistryError as error:
            checks.append({"check": "prefixInventory", "status": "BLOCKED", "reason": error.code})
    if approvals.keys() - intended.keys():
        checks.append({"check": "sourceApproval", "status": "BLOCKED", "reason": "OUTSIDE_REQUESTED_SCOPE"})
    for repo, source in sorted(intended.items()):
        try:
            if repo not in approvals:
                raise RegistryError("SOURCE_SCOPE_REQUIRED")
            approval, scope, binding = approvals[repo]
            if prefix_scope:
                observed = _inventory_candidate(scan, source["location"]) if scan else None
                registered = next(item for item in registry["repositories"] if item["id"] == repo)
                if (observed is None or registered.get("providerId") != observed["providerId"]
                        or registered.get("providerHost", "").casefold() != scan["host"].casefold()):
                    raise RegistryError("SOURCE_IDENTITY_MISMATCH")
            if source.get("commit", scope.commit) != scope.commit:
                raise RegistryError("INVALID_SCOPE")
            if source["kind"] == "GIT_URL" and binding.expected_origin != source["location"]:
                raise RegistryError("SOURCE_IDENTITY_MISMATCH")
            if source["kind"] == "LOCAL_PATH" and Path(source["location"]).resolve() != binding.root.resolve():
                raise RegistryError("SOURCE_IDENTITY_MISMATCH")
            _authorize(actor, policy, "stage_change", (scope.enterprise, repo, scope.commit))
            explicit, applications, modules = repository_ownership(registry, repo)
            if not modules and (len(applications) > 1 or not explicit and not applications):
                raise RegistryError("NEEDS_INPUT")
            reader = SnapshotReader(runtime.onboarding.workspace, scope, binding, actor=actor, policy=policy,
                                    protected_values=runtime.protected_values)
            roles = []
            if intake.get("mode") == "combined":
                if not runtime.adapter_factory:
                    raise RegistryError("MODEL_ADAPTER_REQUIRED")
                generator, verifier = runtime.adapter_factory.roles(intake.get("profile"))
                validate_roles(reader, generator, verifier, "1")
                for operation in ("generate_candidates", "verify_candidates"):
                    _authorize(actor, policy, operation, (scope.enterprise, repo, scope.commit))
                for role in (generator, verifier):
                    try:
                        _authorize(actor, policy, "model_egress",
                                   (scope.enterprise, repo, scope.commit, role.destination))
                    except RegistryError:
                        raise RegistryError("MODEL_EGRESS_DENIED") from None
                    roles.append([role.identity, role.version, role.destination])
            before = accepted.get(repo, {})
            structural = {key: item for key, item in registry.get("structuralProvenance", {}).items()
                          if item["repositoryId"] == repo}
            ownership = [sorted(applications) if not modules else [],
                         [[path, owner] for path, owner in sorted(modules.items())]]
            inputs = (ownership, versions, mechanism_contract, roles, policy_version,
                      intake.get("mode"), intake.get("profile"), limits)
            configuration = _digest((*inputs, structure.VERSION, structural) if structural else inputs)
            fingerprint = _digest((reader.snapshot_id, configuration))
            refresh_from = None
            if before and before.get("guidedConfiguration") == configuration and before["snapshotId"] != reader.snapshot_id:
                for receipt_id in before["extractionReceipts"]:
                    receipt = runtime.store.verification_ledger._get("extraction", receipt_id)
                    if receipt.get("snapshotId") == before["snapshotId"]:
                        refresh_from = receipt["commit"]
                        _authorize(actor, policy, "refresh_source",
                                   (scope.enterprise, repo, refresh_from, scope.commit))
                        break
            if (policy_version and before.get("guidedFingerprint") == fingerprint
                    and before.get("mechanismFingerprint") == mechanism_contract):
                runtime.store.verification_ledger.check_contribution(before)
                action = ("REUSE" if prior["registry"]["revision"] == registry["revision"]
                          else "RECONCILE_ONLY")
            else:
                action = "REFRESH" if before else "INITIAL"
            requested = [item for item in requirements if item["repositoryId"] == repo]
            acquisition = (assess_acquisition(reader, registry, requested, ownership=ownership,
                                               coverage=before.get("coverageReport", {})
                                               if action in {"REUSE", "RECONCILE_ONLY"} else {},
                                               mechanisms=MECHANISMS, roles=roles,
                                               objective_id=interpretation["id"]) if requested else None)
            jobs.append({"repositoryId": repo, "commit": scope.commit, "approvalId": approval,
                         "snapshotId": reader.snapshot_id, "fingerprint": fingerprint,
                         "bindingDigest": _digest((str(binding.root.resolve()), binding.expected_origin)),
                         "configuration": configuration, "refreshFrom": refresh_from,
                         "action": action, "adapterVersions": versions, "technicalOwnership": ownership,
                         "mechanismFingerprint": mechanism_contract,
                         **({"acquisition": acquisition} if acquisition is not None else {}),
                         "moduleCandidates": reader.inventory["moduleCandidates"],
                         "structuralReadiness": {"status": "APPROVED_PARTIAL" if structural else "NOT_ASSESSED",
                                                 "approvedComponents": len(structural),
                                                 "assessmentCommand": "guide structure",
                                                 "completeTopology": False},
                         "inventory": {"files": len(reader.inventory["files"]),
                                       "truncated": reader.inventory["truncated"],
                                       **({"excludedDependencyLinks": reader.inventory["excludedDependencyLinks"]}
                                          if "excludedDependencyLinks" in reader.inventory else {})}})
            checks.append({"check": "source", "repositoryId": repo, "status": "PASS"})
        except RegistryError as error:
            checks.append({"check": "source", "repositoryId": repo, "status": "BLOCKED", "reason": error.code})
    payload = {"sessionId": session["id"], "intakeDigest": _digest((intake, session["provenance"], scan)),
               **({"acquisitionObjective": intake.get("objective")} if requirements else {}),
               **({"objectiveInterpretation": interpretation,
                   "objectiveReadiness": objective_readiness(interpretation, jobs, checks, requirements)}
                  if interpretation else {}),
               "registryRevision": registry["revision"],
               "baseRevision": active["revision"] if active else None, "mode": intake.get("mode"),
               "profile": intake.get("profile"), "policyVersion": policy_version, "limits": limits,
               "jobs": jobs, "checks": checks}
    ready = bool(jobs) and all(check["status"] == "PASS" for check in checks)
    return {**payload, "readyForGeneration": ready,
            "planDigest": _digest(payload) if ready else None}
