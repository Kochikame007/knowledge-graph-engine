"""Deterministic queue records used by the ingestion coordinator."""

from kge_v5.registry import RegistryError, _authorize, _digest, _load
from kge_v5.source import SourceScope


def plan_ingestion(workspace, enterprise, scopes, *, actor, policy, settings=None):
    """Preview one job per approved repository at the current registry revision."""
    _authorize(actor, policy, "plan_ingestion", enterprise)
    registry = _load(workspace, enterprise)
    revision = registry["revision"]
    known = {entry["id"] for entry in registry["repositories"]}
    by_repository = {}
    for scope in scopes:
        if not isinstance(scope, SourceScope):
            raise RegistryError("SOURCE_SCOPE_REQUIRED")
        if (scope.enterprise != enterprise or scope.registry_revision != revision
                or scope.repository_id not in known):
            raise RegistryError("INVALID_SCOPE")
        _authorize(actor, policy, "queue_approved_source",
                   (enterprise, scope.repository_id, scope.commit))
        if by_repository.setdefault(scope.repository_id, scope.commit) != scope.commit:
            raise RegistryError("JOB_CONFLICT")
    jobs = [
        {"repositoryId": repository, "commit": commit}
        for repository, commit in sorted(by_repository.items())
    ]
    payload = {"enterpriseId": enterprise, "registryRevision": revision, "jobs": jobs}
    if settings is not None:
        if settings["refreshFrom"].keys() - by_repository.keys():
            raise RegistryError("INVALID_SCOPE")
        payload["settings"] = settings
    return {"id": "plan:" + _digest(payload), **payload,
            "jobs": [{**job, "state": "QUEUED", "attempt": 0} for job in jobs]}
