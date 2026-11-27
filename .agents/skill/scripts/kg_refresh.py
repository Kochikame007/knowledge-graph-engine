"""Git freshness analysis that stages review candidates without editing knowledge."""

import subprocess

from kg_poc import (
    _atomic_json,
    _bundle_write_lock,
    _canonical_graph,
    get_data,
    output_root,
    read_json,
    repo_snapshot,
    repository_path,
)


_REPORT_PATH = "reports/refresh-proposal.json"


def _git_changes(repository, old_commit, new_commit):
    try:
        result = subprocess.run(
            [
                "git", "--no-optional-locks", "-c", "core.fsmonitor=false",
                "-C", str(repository), "diff", "--name-status", "-z",
                "--find-renames", old_commit, new_commit, "--",
            ],
            capture_output=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError(f"Git diff could not complete for {repository}: {exc}") from exc
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"Git diff failed for {repository}: {detail or result.returncode}")
    parts = result.stdout.split(b"\0")
    changes = []
    cursor = 0
    while cursor < len(parts) - 1:
        status = parts[cursor].decode("ascii", errors="strict")
        cursor += 1
        if status[:1] in {"R", "C"}:
            if cursor + 1 >= len(parts):
                raise ValueError("Git returned an incomplete rename/copy record")
            old_path = parts[cursor].decode("utf-8", errors="strict")
            new_path = parts[cursor + 1].decode("utf-8", errors="strict")
            cursor += 2
        else:
            if cursor >= len(parts):
                raise ValueError("Git returned an incomplete path record")
            path = parts[cursor].decode("utf-8", errors="strict")
            cursor += 1
            old_path = None if status == "A" else path
            new_path = None if status == "D" else path
        changes.append({
            "status": status,
            "oldPath": old_path,
            "newPath": new_path,
        })
    return changes


def _entity_sources(entities):
    result = {}
    for entity in entities:
        if not isinstance(entity, dict) or not isinstance(entity.get("id"), str):
            continue
        source_ids = entity.get("sourceIds")
        result[entity["id"]] = {
            source_id for source_id in source_ids
            if isinstance(source_id, str)
        } if isinstance(source_ids, list) else set()
    return result


def _write_if_changed(path, report):
    if path.exists() and read_json(path) == report:
        return False
    _atomic_json(path, report)
    return True


def refresh(output):
    """Create an atomic, review-only freshness proposal for registered repositories."""
    out = output_root(str(output))
    with _bundle_write_lock(out):
        scope, nodes, edges, sources = get_data(out)
        repositories = scope.get("repositories")
        if not isinstance(repositories, list) or not repositories:
            raise ValueError("Refresh requires at least one registered repository")
        ontology = read_json(out / "schema/ontology.json")
        _, graph_revision = _canonical_graph(
            scope, nodes, edges, sources, ontology
        )
        current_repositories = []
        all_changes = []
        current_commits = {}
        snapshot_changed = False
        for registered in repositories:
            repo_id = registered.get("id")
            root = repository_path(registered.get("path"), registered=True)
            snapshot = repo_snapshot(root)
            if snapshot.get("dirtyWorkingTree") is not False:
                raise ValueError(
                    f"Repository {repo_id} has an unclean or unverifiable working tree; "
                    "commit or stash changes before refresh"
                )
            old_commit = registered.get("commit")
            new_commit = snapshot.get("commit")
            if (
                not isinstance(old_commit, str)
                or old_commit in {"", "UNVERSIONED"}
                or not isinstance(new_commit, str)
                or new_commit in {"", "UNVERSIONED"}
            ):
                raise ValueError(f"Repository {repo_id} needs valid pinned Git commits before refresh")
            snapshot_changed = snapshot_changed or old_commit != new_commit
            changes = _git_changes(root, old_commit, new_commit) if old_commit != new_commit else []
            current_commits[repo_id] = new_commit
            for change in changes:
                all_changes.append({
                    "repositoryId": repo_id,
                    **change,
                })
            current_repositories.append({
                "repositoryId": repo_id,
                "fromCommit": old_commit,
                "toCommit": new_commit,
                "branch": snapshot["branch"],
                "changeCount": len(changes),
            })

        source_map = {
            source["id"]: source
            for source in sources
            if isinstance(source, dict) and isinstance(source.get("id"), str)
        }
        source_paths = {}
        stale_sources = []
        for source_id, source in source_map.items():
            repo_id = source.get("repoId")
            path = source.get("filePath")
            if isinstance(repo_id, str) and isinstance(path, str):
                source_paths.setdefault((repo_id, path.replace("\\", "/")), []).append(source_id)
            current_commit = current_commits.get(repo_id)
            if (
                source.get("type") == "SOURCE_CODE"
                and current_commit is not None
                and source.get("commit") != current_commit
            ):
                stale_sources.append({
                    "sourceId": source_id,
                    "repositoryId": repo_id,
                    "path": path,
                    "fromCommit": source.get("commit"),
                    "toCommit": current_commit,
                })
        entity_source_map = _entity_sources(nodes + edges)
        changed_source_ids = {
            source_id
            for change in all_changes
            for path in (change.get("oldPath"), change.get("newPath"))
            if isinstance(path, str)
            for source_id in source_paths.get(
                (change["repositoryId"], path.replace("\\", "/")), []
            )
        }
        impacted_entities = sorted(
            entity_id for entity_id, source_ids in entity_source_map.items()
            if source_ids & changed_source_ids
        )
        entities = {item.get("id"): item for item in nodes + edges if isinstance(item, dict)}
        approved_conflicts = []
        for entity_id in impacted_entities:
            entity = entities[entity_id]
            if entity.get("verificationStatus") == "APPROVED":
                properties = entity.get("properties", {})
                approved_conflicts.append({
                    "entityId": entity_id,
                    "conflictGroup": (
                        properties.get("conflictGroup")
                        if isinstance(properties, dict) else None
                    ),
                    "reason": "approved_claim_depends_on_stale_source",
                    "requiresHumanApproval": True,
                })

        candidate_map = {}
        for change in all_changes:
            repo_id = change["repositoryId"]
            relevant_paths = {
                path for path in (change.get("oldPath"), change.get("newPath"))
                if isinstance(path, str)
            }
            source_ids = sorted({
                source_id
                for path in relevant_paths
                for source_id in source_paths.get((repo_id, path), [])
            })
            entity_ids = sorted(
                entity_id for entity_id, entity_source_ids in entity_source_map.items()
                if entity_source_ids.intersection(source_ids)
            )
            for path in (change.get("newPath"), change.get("oldPath")):
                if path is None:
                    continue
                candidate_map[(repo_id, path)] = {
                    "repositoryId": repo_id,
                    "path": path,
                    "changeStatus": change["status"],
                    "sourceIds": source_ids,
                    "entityIds": entity_ids,
                    "requiresExtractionReview": True,
                }

        report = {
            "schemaVersion": "1.0",
            "status": "review_required" if snapshot_changed or stale_sources else "no_changes",
            "knowledgeRevision": graph_revision,
            "repositories": sorted(current_repositories, key=lambda item: item["repositoryId"]),
            "changes": sorted(
                all_changes,
                key=lambda item: (
                    item["repositoryId"],
                    item.get("oldPath") or "",
                    item.get("newPath") or "",
                    item["status"],
                ),
            ),
            "staleEvidence": sorted(stale_sources, key=lambda item: item["sourceId"]),
            "impactedSourceIds": sorted(changed_source_ids),
            "impactedEntityIds": impacted_entities,
            "reExtractionCandidates": [
                candidate_map[key] for key in sorted(candidate_map)
            ],
            "deletedOrRenamedEvidence": [
                {
                    "repositoryId": item["repositoryId"],
                    "oldPath": item["oldPath"],
                    "newPath": item["newPath"],
                    "sourceIds": sorted({
                        source_id
                        for source_id in source_paths.get(
                            (item["repositoryId"], item["oldPath"]), []
                        )
                    }),
                    "requiresHumanResolution": True,
                }
                for item in all_changes
                if item["status"][:1] in {"D", "R"}
            ],
            "conflicts": approved_conflicts,
            "approval": {
                "status": "pending" if snapshot_changed or all_changes or stale_sources else "not_required",
                "automaticApproval": False,
                "normativeChangesRequire": "human_or_authorized_policy",
            },
            "graphMutated": False,
        }
        report_path = out / _REPORT_PATH
        _write_if_changed(report_path, report)
        return report
