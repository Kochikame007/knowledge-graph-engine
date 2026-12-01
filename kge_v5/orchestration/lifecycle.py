"""Guided intake and readiness over the existing registry, runtime and queue."""

from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
from time import monotonic
from urllib.parse import urlsplit
from uuid import uuid4

from kge_v5.sources import structure
from kge_v5.acquisition.adaptive_execution import (
    adaptive_contract, adaptive_role, adaptive_verifier_role, verification_capabilities,
)
from kge_v5.agents import RoleBudget, validate_role_declarations
from kge_v5.acquisition.declarative import ACQUISITION_CATEGORIES, available_capabilities, capability_refs
from kge_v5.sources.evidence import SnapshotReader, reject_sensitive_intake
from kge_v5.execution import ingestion_settings
from kge_v5.providers.fixture_qualification import fixture_usage_report
from kge_v5.providers.local_http_qualification import AngularLocalHttpQualification, LocalHttpQualification, PetclinicRelevance
from kge_v5.proof.guided_http import check_relevance_dispatch
from kge_v5.orchestration.direct_http_review import check_direct_request
from kge_v5.orchestration.direct_http_profile import EXACT_DIRECT_HTTP
from kge_v5.acquisition.mechanism_catalog import MECHANISMS, mechanism_fingerprint, mechanism_versions
from kge_v5.acquisition.ingestion_plan import (
    DEFAULT_ASSESSMENT_BATCH_SIZE, GUIDED_REPOSITORY_LIMIT, acquisition_requirements, assess_acquisition,
    interpret_objective, objective_readiness, publication_assessment, requirement_id, summarize_assessment,
)
from kge_v5.graph.ontology import ModelError
from kge_v5.graph.publication import _atomic, _file, _locked, _read, _timestamp
from kge_v5.graph.reconcile import reconcile
from kge_v5.sources.registry import (
    RegistryError, _authorize, _digest, _load, _valid_id, independent_modules, repository_ownership,
)
from kge_v5.sources.source import _checkout_root, _checked_commit, snapshot_identity
from kge_v5.providers.supervised_exchange import (
    LIVE_VERSION, WIRE_BYTES, ExchangeWaiting, check_offline_packet, check_offline_registry, check_offline_response,
    check_packet_protection, check_response, profile_digest, roles_for, route_key, usage_report, validate_profile,
)
from kge_v5.providers.supervised_relay import (
    check_approval, check_reply, claim_send, outgoing_message, relay_ledger, require_window,
)


_INTAKE = {"schemaVersion", "objective", "operation", "sourceMode", "sources", "mode",
           "profile", "credentialProfileRef", "requestedViews", "registry", "limits", "acceptIncompleteInventory",
           "knowledgeRequirements", "supervisedExchange"}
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
        readiness = record.get("readiness", {})
        if record.get("queuePlanId") or readiness.get("readyForGeneration") or readiness.get("assessment", {}).get("assessed"):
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
            if intake["mode"] not in ("deterministic", "combined", "adaptive", "declarative"):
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
        if not isinstance(sources, list) or len(sources) > GUIDED_REPOSITORY_LIMIT:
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
        if "supervisedExchange" in intake:
            supervised = validate_profile(intake["supervisedExchange"])
            if (intake.get("mode") != "adaptive" or intake.get("profile", "supervised") != "supervised"
                    or intake.get("sourceMode", "EXPLICIT") != "EXPLICIT" or len(normalized) != 1
                    or normalized.get(supervised["repositoryId"], {}).get("commit") != supervised["commit"]):
                raise RegistryError("INVALID_SUPERVISED_PROFILE")
            intake.update(profile="supervised", supervisedExchange=supervised)
        if "knowledgeRequirements" in intake:
            intake["knowledgeRequirements"] = acquisition_requirements(intake["knowledgeRequirements"], normalized)
            objective = intake.get("objective")
            if intake["knowledgeRequirements"] and objective is not None and (
                    not isinstance(objective, str) or not objective.strip() or len(objective) > 512):
                raise RegistryError("INVALID_KNOWLEDGE_REQUIREMENTS", ("objective",))
        return intake

    def save(self, changes, *, actor, policy, session=None, document=None, objective_review=None, creation=None):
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
            if creation is not None:
                identifier, review_digest, validate_creation = creation
                if session is not None or _read(self._path(identifier), missing=None) is not None:
                    raise RegistryError("SESSION_STALE")
                validate_creation()
            previous = self._read(session, actor, policy) if session else {}
            if previous.get("state") in {"RUNNING", "WAITING_FOR_RESPONSE", "AWAITING_APPROVAL", "CANCELLED", "FAILED"}:
                raise RegistryError("INVALID_TRANSITION")
            if any({"fixtureUsage", "supervisedUsage", "localHttpUsage"} & state.keys()
                   for state in previous.get("adaptiveCheckpoints", {}).values()):
                raise RegistryError("ADAPTIVE_CHECKPOINT_STALE")
            scan = previous.get("inventoryScan")
            intake = self._intake(changes, previous.get("intake", {}), scan)
            proposed, _ = interpret_objective(intake)
            if (objective_review is None and proposed and proposed.get("reviewDigest")
                    and proposed.get("reviewDigest") == previous.get("objectiveReview")):
                objective_review = previous["objectiveReview"]
            interpretation, _ = interpret_objective(intake, objective_review)
            session = identifier if creation is not None else session or "session:" + _digest((actor, uuid4().hex))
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
                elif intake["mode"] in {"combined", "adaptive"} and not intake.get("profile"):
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
            if creation is not None:
                record["intakeCreation"] = review_digest
                record["intakeCreatedAt"] = _timestamp()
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
        plan_repositories = {job["repositoryId"] for job in checked["jobs"]}
        if any(("supervisedUsage" in state or ({"fixtureUsage", "localHttpUsage"} & state.keys()) and repo not in retained)
               for repo, state in current.get("adaptiveCheckpoints", {}).items()):
            raise RegistryError("ADAPTIVE_CHECKPOINT_STALE")
        adaptive = ({"adaptiveCheckpoints": {repo: state for repo, state in current.get("adaptiveCheckpoints", {}).items()
                                             if repo in retained}} if "adaptiveCheckpoints" in current else {})
        return self.update(current, actor=actor, policy=policy, readiness=checked, failure=None, invalidated=None,
                           deferred=[repo for repo in current.get("deferred", ()) if repo in plan_repositories],
                           jobFailures={repo: code for repo, code in current.get("jobFailures", {}).items()
                                        if repo in retained},
                           completed={repo: value for repo, value in current.get("completed", {}).items()
                                      if repo in retained},
                           attempts={repo: count for repo, count in current.get("attempts", {}).items()
                                     if repo in retained},
                           state="PLAN_REVIEW" if checked["readyForGeneration"] else (
                               "ASSESSING" if checked["assessment"]["pending"] else "BLOCKED"), **adaptive)

    def cancel(self, current, *, actor, policy):
        if current["state"] in {"CANCELLED", "AWAITING_APPROVAL"}:
            raise RegistryError("INVALID_TRANSITION")
        return self.update(current, actor=actor, policy=policy, state="CANCELLED")

    def control_job(self, current, repository, action, *, actor, policy):
        if (current["state"] not in {"PLAN_REVIEW", "RUNNING", "FAILED"}
                or "supervisedExchange" in current["intake"]
                or any(job.get("nativeHttpSelection") or job.get("petclinicRelevance") for job in current["readiness"]["jobs"])):
            raise RegistryError("INVALID_TRANSITION")
        _authorize(actor, policy, "control_ingestion",
                   (self.enterprise, current["queuePlanId"], repository, action))
        deferred = set(current.get("deferred", ()))
        if (repository not in {job["repositoryId"] for job in current["readiness"]["jobs"]}
                or repository in current.get("completed", {})
                or (repository in deferred) != (action == "retry")):
            raise RegistryError("JOB_CONFLICT")
        if action == "defer":
            deferred.add(repository)
        else:
            deferred.remove(repository)
        return self.status(self.update(current, actor=actor, policy=policy, deferred=sorted(deferred)))

    def assess(self, current, runtime, *, actor, policy, policy_version):
        """Assess this session without exposing staged evidence or following unrelated publications."""
        _authorize(actor, policy, "guide_ingestion", self.enterprise)
        ready = current.get("readiness")
        if not ready:
            return {"status": "PLANNED", "objectiveInterpretation": current.get("objectiveInterpretation"),
                    "progress": self._progress(current), "requirements": []}
        if (ready["policyVersion"] != policy_version
                or _load(self.workspace, self.enterprise)["revision"] != ready["registryRevision"]):
            raise RegistryError("ASSESSMENT_STALE")
        if "objectiveReadiness" not in ready and any(job.get("acquisition") for job in ready["jobs"]):
            raise RegistryError("ASSESSMENT_STALE")
        plan_payload = {key: value for key, value in ready.items()
                        if key not in {"planDigest", "readyForGeneration", "supervisedApprovalDigest"}}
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
        assessments, validated_checkouts = [], set()
        for job in ready["jobs"]:
            if not job.get("acquisition"):
                continue
            repo = job["repositoryId"]
            scope, binding = runtime.onboarding.resume(job["approvalId"], actor=actor, policy=policy)
            _authorize(actor, policy, "stage_change", (self.enterprise, repo, scope.commit))
            binding_digest = _revalidate_checkout(scope, binding, validated_checkouts,
                                                   metadata_only=ready["profile"] == EXACT_DIRECT_HTTP)
            if (scope.repository_id != repo or snapshot_identity(scope) != job["snapshotId"]
                    or binding_digest != job["bindingDigest"]):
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
        _, requested = interpret_objective(current["intake"], current.get("objectiveReview"))
        required = {requirement_id(objective["objectiveId"], row) for row in requested if row.get("required", True)}
        unassessed = required - {row["requirementId"] for row in assessments}
        summary = summarize_assessment(assessments, objective)
        open_required = sorted(set(summary["openRequiredRequirementIds"]) | unassessed)
        progress = self._progress({**current, "state": "PUBLISHED"} if graph else current)
        return {"status": "PUBLISHED" if graph else provisional,
                "planDigest": ready["planDigest"], "objectiveReadiness": objective,
                "publication": publication, **summary, "progress": progress,
                "requirementStatuses": dict(sorted(Counter(row["status"] for row in assessments).items())),
                "requirementsTotal": len(assessments), "requirements": assessments[:256],
                "openRequiredRequirementCount": len(open_required), "openRequiredRequirementIds": open_required[:256]}

    def prepare_native(self, current, digest, runtime, *, actor, policy, policy_version, relevance=False):
        _authorize(actor, policy, "guide_ingestion", self.enterprise)
        ready = current.get("readiness", {})
        marker = "petclinicRelevance" if relevance else "nativeHttpSelection"
        jobs = [job for job in ready.get("jobs", ()) if job.get(marker)]
        if (current["state"] not in {"PLAN_REVIEW", "RUNNING", "FAILED"} or not digest
                or ready.get("planDigest") != digest or len(jobs) != 1):
            raise RegistryError("PLAN_MISMATCH")
        job, = jobs
        with _locked(self.directory, self._path(current["id"]).stem + ".run.lock"):
            if self._read(current["id"], actor, policy) != current:
                raise RegistryError("SESSION_STALE")
            if job["repositoryId"] in current.get("completed", {}) or job["repositoryId"] in current.get("deferred", ()):
                raise RegistryError("JOB_CONFLICT")
            checked = preflight(current, [row["approvalId"] for row in ready["jobs"]], runtime,
                                actor=actor, policy=policy, policy_version=policy_version, validate_only=True)
            if ready != checked:
                raise RegistryError("PLAN_STALE")
            scope, binding = runtime.onboarding.resume(job["approvalId"], actor=actor, policy=policy)
            context = {"session": current["id"], "ready": ready, "objective": current["intake"]["objective"]}
            profile = runtime.adapter_factory.guided_http_profile(ready["profile"]) if relevance else None
            if relevance and not isinstance(profile, PetclinicRelevance):
                raise RegistryError("PLAN_STALE")
            return runtime.prepare_native_http(scope, binding, context, actor=actor, policy=policy, relevance=profile)

    def run(self, current, digest, runtime, *, actor, policy, policy_version, repository=None,
            supervised_response=None, trusted_usage=None, native_approval=None, dispatch_approval=None,
            expected_checkpoint=None, dispatch_deadline=None, browser_dispatch=None, browser_base=None):
        _authorize(actor, policy, "guide_ingestion", self.enterprise)
        supervised = current["intake"].get("supervisedExchange")
        live = supervised and supervised.get("version") == LIVE_VERSION
        states = {"PLAN_REVIEW", "RUNNING", "WAITING_FOR_RESPONSE"} if supervised else {"PLAN_REVIEW", "RUNNING", "FAILED"}
        if current["state"] not in states or (not supervised and (supervised_response is not None or trusted_usage is not None)):
            raise RegistryError("INVALID_TRANSITION")
        if trusted_usage is not None and (supervised_response is None or live):
            raise RegistryError("INVALID_SUPERVISED_RESPONSE")
        ready = current["readiness"]
        native = any(job.get("nativeHttpSelection") for job in ready["jobs"])
        direct = runtime.paired_native_profile(ready["profile"])
        exact = runtime.exact_native_http if ready["profile"] == EXACT_DIRECT_HTTP else None
        if digest != ready["planDigest"]:
            raise RegistryError("PLAN_MISMATCH")
        factory = runtime.adapter_factory if not supervised and ready.get("profile") else None
        local_http = factory and isinstance(factory.guided_http_profile(ready.get("profile")), LocalHttpQualification)
        with _locked(self.directory, self._path(current["id"]).stem + ".run.lock"):
            if ((supervised or local_http or native or expected_checkpoint is not None)
                    and self._read(current["id"], actor, policy) != current):
                raise RegistryError("SESSION_STALE")
            if expected_checkpoint is not None:
                if dispatch_deadline is not None and monotonic() >= dispatch_deadline:
                    raise RegistryError("SESSION_REQUIRED")
                first = next(iter(pending_guided_jobs(current)), None)
                if expected_checkpoint != _digest(current) or first is None or repository != first:
                    raise RegistryError("SESSION_STALE")
                if unfinished_guided_attempt(current, first):
                    raise RegistryError("RECONCILE_REQUIRED")
            if supervised and "routes" in supervised:
                saved = current.get("adaptiveCheckpoints", {}).get(supervised["repositoryId"], {}).get(
                    "supervisedUsage", {})
                if current["state"] == "WAITING_FOR_RESPONSE" or isinstance(saved, dict) and "waiting" in saved:
                    check_offline_packet(supervised, saved, session_id=current["id"])
            if live:
                def authorize_relay():
                    approval, approval_digest = _live_approval(runtime, current, ready, actor, policy)
                    require_window(approval)
                    return approval, approval_digest

                approval, approval_digest = authorize_relay()
                if saved.get("waiting"):
                    relay_ledger(saved, approval_digest)
            approvals = [job["approvalId"] for job in ready["jobs"]]
            checked = preflight(current, approvals, runtime, actor=actor, policy=policy,
                                policy_version=policy_version, validate_only=True)
            if dispatch_deadline is not None and monotonic() >= dispatch_deadline:
                raise RegistryError("SESSION_REQUIRED")
            if checked != ready:
                self.update(current, actor=actor, policy=policy, state="BLOCKED", invalidated=checked)
                raise RegistryError("PLAN_STALE")
            active, previous = runtime.accepted(actor=actor, policy=policy)
            if browser_base is not None and active != browser_base:
                raise RegistryError("STALE_BASE")
            if (active["revision"] if active else None) != ready["baseRevision"]:
                raise RegistryError("PLAN_STALE")
            existing = previous.get("contributions", {})
            completed = current.get("completed", {})
            deferred = set(current.get("deferred", ()))
            pending = pending_guided_jobs(current)
            if repository is not None and repository not in pending:
                raise RegistryError("JOB_CONFLICT")
            next_job = pending.get(repository) if repository else next(iter(pending.values()), None)
            native_job = next_job and next_job.get("nativeHttpSelection")
            relevance_job = next_job and next_job.get("petclinicRelevance")
            if (native_job or direct) and native_approval is None:
                raise RegistryError("APPROVAL_REQUIRED")
            if native_approval is not None and not (native_job or direct):
                raise RegistryError("INVALID_TRANSITION")
            if direct:
                audit, direct_extracts, direct_binding = check_direct_request(
                    runtime, direct, current, native_approval, actor=actor, policy=policy)
            if relevance_job and dispatch_approval is None:
                raise RegistryError("APPROVAL_REQUIRED")
            if dispatch_approval is not None and not relevance_job:
                raise RegistryError("INVALID_TRANSITION")
            if relevance_job:
                profile = factory.guided_http_profile(ready["profile"])
                def authorize_dispatch():
                    return check_relevance_dispatch(runtime.store.verification_ledger, dispatch_approval,
                                                    actor=actor, policy=policy, session=current["id"], ready=ready,
                                                    profile=profile)
                authorize_dispatch()
            if next_job is not None:
                if dispatch_deadline is not None and monotonic() >= dispatch_deadline:
                    raise RegistryError("SESSION_REQUIRED")
                repo = next_job["repositoryId"]
                attempts = {**current.get("attempts", {})}
                if supervised:
                    saved = current.get("adaptiveCheckpoints", {}).get(repo, {}).get("supervisedUsage", {})
                    if supervised_response is not None:
                        check_response(saved, supervised_response)
                        check_packet_protection(saved["waiting"], runtime.protected_values)
                        if "routes" in supervised:
                            check_offline_response(supervised, supervised_response)
                        if live:
                            check_reply(runtime.supervised_authority, supervised, saved, approval,
                                        approval_digest, supervised_response)
                            approval, _ = authorize_relay()
                            require_window(approval, packet=saved["waiting"]["exchange"])
                    elif saved.get("waiting"):
                        return self._supervised_packet(current, next_job, runtime, actor, policy)
                else:
                    attempts[repo] = attempts.get(repo, 0) + 1
                    if attempts[repo] > 3:
                        raise RegistryError("RETRY_LIMIT")
                applying_live_reply = live and supervised_response is not None
                if not applying_live_reply:
                    current = self.update(current, actor=actor, policy=policy, state="RUNNING",
                                          attempts=attempts, failure=None,
                                          **({"directNativeApproval": native_approval} if direct else {}))
                checkpoint = {}
                try:
                    scope, binding = runtime.onboarding.resume(next_job["approvalId"], actor=actor, policy=policy)
                    _authorize(actor, policy, "stage_change", (self.enterprise, repo, scope.commit))
                    if applying_live_reply:
                        _guided_roles(runtime, scope, current["intake"], actor, policy)
                    if next_job["action"] in {"REUSE", "RECONCILE_ONLY"}:
                        candidate = existing[repo]
                        runtime.store.verification_ledger.check_contribution(candidate)
                        checkpoint["operation"] = next_job["action"]
                        checkpoint["correlationCoverage"] = candidate["correlationCoverage"]
                    else:
                        refresh = {repo: next_job["refreshFrom"]} if next_job.get("refreshFrom") else None
                        deterministic_provider = next_job.get("deterministicHttpProvider") is True
                        mode = "deterministic" if deterministic_provider else ready["mode"]
                        settings = ingestion_settings(mode, None if deterministic_provider or native else ready["profile"], RoleBudget(),
                                                      ready["limits"]["maxFiles"], ready["limits"]["timeout"], refresh)
                        adaptive = None
                        if mode == "adaptive":
                            def save_adaptive(record):
                                nonlocal current
                                progress = {}
                                if supervised:
                                    progress["state"] = ("WAITING_FOR_RESPONSE"
                                                         if record.get("supervisedUsage", {}).get("waiting")
                                                         else "RUNNING")
                                current = self.update(current, actor=actor, policy=policy, adaptiveCheckpoints={
                                    **current.get("adaptiveCheckpoints", {}), repo: deepcopy(record)}, **progress)

                            adaptive = {"job": next_job, "objective": ready.get("acquisitionObjective"),
                                        "resume": current.get("adaptiveCheckpoints", {}).get(repo),
                                        "checkpoint": save_adaptive}
                            if local_http:
                                adaptive["session"] = current["id"]
                            if relevance_job:
                                adaptive.update(dispatch_authority=authorize_dispatch, ready_plan=ready)
                            if supervised:
                                adaptive.update(supervised=supervised, session=current["id"],
                                                response=supervised_response, trusted_usage=trusted_usage)
                            if live:
                                def accept_relay(record):
                                    approved, bound_digest = authorize_relay()
                                    key, receipt, usage = check_reply(runtime.supervised_authority, supervised,
                                                                      record, approved, bound_digest,
                                                                      supervised_response)
                                    relay_ledger(record, bound_digest)["replies"][key] = receipt
                                    record["attempts"][-1]["replyReceiptDigest"] = _digest(receipt)
                                    return usage

                                adaptive.update(relay_authorize=authorize_relay, relay_accept=accept_relay,
                                                relay_digest=approval_digest)
                        native_selection = ({"session": current["id"], "ready": ready,
                                             "objective": current["intake"]["objective"]}, native_approval) if native_job else None
                        staged, _ = runtime.stage(scope, binding, settings, previous, existing, checkpoint.update,
                                                  actor=actor, policy=policy, fingerprint=next_job["fingerprint"],
                                                  configuration=next_job["configuration"], adaptive=adaptive,
                                                  exact_profile=exact,
                                                  **({"direct_selection": (direct_extracts[repo], audit)} if direct else
                                                     {"native_selection": native_selection} if native_job else {}),
                                                  **({"declarative": next_job} if ready["mode"] == "declarative" else {}))
                        candidate = staged["contributions"][repo]
                except ExchangeWaiting:
                    return self._supervised_packet(current, next_job, runtime, actor, policy)
                except (ModelError, RegistryError) as error:
                    if applying_live_reply and current["state"] == "WAITING_FOR_RESPONSE" and error.code in {
                            "ACCESS_DENIED", "REGISTRY_STALE_BASE", "SUPERVISED_EXPIRED",
                            "MODEL_EGRESS_DENIED", "VERIFICATION_EGRESS_DENIED",
                            "SUPERVISED_NOT_YET_AUTHORIZED", "SUPERVISED_APPROVAL_REQUIRED",
                            "SUPERVISED_APPROVAL_MISMATCH"}:
                        raise
                    failure = {"repositoryId": repo, "reason": error.code}
                    if browser_dispatch and expected_checkpoint is not None and direct:
                        failure.update(browserDispatch=browser_dispatch, attempt=attempts[repo])
                    self.update(current, actor=actor, policy=policy, state="FAILED", failure=failure,
                                jobFailures={**current.get("jobFailures", {}), repo: error.code})
                    raise
                completed = {**completed, repo: {"contribution": candidate, "checkpoint": checkpoint}}
                failures = {key: code for key, code in current.get("jobFailures", {}).items() if key != repo}
                adaptive = ({"adaptiveCheckpoints": {key: value for key, value in current["adaptiveCheckpoints"].items()
                                                     if key != repo or {"fixtureUsage", "supervisedUsage"} & value.keys()}}
                            if "adaptiveCheckpoints" in current else {})
                current = self.update(current, actor=actor, policy=policy, completed=completed, jobFailures=failures,
                                      **adaptive)
                if len(completed) < len(ready["jobs"]):
                    return self.status(current)
            if deferred:
                return self.status(current)
            if supervised_response is not None and next_job is None:
                raise RegistryError("SUPERVISED_RESPONSE_MISMATCH")
            return self._review_batch(current, ready, runtime, existing, actor=actor, policy=policy,
                                      direct_binding=direct_binding if direct else None)

    def _supervised_packet(self, current, job, runtime, actor, policy):
        with _locked(self.directory, "sessions.lock"):
            if self._read(current["id"], actor, policy) != current:
                raise RegistryError("SESSION_STALE")
            scope, binding = runtime.onboarding.resume(job["approvalId"], actor=actor, policy=policy)
            _guided_roles(runtime, scope, current["intake"], actor, policy)
            supervised = current["intake"]["supervisedExchange"]
            if "routes" in supervised and (
                    _revalidate_checkout(scope, binding, set()) != job["bindingDigest"]
                    or snapshot_identity(scope) != job["snapshotId"]):
                raise RegistryError("ADAPTIVE_CHECKPOINT_STALE")
            audit = current["adaptiveCheckpoints"][job["repositoryId"]]["supervisedUsage"]
            if "routes" in supervised:
                check_offline_packet(supervised, audit, session_id=current["id"])
            waiting = audit["waiting"]
            check_response(audit, {"exchange": waiting["exchange"], "plan": None})
            check_packet_protection(waiting, runtime.protected_values)
            if supervised.get("version") == LIVE_VERSION:
                approval, digest = _live_approval(runtime, current, current["readiness"], actor, policy)
                require_window(approval, packet=waiting["exchange"])
                relay_ledger(audit, digest)
                if len(outgoing_message(approval["framing"], waiting)) > WIRE_BYTES:
                    raise RegistryError("BUDGET_EXCEEDED")
            return {**self.status(current), "supervisedRequest": waiting["request"], "exchange": waiting["exchange"]}

    def claim_supervised_send(self, session_id, digest, runtime, *, actor, policy, policy_version, chat_id, message):
        """Persist one claim for this exact outgoing message. The host performs any relay separately."""
        _authorize(actor, policy, "guide_ingestion", self.enterprise)
        with _locked(self.directory, self._path(session_id).stem + ".run.lock"):
            current = self._read(session_id, actor, policy)
            profile = current["intake"].get("supervisedExchange", {})
            if profile.get("version") != LIVE_VERSION or current["state"] != "WAITING_FOR_RESPONSE":
                raise RegistryError("INVALID_TRANSITION")
            ready = current["readiness"]
            if digest != ready["planDigest"]:
                raise RegistryError("PLAN_MISMATCH")
            approval, bound_digest = _live_approval(runtime, current, ready, actor, policy)
            if preflight(current, ready["approvalIds"], runtime, actor=actor, policy=policy,
                         policy_version=policy_version, validate_only=True) != ready:
                raise RegistryError("PLAN_STALE")
            checkpoints = deepcopy(current["adaptiveCheckpoints"])
            ledger = checkpoints[profile["repositoryId"]]["supervisedUsage"]
            check_offline_packet(profile, ledger, session_id=session_id)
            check_packet_protection(ledger["waiting"], runtime.protected_values)
            approval, bound_digest = _live_approval(runtime, current, ready, actor, policy)
            claim = claim_send(profile, ledger, approval, bound_digest, chat_id=chat_id, message=message)
            self.update(current, actor=actor, policy=policy, adaptiveCheckpoints=checkpoints)
            return claim

    def _review_batch(self, current, ready, runtime, existing, *, actor, policy, direct_binding=None):
        with _locked(self.directory, "sessions.lock"):
            if self._read(current["id"], actor, policy) != current:
                raise RegistryError("SESSION_STALE")
            scopes = [runtime.onboarding.resume(job["approvalId"], actor=actor, policy=policy)[0]
                      for job in ready["jobs"]]
            registry = _load(self.workspace, self.enterprise)
            if registry["revision"] != ready["registryRevision"]:
                raise RegistryError("PLAN_STALE")
            staged = {repo: item["contribution"] for repo, item in current["completed"].items()}
            expected = {job["repositoryId"]: job for job in ready["jobs"]}
            if staged.keys() != expected.keys() or any(
                    candidate.get("guidedFingerprint") != expected[repo]["fingerprint"]
                    or candidate.get("mechanismFingerprint") != expected[repo]["mechanismFingerprint"]
                    for repo, candidate in staged.items()):
                raise RegistryError("PLAN_STALE")
            contributions = {**existing, **staged}
            graph = reconcile(registry, contributions, ledger=runtime.store.verification_ledger)
            if direct_binding and graph["bindings"].get(direct_binding["id"]) != direct_binding:
                raise RegistryError("VERIFICATION_MISMATCH")
            proposal = runtime.store.propose(
                graph, scopes[0], base_revision=ready["baseRevision"], actor=actor, policy=policy,
                additional_scopes=scopes[1:], contributions=contributions, registry=registry,
                diff={"guidedSessionId": current["id"], "planDigest": ready["planDigest"]})
            return self.status(self._persist({**current, "state": "AWAITING_APPROVAL", "proposalId": proposal["id"]}))

    @staticmethod
    def _progress(current):
        readiness = current.get("invalidated") or current.get("readiness", {})
        assessment = readiness.get("assessment", {})
        deferred = set(current.get("deferred", ()))
        legacy_failure = current.get("failure")
        failed = set(current.get("jobFailures", ())) | ({legacy_failure["repositoryId"]} if legacy_failure else set())
        failed -= deferred
        objective = readiness.get("objectiveReadiness")
        if objective and (deferred or failed):
            reasons = set(objective["reasons"])
            reasons.update({"REPOSITORY_JOB_DEFERRED"} if deferred else ())
            reasons.update({"REPOSITORY_JOB_FAILED"} if failed else ())
            objective = {**objective, "reasons": sorted(reasons),
                         "status": "PARTIAL" if objective["supportedWorkIdentified"] else "BLOCKED"}
        requested = len(current["intake"]["sources"])
        return {**{key: assessment.get(key, 0) for key in ("assessed", "denied", "unavailable", "blocked")},
                "requested": assessment.get("requested", requested), "pending": assessment.get("pending", requested),
                "completedJobs": len(current.get("completed", {})), "deferredJobs": len(deferred), "failedJobs": len(failed),
                "objectiveReadiness": objective,
                "publicationState": current["state"] if current["state"] in {"AWAITING_APPROVAL", "PUBLISHED"}
                else "NOT_STAGED"}

    @classmethod
    def status(cls, current, *, include_details=True):
        result = {**current, "progress": cls._progress(current),
                  "completed": {repo: item["checkpoint"] for repo, item in current.get("completed", {}).items()}}
        if (failure := current.get("failure")) and "browserDispatch" in failure:
            result["failure"] = {key: failure[key] for key in ("repositoryId", "reason")}
        result.pop("adaptiveCheckpoints", None)
        result.pop("intakeCreation", None)
        result.pop("intakeCreatedAt", None)
        fixture = next((record["fixtureUsage"] for record in current.get("adaptiveCheckpoints", {}).values()
                        if "fixtureUsage" in record), None)
        if fixture:
            result["fixtureUsage"] = fixture_usage_report(fixture)
        supervised = next((record["supervisedUsage"] for record in current.get("adaptiveCheckpoints", {}).values()
                           if "supervisedUsage" in record), None)
        if supervised and include_details:
            result["supervisedUsage"] = usage_report(supervised)
        for key in ("readiness", "invalidated"):
            if result.get(key):
                result[key] = readiness_view(result[key], summary_only=True, include_details=include_details)
        if not include_details or _large_assessment(current.get("readiness", {})):
            result["completed"] = {}
            result.pop("jobFailures", None)
            result.pop("attempts", None)
        return result


def pending_guided_jobs(current):
    return {job["repositoryId"]: job for job in current["readiness"]["jobs"]
            if job["repositoryId"] not in current.get("completed", {})
            and job["repositoryId"] not in current.get("deferred", ())}


def unfinished_guided_attempt(current, repository):
    return repository not in current.get("completed", {}) and current.get("attempts", {}).get(repository, 0) > 0


def _large_assessment(readiness):
    assessment = readiness.get("assessment", {})
    return assessment.get("batchCount", 0) > 1 or assessment.get("requested", 0) > DEFAULT_ASSESSMENT_BATCH_SIZE


def readiness_view(readiness, *, summary_only=False, include_details=True):
    """Keep large-scope CLI responses bounded while retaining the full checkpoint."""
    if include_details and not _large_assessment(readiness):
        return readiness
    limit = 0 if summary_only or not include_details else DEFAULT_ASSESSMENT_BATCH_SIZE
    return {**{key: value for key, value in readiness.items() if key != "approvalIds"},
            "jobs": [{key: job[key] for key in ("repositoryId", "action", "snapshotId")}
                     for job in readiness["jobs"][:limit]], "checks": readiness["checks"][:limit],
            "detailsTruncated": True}


def _guided_roles(runtime, scope, intake, actor, policy):
    mode = intake.get("mode")
    if mode not in {"combined", "adaptive"}:
        return []
    supervised = intake.get("supervisedExchange")
    http = runtime.adapter_factory.guided_http_profile(intake.get("profile")) if runtime.adapter_factory else None
    if http:
        if mode != "adaptive" or supervised:
            raise RegistryError("GUIDED_HTTP_SCOPE_MISMATCH")
        if isinstance(http, AngularLocalHttpQualification):
            http.check_intake(intake)
            if scope.repository_id == http.provider[0]:
                http.authorize(scope, actor, policy, provider=True)
                return []
        elif len(intake.get("sources", ())) != 1:
            raise RegistryError("GUIDED_HTTP_SCOPE_MISMATCH")
        http.authorize(scope, actor, policy)
    if not supervised and not runtime.adapter_factory:
        raise RegistryError("MODEL_ADAPTER_REQUIRED")
    if supervised:
        roles = roles_for(supervised, scope, actor, policy, check_expiry=False)
        if "routes" in supervised:
            check_offline_registry(supervised, _load(runtime.onboarding.workspace, scope.enterprise))
    elif mode == "combined":
        generator, verifier = runtime.adapter_factory.roles(intake.get("profile"))
        validate_role_declarations(generator, verifier, "1", runtime.protected_values)
        roles = [generator, verifier]
    else:
        profile = intake.get("profile")
        generator = adaptive_role(runtime.adapter_factory, profile, runtime.protected_values)
        verifier = adaptive_verifier_role(runtime.adapter_factory, profile, generator, runtime.protected_values)
        roles = [generator, verifier] if verifier else [generator]
    for operation in ("generate_candidates", "verify_candidates"):
        _authorize(actor, policy, operation, (scope.enterprise, scope.repository_id, scope.commit))
    for index, role in enumerate(roles):
        try:
            _authorize(actor, policy, "model_egress",
                       (scope.enterprise, scope.repository_id, scope.commit, role.destination))
        except RegistryError:
            reason = "VERIFICATION_EGRESS_DENIED" if mode == "adaptive" and index == 1 else "MODEL_EGRESS_DENIED"
            raise RegistryError(reason) from None
    if not supervised and any(role.diagnostics_only for role in roles):
        raise RegistryError("MODEL_SOURCE_ISOLATION_UNVERIFIED")
    if mode == "adaptive" and not supervised and (fixture := runtime.adapter_factory.fixture_profile(intake.get("profile"))):
        if len(intake.get("sources", ())) != 1:
            raise RegistryError("FIXTURE_PROFILE_SCOPE_MISMATCH")
        fixture.authorize(scope, actor, policy)
    return [[role.identity, role.version, role.destination] for role in roles]


def _revalidate_checkout(scope, binding, validated, *, metadata_only=False):
    checkout = (binding.root, scope.commit, binding.expected_origin)
    if checkout not in validated:
        _checked_commit(_checkout_root(binding), scope.commit, binding.expected_origin, metadata_only=metadata_only)
        validated.add(checkout)
    return _digest((str(binding.root.resolve()), binding.expected_origin))


def _assessment_jobs(batches, eligible, prior, *, validate_only):
    """Select one stable partition and retry failed assessments after untouched work."""
    cached = {job["repositoryId"]: job for job in prior.get("jobs", ())}
    failed = {check["repositoryId"]: check for check in prior.get("checks", ())
              if check.get("assessmentFingerprint") and check["status"] == "BLOCKED"}
    jobs, checks, pending = {}, {}, set()
    for repo, (job, *_) in eligible.items():
        fingerprint = job["assessmentFingerprint"]
        previous = cached.get(repo, {})
        if previous and all(previous.get(key) == value for key, value in job.items()):
            jobs[repo] = previous
        elif failed.get(repo, {}).get("assessmentFingerprint") == fingerprint:
            checks[repo] = failed[repo]
        else:
            pending.add(repo)
    selection = set()
    if not validate_only:
        candidates = pending or checks.keys()
        selection = next((selected for batch in batches if (selected := candidates & set(batch))), set())
    return jobs, checks, selection


def _live_approval(runtime, session, ready, actor, policy):
    return check_approval(runtime.supervised_authority, session, ready, actor, policy, runtime.protected_values)


def preflight(session, approval_ids, runtime, *, actor, policy, policy_version=None, validate_only=False):
    """Recheck whole-scope authority and advance at most one assessment partition."""
    _authorize(actor, policy, "guide_ingestion", runtime.store.enterprise)
    intake = session["intake"]
    checks, source_checks, eligible = [], {}, {}
    registry = _load(runtime.onboarding.workspace, runtime.store.enterprise)
    active, prior = runtime.accepted(actor=actor, policy=policy)
    accepted = prior.get("contributions", {})
    versions = mechanism_versions()
    mechanism_contract = mechanism_fingerprint()
    limits = {"maxFiles": 500, "timeout": 30, **intake.get("limits", {})}
    native = runtime.native_profile(intake.get("profile"))
    direct = runtime.paired_native_profile(intake.get("profile"))
    exact = runtime.exact_native_http if intake.get("profile") == EXACT_DIRECT_HTTP else None
    if intake.get("profile") == EXACT_DIRECT_HTTP and exact is None:
        raise RegistryError("INVALID_LOCAL_HTTP_PROFILE")
    if intake.get("mode") and "profile" not in session["questions"]:
        try:
            if native:
                if intake["mode"] != "deterministic" or limits["maxFiles"] > 500 or limits["timeout"] > 120:
                    raise RegistryError("GUIDED_HTTP_SCOPE_MISMATCH")
                native.check_intake(intake)
                if direct and limits != {"maxFiles": native.max_files, "timeout": native.timeout}:
                    raise RegistryError("GUIDED_HTTP_SCOPE_MISMATCH")
            ingestion_settings(intake["mode"], None if native else intake.get("profile"), RoleBudget(),
                               limits["maxFiles"], limits["timeout"], None)
        except RegistryError as error:
            checks.append({"check": "mode", "status": "BLOCKED", "reason": error.code})
    approvals = {}
    approval_ids = sorted(approval_ids)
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
    review_required = interpretation and interpretation["status"] == "PROPOSED"
    if review_required:
        checks.append({"check": "objectiveReview", "status": "NEEDS_INPUT", "reason": "OBJECTIVE_REVIEW_REQUIRED"})
    adaptive = adaptive_contract() if intake.get("mode") == "adaptive" else None
    supervised = intake.get("supervisedExchange")
    http = (runtime.adapter_factory.guided_http_profile(intake.get("profile"))
            if adaptive and runtime.adapter_factory else None)
    fixture = (runtime.adapter_factory.fixture_profile(intake.get("profile"))
               if adaptive and not supervised and runtime.adapter_factory else None)
    declarative = intake.get("mode") == "declarative"
    if (adaptive or declarative) and not requirements and not review_required:
        checks.append({"check": "knowledgeRequirements", "status": "NEEDS_INPUT",
                       "reason": "REVIEWED_ACQUISITION_REQUIRED"})
    by_repo = {}
    for requirement in requirements:
        by_repo.setdefault(requirement["repositoryId"], []).append(requirement)
    scan = session.get("inventoryScan")
    intake_digest = _digest((intake, session["provenance"], scan))
    base_revision = active["revision"] if active else None
    size = runtime.assessment_batch_size
    repositories = sorted(intended)
    batches = [repositories[index:index + size] for index in range(0, len(repositories), size)]
    assessment_inputs = (1, intake_digest, interpretation, registry["revision"], base_revision,
                         policy_version, mechanism_contract, structure.VERSION, size)
    if fixture:
        assessment_inputs = (*assessment_inputs, fixture.digest)
    if http:
        assessment_inputs = (*assessment_inputs, http.digest)
    if native:
        assessment_inputs = (*assessment_inputs, native.digest)
    if intake.get("mode") == "deterministic" and runtime.deployment_declaration:
        assessment_inputs = (*assessment_inputs, runtime.deployment_declaration.digest)
    assessment_input = _digest((*assessment_inputs, adaptive) if adaptive else assessment_inputs)
    checkpoint = session.get("readiness", {})
    if checkpoint.get("assessment", {}).get("inputDigest") != assessment_input:
        checkpoint = {}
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
    validated_checkouts = set()
    for repo in repositories:
        source = intended[repo]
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
            independent = independent_modules(registry, repo)
            explicit = explicit or bool(independent)
            if not modules and (len(applications) > 1 or not explicit and not applications):
                raise RegistryError("NEEDS_INPUT")
            if isinstance(http, LocalHttpQualification) and http.session_id != session["id"]:
                raise RegistryError("INVALID_LOCAL_HTTP_SESSION")
            if isinstance(http, PetclinicRelevance) and limits["maxFiles"] > 500:
                raise RegistryError("INVALID_BUDGET")
            roles = _guided_roles(runtime, scope, intake, actor, policy)
            native_caller = bool(native and repo == native.caller[0])
            if native:
                native.authorize(scope, actor, policy, provider=not native_caller)
            if declarative:
                for permission in ("generate_candidates", "verify_candidates"):
                    _authorize(actor, policy, permission, (scope.enterprise, repo, scope.commit))
                ontology = "1.2" if independent else "1.1"
                capabilities = available_capabilities(runtime.acquisition, repo, by_repo.get(repo, ()), ontology,
                                                       actor=actor, policy=policy)
                references = capability_refs(capabilities)
            binding_digest = _revalidate_checkout(scope, binding, validated_checkouts, metadata_only=exact is not None)
            if direct:
                native.check_checkout(scope, binding)
            snapshot = snapshot_identity(scope)
            before = accepted.get(repo, {})
            structural = {key: item for key, item in registry.get("structuralProvenance", {}).items()
                          if item["repositoryId"] == repo}
            ownership = [sorted(applications) if not modules else [],
                         [[path, owner] for path, owner in sorted((modules | independent).items())]]
            inputs = (ownership, versions, mechanism_contract, roles, policy_version,
                      intake.get("mode"), intake.get("profile"), limits)
            if (not direct and intake.get("mode") == "deterministic" and runtime.adapter_factory
                    and (http_provider := runtime.adapter_factory.guided_http_provider(scope))):
                http_provider.authorize(scope, actor, policy, provider=True)
                inputs = (*inputs, ("guided-http-provider", http_provider.digest))
            declaration = runtime.declaration_profile(scope) if intake.get("mode") == "deterministic" else None
            if declaration:
                declaration.authorize(scope, actor, policy)
                inputs = (*inputs, ("deployment-declaration", declaration.digest))
            if adaptive:
                inputs = (*inputs, adaptive, interpretation, by_repo.get(repo, []))
            if fixture:
                inputs = (*inputs, fixture.digest)
            if http:
                inputs = (*inputs, http.digest)
            if native:
                inputs = (*inputs, native.digest)
            if supervised:
                inputs = (*inputs, profile_digest(supervised))
            if declarative:
                inputs = (*inputs, "declarative", ontology, references, interpretation, by_repo.get(repo, []))
            configuration = _digest((*inputs, structure.VERSION, structural) if structural else inputs)
            fingerprint = _digest((snapshot, configuration))
            refresh_from = None
            if before and before.get("guidedConfiguration") == configuration and before["snapshotId"] != snapshot:
                for receipt_id in before["extractionReceipts"]:
                    receipt = runtime.store.verification_ledger._get("extraction", receipt_id)
                    if receipt.get("snapshotId") == before["snapshotId"]:
                        refresh_from = receipt["commit"]
                        _authorize(actor, policy, "refresh_source",
                                   (scope.enterprise, repo, refresh_from, scope.commit))
                        break
            reusable_adaptive = not adaptive or all(row["status"] in {"ESTABLISHED", "DETERMINISTIC_INSPECTION"}
                                                   for row in before.get("adaptiveAssessment", {}).get("requirements", ()))
            reusable_declarative = not declarative or (
                before.get("declarativeAssessment", {}).get("status") == "VERIFIED_AWAITING_PUBLICATION"
                and not before["declarativeAssessment"]["diagnostics"])
            relevance_caller = isinstance(http, PetclinicRelevance) and repo == http.caller[0]
            if (policy_version and not declaration and not native_caller and not relevance_caller and not direct
                    and not (supervised and "routes" in supervised)
                    and before.get("guidedFingerprint") == fingerprint
                    and before.get("mechanismFingerprint") == mechanism_contract and reusable_adaptive
                    and reusable_declarative):
                runtime.store.verification_ledger.check_contribution(before)
                action = ("REUSE" if prior["registry"]["revision"] == registry["revision"]
                          else "RECONCILE_ONLY")
            else:
                action = "REFRESH" if before else "INITIAL"
            job = {"repositoryId": repo, "commit": scope.commit, "approvalId": approval,
                   "snapshotId": snapshot, "fingerprint": fingerprint,
                   "bindingDigest": binding_digest,
                   "configuration": configuration, "refreshFrom": refresh_from,
                   "action": action, "adapterVersions": versions, "technicalOwnership": ownership,
                   "mechanismFingerprint": mechanism_contract,
                   "structuralReadiness": {"status": "APPROVED_PARTIAL" if structural else "NOT_ASSESSED",
                                           "approvedComponents": len(structural), "assessmentCommand": "guide structure",
                                           "completeTopology": False}}
            angular_provider = isinstance(http, AngularLocalHttpQualification) and repo == http.provider[0]
            if adaptive and not angular_provider:
                job.update(adaptiveContract=adaptive, adaptivePlanner=roles[0],
                           adaptiveVerifier=roles[1] if len(roles) > 1 else None)
            if angular_provider:
                job["deterministicHttpProvider"] = True
            if fixture:
                job["fixtureQualification"] = fixture.digest
            if http:
                job["guidedHttpProfile"] = http.digest
            if relevance_caller:
                job["petclinicRelevance"] = True
            if native_caller or direct:
                job["guidedHttpProfile"] = native.digest
            if exact:
                job["reviewedInventoryDigest"] = exact.inventory_digest
            if native_caller:
                job["nativeHttpSelection"] = True
            if supervised:
                job["supervisedExchange"] = profile_digest(supervised)
            if declarative:
                job.update(declarativeCapabilities=references, declarativeOntology=ontology)
            job["assessmentFingerprint"] = _digest((assessment_input, job))
            eligible[repo] = (job, scope, binding, roles)
        except RegistryError as error:
            source_checks[repo] = {"status": "BLOCKED", "reason": error.code}
    jobs, failures, selection = _assessment_jobs(batches, eligible, checkpoint,
                                                 validate_only=validate_only or review_required)
    source_checks.update(failures)
    for repo in sorted(selection):
        job, scope, binding, roles = eligible[repo]
        try:
            if exact:
                reader = runtime.snapshot_reader(scope, binding, actor=actor, policy=policy, exact_profile=exact)
            else:
                reader = SnapshotReader(runtime.onboarding.workspace, scope, binding, actor=actor, policy=policy,
                                        protected_values=runtime.protected_values)
            qualified_routes = ({route_key(route): route for route in supervised["routes"]}
                                if supervised and "routes" in supervised else None)
            caller_http = http if not job.get("deterministicHttpProvider") else None
            if caller_http:
                http.check_reads(reader)
                requested = by_repo.get(repo, ())
                if (len(requested) != 1 or requested[0]["category"] != "call"
                        or requested[0].get("format") != (".ts" if isinstance(http, AngularLocalHttpQualification) else ".js")
                        or isinstance(http, AngularLocalHttpQualification) and not requested[0].get("required", True)
                        or requested[0].get("scopeId", repo) != repo):
                    raise RegistryError("GUIDED_HTTP_SCOPE_MISMATCH")
            if job.get("deterministicHttpProvider") and by_repo.get(repo):
                raise RegistryError("GUIDED_HTTP_SCOPE_MISMATCH")
            if qualified_routes and not by_repo.get(repo):
                raise RegistryError("SUPERVISED_SCOPE_MISMATCH")
            if requested := by_repo.get(repo):
                before = accepted.get(repo, {})
                job["acquisition"] = assess_acquisition(
                    reader, registry, requested, ownership=job["technicalOwnership"],
                    coverage=before.get("coverageReport", {}) if job["action"] in {"REUSE", "RECONCILE_ONLY"} else {},
                    mechanisms=MECHANISMS, roles=roles, objective_id=interpretation["id"],
                    qualification_routes=qualified_routes, guided_http_reads=caller_http.extents() if caller_http else None)
                if adaptive:
                    job["acquisition"]["verificationCapabilities"] = verification_capabilities(job["adaptiveVerifier"])
                if declarative:
                    for row in job["acquisition"]["requirements"]:
                        if row["requirement"]["category"] in ACQUISITION_CATEGORIES and not row["deferred"]:
                            row["declarativeCapabilities"] = job["declarativeCapabilities"]
            inventory = reader.inventory
            jobs[repo] = {**job, "moduleCandidates": inventory["moduleCandidates"],
                          "inventory": {"files": len(inventory["files"]), "truncated": inventory["truncated"],
                                        **({"excludedDependencyLinks": inventory["excludedDependencyLinks"]}
                                           if "excludedDependencyLinks" in inventory else {})}}
            source_checks.pop(repo, None)
        except RegistryError as error:
            source_checks[repo] = {"status": "BLOCKED", "reason": error.code,
                                  "assessmentFingerprint": job["assessmentFingerprint"]}
    for repo in repositories:
        check = {"status": "PASS" if repo in jobs else "PENDING_ASSESSMENT"}
        checks.append({"check": "source", "repositoryId": repo, **source_checks.get(repo, check)})
    pending = len(intended) - len(jobs) - len(source_checks)
    denied = sum(item.get("reason") in {"SOURCE_SCOPE_REQUIRED", "ACCESS_DENIED", "REGISTRY_STALE_BASE",
                                      "MODEL_EGRESS_DENIED", "VERIFICATION_EGRESS_DENIED"} for item in source_checks.values())
    unavailable = sum(item.get("reason") in {"SOURCE_NOT_FOUND", "REVISION_UNAVAILABLE", "CHECKOUT_CHANGED",
                                           "DIRTY_CHECKOUT"} for item in source_checks.values())
    assessment = {"inputDigest": assessment_input, "batchSize": size, "batchCount": len(batches),
                  "batchProgress": [{"requested": len(batch), "assessed": len(jobs.keys() & set(batch))}
                                    for batch in batches],
                  "requested": len(intended), "assessed": len(jobs), "pending": pending, "denied": denied,
                  "unavailable": unavailable, "blocked": len(source_checks) - denied - unavailable}
    jobs = [jobs[repo] for repo in sorted(jobs)]
    payload = {"sessionId": session["id"], "intakeDigest": intake_digest,
               **({"acquisitionObjective": intake.get("objective")} if requirements else {}),
               **({"objectiveInterpretation": interpretation,
                   "objectiveReadiness": objective_readiness(interpretation, jobs, checks, requirements)}
                  if interpretation else {}),
               "registryRevision": registry["revision"],
               "baseRevision": base_revision, "mode": intake.get("mode"),
               "profile": intake.get("profile"), "policyVersion": policy_version, "limits": limits,
               "approvalIds": approval_ids, "assessment": assessment, "jobs": jobs, "checks": checks}
    ready = bool(jobs) and all(check["status"] == "PASS" for check in checks)
    if ready and supervised and supervised.get("version") == LIVE_VERSION:
        plan_digest = _digest(payload)
        try:
            _, approval_digest = _live_approval(runtime, session, {**payload, "planDigest": plan_digest}, actor, policy)
        except RegistryError as error:
            return {**payload, "checks": [*checks, {"check": "supervisedApproval", "status": "BLOCKED",
                                                   "reason": error.code}],
                    "readyForGeneration": False, "planDigest": None, "proposedPlanDigest": plan_digest}
        return {**payload, "readyForGeneration": True, "planDigest": plan_digest,
                "supervisedApprovalDigest": approval_digest}
    return {**payload, "readyForGeneration": ready,
            "planDigest": _digest(payload) if ready else None}
