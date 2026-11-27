"""Connect approved local source onboarding to durable ingestion and review."""

from kge_v5.evidence import SnapshotReader
from kge_v5.extraction import extract_snapshot
from kge_v5.reconcile import prepare_contribution, stage_contribution
from kge_v5.registry import RegistryError, _load


class IngestionRuntime:
    def __init__(self, onboarding, queue, store):
        self.onboarding = onboarding
        self.queue = queue
        self.store = store

    def create(self, approvals, *, actor, policy):
        scopes = [self.onboarding.resume(item, actor=actor, policy=policy)[0] for item in approvals]
        return self.queue.create(scopes, actor=actor, policy=policy)

    def run_next(self, plan_id, approvals, *, actor, policy, review_source=None):
        """Run a queue step from persisted source approvals. Publication requires its own review."""
        resolved = {}
        for item in approvals:
            scope, binding = self.onboarding.resume(item, actor=actor, policy=policy)
            if scope.repository_id in resolved and resolved[scope.repository_id][0] != scope:
                raise RegistryError("JOB_CONFLICT")
            resolved[scope.repository_id] = (scope, binding)

        def work(job, registry_revision):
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
            reader = SnapshotReader(self.onboarding.workspace, scope, binding, actor=actor, policy=policy)
            extracted = extract_snapshot(reader)
            reviewed = review_source(reader) if review_source is not None else None
            contribution = prepare_contribution(repository_id, None if modules else apps[0], extracted,
                                                reviewed=reviewed, module_applications=modules)
            active = next(iter(self.store.history(actor=actor, policy=policy)), None)
            existing = {}
            if active is not None:
                previous = self.store.review(active["proposalId"], actor=actor, policy=policy)
                if "contributions" not in previous:
                    raise RegistryError("RUNTIME_STATE_UNAVAILABLE")
                existing = previous["contributions"]
            staged = stage_contribution(registry, existing, contribution)
            proposal = self.store.propose(staged["model"], scope,
                                          base_revision=active["revision"] if active else None,
                                          actor=actor, policy=policy, diff=staged["diff"],
                                          contributions=staged["contributions"])
            return proposal["id"]

        return self.queue.run_next(plan_id, work, actor=actor, policy=policy)
