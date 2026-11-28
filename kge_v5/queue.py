"""Durable sequential ingestion queue for reviewed source revisions."""

from pathlib import Path

from kge_v5.ingestion_plan import plan_ingestion
from kge_v5.ontology import ModelError
from kge_v5.publication import _atomic, _file, _locked, _read
from kge_v5.registry import RegistryError, _authorize, _digest, _load


class IngestionQueue:
    def __init__(self, directory, workspace, enterprise, store):
        self.directory = Path(directory)
        self.workspace = workspace
        self.enterprise = enterprise
        self.store = store

    def _save_guided(self, record):
        """Persist a batch plan and its checkpoint under the session transaction lock."""
        digest = record["readiness"].get("planDigest")
        plan_id = ("guided-plan:" + _digest((self.enterprise, record["id"], digest))
                   if digest else record["queuePlanId"])
        checkpoint = {**record, "queuePlanId": plan_id}
        _atomic(_file(self.directory / "guided", plan_id, "guided-plan"), checkpoint)
        return checkpoint

    def _guided_status(self, plan_id, session_id, actor):
        record = _read(_file(self.directory / "guided", plan_id, "guided-plan"))
        if (record.get("id"), record.get("enterpriseId"), record.get("actor"), record.get("queuePlanId")) != (
                session_id, self.enterprise, actor, plan_id):
            raise RegistryError("INVALID_SCOPE")
        return record

    def create(self, scopes, *, actor, policy, settings=None):
        plan = plan_ingestion(self.workspace, self.enterprise, scopes, actor=actor, policy=policy, settings=settings)
        path = _file(self.directory, plan["id"], "plan")
        with _locked(self.directory, "queue.lock"):
            previous = _read(path, missing=None)
            if previous is not None:
                return previous
            _atomic(path, plan)
        return plan

    def _load(self, plan_id):
        path = _file(self.directory, plan_id, "plan")
        plan = _read(path)
        if plan.get("enterpriseId") != self.enterprise or plan.get("id") != plan_id:
            raise RegistryError("INVALID_SCOPE")
        return path, plan

    def status(self, plan_id, *, actor, policy):
        _authorize(actor, policy, "read_ingestion", (self.enterprise, plan_id))
        return self._load(plan_id)[1]

    def _compatible_registry_scope(self, latest, registry, repository):
        if latest["source"]["registryRevision"] == registry["revision"]:
            return True
        record = next((item for item in registry["repositories"] if item["id"] == repository), None)
        if record is None:
            return False
        app_code = record.get("appCodeId")
        if app_code is None or record.get("ownershipMode") == "repository":
            return False
        graph = self.store._graph(latest["revision"])
        owned = {edge["to"] for edge in graph["assertions"].values()
                 if edge["from"] == app_code and edge["type"] == "CONTAINS"}
        current_apps = {item["id"] for item in registry["applications"] if item.get("appCodeId") == app_code}
        previous_apps = {item_id for item_id in owned
                         if graph["concepts"][item_id]["kind"] == "Application"}
        return repository in owned and current_apps == previous_apps

    def run_next(self, plan_id, work, *, actor, policy, checkpoint_work=False):
        """Run one approved source job or recover an already published proposal."""
        _authorize(actor, policy, "run_ingestion", (self.enterprise, plan_id))
        with _locked(self.directory, "queue.lock"):
            path, plan = self._load(plan_id)
            publications = list(self.store.history(actor=actor, policy=policy))
            by_proposal = {item["proposalId"]: item for item in publications}
            latest_by_repository = {}
            for entry in publications:
                if entry.get("kind") == "rollback":
                    break
                for source in entry.get("sources", [entry["source"]]):
                    latest_by_repository.setdefault(source["repositoryId"], {**entry, "source": source})
            for job in plan["jobs"]:
                if job["state"] == "AWAITING_APPROVAL" and job.get("proposalId") in by_proposal:
                    job["state"] = "PUBLISHED"
                    job["revision"] = by_proposal[job["proposalId"]]["revision"]
                elif job["state"] == "AWAITING_APPROVAL":
                    try:
                        self.store._check_rejected(job["proposalId"])
                    except RegistryError as error:
                        if error.code != "PROPOSAL_REJECTED":
                            raise
                        job.update(state="REJECTED", diagnostic=error.code)
            _atomic(path, plan)
            for job in plan["jobs"]:
                if job["state"] in {"AWAITING_APPROVAL", "FAILED"}:
                    return plan
                if job["state"] not in {"QUEUED", "RUNNING"}:
                    continue
                registry = _load(self.workspace, self.enterprise)
                if registry["revision"] != plan["registryRevision"]:
                    job.update(state="FAILED", diagnostic="REGISTRY_STALE_BASE")
                    _atomic(path, plan)
                    return plan
                target = (self.enterprise, job["repositoryId"], job["commit"])
                _authorize(actor, policy, "queue_approved_source", target)
                latest = latest_by_repository.get(job["repositoryId"])
                settings = plan.get("settings")
                if (settings is None and latest and latest["source"]["commit"] == job["commit"]
                        and self._compatible_registry_scope(latest, registry, job["repositoryId"])):
                    job.update(state="REUSED", revision=latest["revision"])
                    _atomic(path, plan)
                    return plan
                job["state"] = "RUNNING"
                job["attempt"] += 1
                if settings is not None:
                    job["execution"] = {"mode": settings["mode"], "limits": settings["limits"],
                                        "profile": settings["profile"]}
                _atomic(path, plan)
                try:
                    def checkpoint(fields):
                        job.setdefault("execution", {}).update(fields)
                        _atomic(path, plan)

                    arguments = (dict(job), plan["registryRevision"])
                    proposal_id = (work(*arguments, settings, checkpoint) if checkpoint_work else work(*arguments))
                    proposal = self.store.review(proposal_id, actor=actor, policy=policy)
                    source = proposal["source"]
                    if (source["repositoryId"] != job["repositoryId"] or source["commit"] != job["commit"]
                            or source["registryRevision"] != plan["registryRevision"]):
                        raise RegistryError("JOB_CONFLICT")
                    job.update(state="AWAITING_APPROVAL", proposalId=proposal_id)
                except (RegistryError, ModelError) as error:
                    job.update(state="FAILED", diagnostic=error.code)
                _atomic(path, plan)
                return plan
        return plan

    def change_job(self, plan_id, repository, action, *, actor, policy):
        transitions = {
            "retry": ({"FAILED", "DEFERRED", "REJECTED"}, "QUEUED"),
            "defer": ({"QUEUED", "FAILED", "AWAITING_APPROVAL"}, "DEFERRED"),
            "cancel": ({"QUEUED", "FAILED", "AWAITING_APPROVAL", "DEFERRED"}, "CANCELLED"),
            "reject": ({"AWAITING_APPROVAL"}, "REJECTED"),
        }
        if action not in transitions:
            raise RegistryError("INVALID_ACTION")
        _authorize(actor, policy, "control_ingestion", (self.enterprise, plan_id, repository, action))
        before, after = transitions[action]
        with _locked(self.directory, "queue.lock"):
            path, plan = self._load(plan_id)
            job = next((job for job in plan["jobs"] if job["repositoryId"] == repository), None)
            if job is None or job["state"] not in before:
                raise RegistryError("JOB_CONFLICT")
            if action in {"cancel", "reject"} and job.get("proposalId"):
                self.store.reject(job["proposalId"], actor=actor, policy=policy)
            job["state"] = after
            if after == "QUEUED":
                job.pop("diagnostic", None)
                job.pop("proposalId", None)
            _atomic(path, plan)
        return plan
