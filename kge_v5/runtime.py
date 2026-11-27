"""Connect approved local source onboarding to durable ingestion and review."""

from kge_v5.agents import RoleBudget
from kge_v5.evidence import SnapshotReader
from kge_v5.execution import ingestion_settings, review_extraction
from kge_v5.extraction import extract_snapshot
from kge_v5.freshness import refresh_inputs, refresh_proposal
from kge_v5.reconcile import prepare_contribution, stage_contribution
from kge_v5.registry import RegistryError, _digest, _load


def _ownership(registry, repository_id):
    repository = next((item for item in registry["repositories"] if item["id"] == repository_id), None)
    if repository is None:
        return None
    code = repository["appCodeId"]
    return (code, sorted(item["id"] for item in registry["applications"] if item["appCodeId"] == code),
            sorted((item["id"], item["applicationId"], item.get("sourcePath", ""))
                   for item in registry["modules"] if item["repositoryId"] == repository_id))


class IngestionRuntime:
    def __init__(self, onboarding, queue, store, *, adapter_factory=None, protected_values=()):
        self.onboarding = onboarding
        self.queue = queue
        self.store = store
        self.adapter_factory = adapter_factory
        self.protected_values = tuple(protected_values)

    def create(self, approvals, *, actor, policy, mode=None, profile=None, budget=RoleBudget(),
               max_files=500, timeout=30, refresh_from=None):
        scopes = [self.onboarding.resume(item, actor=actor, policy=policy)[0] for item in approvals]
        settings = (ingestion_settings(mode, profile, budget, max_files, timeout, refresh_from)
                    if mode is not None else None)
        if settings is None and (profile is not None or refresh_from is not None or budget != RoleBudget()
                                 or max_files != 500 or timeout != 30):
            raise RegistryError("INVALID_INGESTION_MODE")
        return self.queue.create(scopes, actor=actor, policy=policy, settings=settings)

    def run_next(self, plan_id, approvals, *, actor, policy, review_source=None):
        """Run a queue step from persisted source approvals. Publication requires its own review."""
        resolved = {}
        for item in approvals:
            scope, binding = self.onboarding.resume(item, actor=actor, policy=policy)
            if scope.repository_id in resolved and resolved[scope.repository_id][0] != scope:
                raise RegistryError("JOB_CONFLICT")
            resolved[scope.repository_id] = (scope, binding)

        def work(job, registry_revision, settings, checkpoint):
            repository_id = job["repositoryId"]
            if repository_id not in resolved:
                raise RegistryError("SOURCE_SCOPE_REQUIRED")
            scope, binding = resolved[repository_id]
            if (scope.registry_revision, scope.commit) != (registry_revision, job["commit"]):
                raise RegistryError("INVALID_SCOPE")
            registry = _load(self.onboarding.workspace, scope.enterprise)
            repository = next(item for item in registry["repositories"] if item["id"] == repository_id)
            modules = {item["sourcePath"]: item["applicationId"] for item in registry["modules"]
                       if item["repositoryId"] == repository_id and "sourcePath" in item}
            apps = [item["id"] for item in registry["applications"] if item["appCodeId"] == repository["appCodeId"]]
            if not modules and len(apps) != 1:
                raise RegistryError("NEEDS_INPUT", ("moduleApplications",))
            if settings is not None and review_source is not None:
                raise RegistryError("INVALID_INGESTION_MODE")
            reader = SnapshotReader(self.onboarding.workspace, scope, binding, actor=actor, policy=policy,
                                    protected_values=self.protected_values)
            ledger = self.store.verification_ledger
            if settings is not None:
                checkpoint({"snapshotId": reader.snapshot_id})
            active = next(iter(self.store.history(actor=actor, policy=policy)), None)
            existing = {}
            if active is not None:
                previous = self.store.review(active["proposalId"], actor=actor, policy=policy)
                if "contributions" not in previous:
                    raise RegistryError("RUNTIME_STATE_UNAVAILABLE")
                existing = previous["contributions"]
            paths = retired = None
            incomplete_changes = False
            source_base = settings["refreshFrom"].get(repository_id) if settings is not None else None
            prior = existing.get(repository_id)
            reusable = (settings is not None and settings["mode"] == "deterministic" and source_base is None
                        and prior is not None and prior["snapshotId"] == reader.snapshot_id
                        and "coverageReport" in prior and previous.get("registry")
                        and previous["registry"]["revision"] != registry["revision"]
                        and _ownership(previous["registry"], repository_id) == _ownership(registry, repository_id))
            if source_base is not None:
                baseline = existing.get(repository_id, {}).get("snapshotId")
                expected = "snap:" + _digest({"enterprise": scope.enterprise, "repository": repository_id,
                                               "commit": source_base})
                if baseline != expected:
                    raise RegistryError("REFRESH_BASE_MISMATCH")
                change = refresh_proposal(self.onboarding.workspace, previous["graph"], scope, binding, source_base,
                                          actor=actor, policy=policy)
                paths, modified, retired = refresh_inputs(reader, change)
                if paths is not None and settings["mode"] == "combined":
                    graph = previous["graph"]
                    linked = {citation for item in change["impacted"]
                              for citation in graph[item["kind"]][item["id"]].get("evidenceIds", [])}
                    paths = set(paths) | {graph["evidence"][key]["path"] for key in linked
                                          if graph["evidence"][key]["repositoryId"] == repository_id}
                    paths -= retired - modified
                retired.update(modified)
                incomplete_changes = change["truncated"]
            if reusable:
                contribution = prior
                report = contribution["coverageReport"]
                checkpoint({"coverage": {key: report[key] for key in ("state", "inventory", "totals", "reasons")},
                            "extractorVersions": report["adapterVersions"], "operation": "reuse"})
            else:
                extracted = extract_snapshot(reader, module_paths=modules, paths=paths, ledger=ledger,
                                             max_files=settings["limits"]["maxFiles"] if settings else 500)
                reviewed = None
                if settings is not None:
                    report = extracted["coverageReport"]
                    checkpoint({"coverage": {key: report[key] for key in ("state", "inventory", "totals", "reasons")},
                                "extractorVersions": extracted["adapterVersions"], "operation": "refresh"
                                if source_base is not None else "ingest"})
                    if settings["mode"] == "combined":
                        reviewed = review_extraction(reader, extracted, settings, self.adapter_factory, ledger,
                                                     checkpoint, actor=actor, policy=policy)
                elif review_source is not None:
                    reviewed = review_source(reader)
                contribution = prepare_contribution(repository_id, None if modules else apps[0], extracted,
                                                    reviewed=reviewed, module_applications=modules, ledger=ledger)
            staged = stage_contribution(registry, existing, contribution, ledger=ledger, retired_paths=retired,
                                        incomplete_changes=incomplete_changes)
            proposal = self.store.propose(staged["model"], scope,
                                          base_revision=active["revision"] if active else None,
                                          actor=actor, policy=policy, diff=staged["diff"],
                                          contributions=staged["contributions"], registry=registry)
            return proposal["id"]

        return self.queue.run_next(plan_id, work, actor=actor, policy=policy, checkpoint_work=True)
