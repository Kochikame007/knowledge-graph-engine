"""Review-only freshness proposals built from approved Git snapshots."""

from pathlib import Path, PurePosixPath
import re

from kge_v5.sources.evidence import Locator
from kge_v5.acquisition.extraction import extract_snapshot
from kge_v5.graph.publication import _atomic, _locked, _read
from kge_v5.graph.reconcile import prepare_contribution, stage_contribution
from kge_v5.sources.registry import RegistryError, _authorize, _load
from kge_v5.sources.source import LocalBinding, SourceScope, _checkout_root, _checked_commit, _excluded, _git


def _changed_paths(raw, max_paths):
    fields = raw.split(b"\x00")
    if not fields or fields[-1] != b"":
        raise RegistryError("INVALID_SOURCE_DIFF")
    fields.pop()
    changes = []
    index = 0
    try:
        while index < len(fields) and len(changes) < max_paths:
            status = fields[index].decode("ascii")
            index += 1
            if not re.fullmatch(r"(?:[AMDTUXB]|[RC][0-9]{1,3})", status):
                raise RegistryError("INVALID_SOURCE_DIFF")
            path = Locator(fields[index].decode("utf-8")).path
            index += 1
            if status.startswith(("R", "C")):
                target = Locator(fields[index].decode("utf-8")).path
                index += 1
                changes.append({"status": status[0], "path": target, "previousPath": path})
            else:
                changes.append({"status": status[0], "path": path})
    except (IndexError, UnicodeError):
        raise RegistryError("INVALID_SOURCE_DIFF") from None
    return changes, index < len(fields)


def refresh_proposal(workspace, graph, scope, binding, previous_commit, *, actor, policy,
                     max_paths=5000):
    """Map source changes to graph evidence without changing the published graph."""
    if (not isinstance(scope, SourceScope) or not isinstance(binding, LocalBinding)
            or scope.repository_id != binding.repository_id):
        raise RegistryError("SOURCE_SCOPE_REQUIRED")
    if (not isinstance(previous_commit, str)
            or not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", previous_commit)):
        raise RegistryError("REVISION_UNAVAILABLE")
    if type(max_paths) is not int or not 1 <= max_paths <= 20000:
        raise RegistryError("INVALID_BUDGET")
    target = (scope.enterprise, scope.repository_id, previous_commit, scope.commit)
    _authorize(actor, policy, "refresh_source", target)
    _authorize(actor, policy, "read_local_source",
               (scope.enterprise, scope.repository_id, scope.commit, binding.root))
    if _load(workspace, scope.enterprise)["revision"] != scope.registry_revision:
        raise RegistryError("REGISTRY_STALE_BASE")
    root = _checkout_root(binding)
    _checked_commit(root, scope.commit, binding.expected_origin)
    raw = _git(root, "diff", "--name-status", "-z", "--no-ext-diff", "--no-textconv",
               "--find-renames", previous_commit, scope.commit, "--", error="REVISION_UNAVAILABLE")
    changes, truncated = _changed_paths(raw, max_paths)
    changes = [change for change in changes if all(
        not _excluded(PurePosixPath(change[field]).parts)
        for field in ("path", "previousPath") if field in change
    )]
    paths = {change["path"] for change in changes}
    paths.update(change["previousPath"] for change in changes if "previousPath" in change)
    manifests = {"pom.xml", "build.gradle", "build.gradle.kts", "package.json", "pyproject.toml", "project.json"}
    has_build_change = any(PurePosixPath(path).name in manifests for path in paths)
    evidence = sorted(
        evidence_id for evidence_id, record in graph.get("evidence", {}).items()
        if record.get("repositoryId") == scope.repository_id
        and (truncated or has_build_change or record.get("path") in paths)
    )
    impacted = set()
    for evidence_id in evidence:
        for reference in graph.get("indexes", {}).get("evidence", {}).get(evidence_id, []):
            impacted.add((reference["kind"], reference["id"]))
    conflicts = sorted(
        item_id for group, item_id in impacted
        if graph[group][item_id].get("properties", {}).get("claimClass") == "normative"
    )
    reextract = {change["path"] for change in changes if change["status"] != "D"}
    if has_build_change:
        absent = {change["path"] for change in changes if change["status"] == "D"}
        absent.update(change["previousPath"] for change in changes if change["status"] == "R")
        reextract.update(graph["evidence"][key]["path"] for key in evidence
                         if graph["evidence"][key].get("path") and graph["evidence"][key]["path"] not in absent)
    return {
        "repositoryId": scope.repository_id, "fromCommit": previous_commit, "toCommit": scope.commit,
        "baseRevision": graph["revision"], "state": "stale" if previous_commit != scope.commit else "current",
        "changes": changes, "truncated": truncated, "impactedEvidenceIds": evidence,
        "reextractPaths": sorted(reextract),
        "impacted": [{"kind": group, "id": item_id} for group, item_id in sorted(impacted)],
        "normativeConflicts": conflicts, "requiresReview": previous_commit != scope.commit,
    }


class FreshnessOverlay:
    """Operational status records independent of accepted knowledge content."""

    def __init__(self, directory, enterprise):
        self.directory = Path(directory)
        self.enterprise = enterprise

    def record(self, proposal, *, actor, policy):
        repository = proposal["repositoryId"]
        _authorize(actor, policy, "record_freshness", (self.enterprise, repository))
        with _locked(self.directory, "freshness.lock"):
            path = self.directory / "freshness.json"
            status = _read(path, missing=None) or {}
            status[repository] = {key: proposal[key] for key in
                                  ("repositoryId", "fromCommit", "toCommit", "baseRevision", "state")}
            _atomic(path, status)
        return status[repository]

    def status(self, repository, *, active, actor, policy):
        _authorize(actor, policy, "read_freshness", (self.enterprise, repository))
        if active is None or active.get("kind") == "rollback":
            return {"repositoryId": repository, "state": "unknown"}
        status = (_read(self.directory / "freshness.json", missing=None) or {}).get(repository)
        if status is None or status["baseRevision"] != active["revision"]:
            return {"repositoryId": repository, "state": "unknown"}
        return status


def compare_repository_inventory(registered, scan):
    """Preview lifecycle observations by provider ID without retiring absent repositories."""
    known = {item["providerId"]: item for item in registered}
    current = {item["providerId"]: item for item in scan["repositories"]}
    changes = []
    for provider_id in sorted(known.keys() | current.keys()):
        old, new = known.get(provider_id), current.get(provider_id)
        if new is None:
            disposition = "availability_unknown"
        elif old is None:
            disposition = "new_candidate" if new["disposition"] == "candidate" else new["disposition"]
        elif new.get("archived") is True and old.get("archived") is not True:
            disposition = "archive_review"
        elif new["name"] != old["name"]:
            disposition = "rename_review"
        else:
            continue
        changes.append({"providerId": provider_id, "disposition": disposition})
    return {"completeness": scan["completeness"], "changes": changes}


def refresh_inputs(reader, proposal):
    """Get the approved selective extraction and retirement scopes."""
    if (proposal["repositoryId"] != reader._scope.repository_id
            or proposal["toCommit"] != reader._scope.commit):
        raise RegistryError("INVALID_SCOPE")
    inspect = {change["path"] for change in proposal["changes"] if change["status"] != "D"}
    retired = {change["path"] for change in proposal["changes"] if change["status"] == "D"}
    retired.update(change["previousPath"] for change in proposal["changes"] if change["status"] == "R")
    return (None if proposal["truncated"] else proposal.get("reextractPaths", inspect)), inspect, retired


def spring_authority_refresh(previous, proposal):
    """Invalidate bounded Java authority even when its prior route was withheld."""
    if not previous or not (proposal["truncated"] or any(
            path.endswith(".java") for item in proposal["changes"]
            for path in (item["path"], item.get("previousPath", "")))):
        return set()
    paths = set(previous.get("springAuthorityCandidates", {}))
    paths.update(previous["evidence"][key]["path"] for fact in previous["engineeringCandidates"]
                 if fact.get("springPathlessPost") for key in fact["evidenceIds"])
    return paths


def inspected_changes(extraction, modified):
    states = {}
    for entry in extraction["coverage"]:
        states.setdefault(entry["path"], set()).add(entry["state"])
    return {path for path in modified if states.get(path) == {"INSPECTED"}}


def stage_refresh(registry, existing, reader, proposal, application_id, *, provider_mappings=(), ledger=None):
    """Re-extract changed paths and preview precise retirement for proven deletions."""
    paths, inspect, retired = refresh_inputs(reader, proposal)
    removed = retired.copy()
    if authority_paths := spring_authority_refresh(existing.get(proposal["repositoryId"]), proposal):
        paths = None
        retired.update(authority_paths)
    modules = {item["sourcePath"]: item["applicationId"] for item in registry.get("modules", [])
               if item["repositoryId"] == proposal["repositoryId"] and "sourcePath" in item}
    extraction = extract_snapshot(reader, paths=paths, module_paths=modules, ledger=ledger)
    inspected = inspected_changes(extraction, inspect)
    retired.update(inspected)
    if ledger is not None:
        retired.update(inspect)
    repository = next((item for item in registry.get("repositories", [])
                       if item["id"] == proposal["repositoryId"]), {})
    candidate = prepare_contribution(proposal["repositoryId"], application_id, extraction,
                                     module_applications=modules, ledger=ledger,
                                     repository_scope=repository.get("ownershipMode") == "repository")
    return stage_contribution(registry, existing, candidate,
                              provider_mappings=provider_mappings, retired_paths=retired, ledger=ledger,
                              incomplete_changes=proposal["truncated"], handler_retired_paths=removed | inspected)
