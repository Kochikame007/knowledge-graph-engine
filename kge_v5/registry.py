"""V5 enterprise registration and approval."""

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import tempfile


SCHEMA_VERSION = "1.0"
COLLECTIONS = {
    "journeys": "journey",
    "discoveries": "discovery",
    "appCodes": "appcode",
    "applications": "app",
    "repositories": "repo",
    "modules": "module",
}
FIELDS = {
    "journeys": {"name", "purpose", "discoveryRefs", "legacyAppCodeRefs"},
    "discoveries": {"name", "purpose", "appCodeRefs"},
    "appCodes": {"code", "name", "parentId"},
    "applications": {"name", "appCodeId"},
    "repositories": {"name", "appCodeId"},
    "modules": {"name", "applicationId", "repositoryId", "sourcePath"},
}
LINKS = {
    ("journeys", "discoveryRefs"): "discoveries",
    ("journeys", "legacyAppCodeRefs"): "appCodes",
    ("discoveries", "appCodeRefs"): "appCodes",
}
OWNERS = {
    ("appCodes", "parentId"): "appCodes",
    ("applications", "appCodeId"): "appCodes",
    ("repositories", "appCodeId"): "appCodes",
    ("modules", "applicationId"): "applications",
    ("modules", "repositoryId"): "repositories",
}
DISCOVERY_FLAGS = {"includeArchived", "includeForks", "includeTemplates", "includeDisabled"}
DISCOVERY_FIELDS = {"provider", "host", "organization", "delimiter", "caseSensitive", *DISCOVERY_FLAGS}


class RegistryError(ValueError):
    def __init__(self, code, fields=()):
        super().__init__(code)
        self.code = code
        self.fields = tuple(fields)


def _authorize(actor, policy, operation, enterprise):
    if not isinstance(actor, str) or not actor or policy(actor, operation, enterprise) is not True:
        raise RegistryError("ACCESS_DENIED")


def _digest(data):
    serialized = json.dumps(data, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("ascii")).hexdigest()


def _valid_id(value, prefix):
    return isinstance(value, str) and re.fullmatch(
        rf"{prefix}:[A-Za-z0-9][A-Za-z0-9._:-]*", value
    )


def _registry_path(workspace):
    return Path(workspace) / "config" / "scope.json"


def _load(workspace, enterprise):
    try:
        data = json.loads(_registry_path(workspace).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {
            "schemaVersion": SCHEMA_VERSION,
            "enterpriseId": enterprise,
            "revision": None,
            **{key: [] for key in COLLECTIONS},
        }
    if not isinstance(data, dict):
        raise RegistryError("INVALID_SCHEMA")
    if data.get("enterpriseId") != enterprise:
        raise RegistryError("INVALID_SCOPE")
    if data.get("schemaVersion") != SCHEMA_VERSION:
        raise RegistryError("INVALID_SCHEMA")
    return data


def _validate_records(records):
    codes = set()
    for collection, entries in records.items():
        for entry in entries.values():
            for field, value in entry.items():
                destination = LINKS.get((collection, field))
                owner = OWNERS.get((collection, field))
                if destination:
                    if (not isinstance(value, list)
                            or any(not isinstance(ref, str) or ref not in records[destination]
                                   for ref in value)):
                        raise RegistryError("INVALID_SCOPE", (f"{collection}.{field}",))
                elif owner:
                    if not isinstance(value, str) or value not in records[owner]:
                        raise RegistryError("INVALID_SCOPE", (f"{collection}.{field}",))
                elif not isinstance(value, str) or not value.strip():
                    raise RegistryError("INVALID_SCHEMA", (f"{collection}.{field}",))
            if collection == "appCodes":
                code = entry.get("code")
                if not isinstance(code, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", code):
                    raise RegistryError("INVALID_SCHEMA", ("appCodes.code",))
                if code.casefold() in codes:
                    raise RegistryError("CASE_COLLISION", ("appCodes.code",))
                codes.add(code.casefold())
            else:
                if not entry.get("name"):
                    raise RegistryError("NEEDS_INPUT", (f"{collection}.name",))
                for parent_collection, field in OWNERS:
                    if parent_collection == collection and field not in entry:
                        raise RegistryError("NEEDS_INPUT", (f"{collection}.{field}",))

    applications = records["applications"]
    repositories = records["repositories"]
    module_paths = set()
    for module in records["modules"].values():
        if (applications[module["applicationId"]]["appCodeId"]
                != repositories[module["repositoryId"]]["appCodeId"]):
            raise RegistryError("INVALID_SCOPE", ("modules.repositoryId",))
        if "sourcePath" in module:
            raw = module["sourcePath"]
            path = PurePosixPath(raw)
            if path.is_absolute() or str(path) != raw or ".." in path.parts or "\\" in raw or ":" in raw:
                raise RegistryError("INVALID_SCOPE", ("modules.sourcePath",))
            key = (module["repositoryId"], raw.casefold())
            if key in module_paths:
                raise RegistryError("CASE_COLLISION", ("modules.sourcePath",))
            module_paths.add(key)

    checked = set()
    app_codes = records["appCodes"]
    for code_id in app_codes:
        path = set()
        while code_id is not None and code_id not in checked:
            if code_id in path:
                raise RegistryError("CONTAINMENT_CYCLE", ("appCodes.parentId",))
            path.add(code_id)
            code_id = app_codes[code_id].get("parentId")
        checked.update(path)


def _discovery_rule(rule):
    field = "repositoryDiscovery"
    if not isinstance(rule, dict) or rule.keys() - DISCOVERY_FIELDS:
        raise RegistryError("INVALID_SCHEMA", (field,))
    for key, pattern in (
        ("provider", r"github"), ("host", r"[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*"),
        ("organization", r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*"), ("delimiter", r"[-._]+"),
    ):
        value = rule.get(key)
        if not isinstance(value, str) or not re.fullmatch(pattern, value):
            raise RegistryError("INVALID_SCOPE", (f"{field}.{key}",))
    for key in ("caseSensitive", *sorted(DISCOVERY_FLAGS & rule.keys())):
        if type(rule.get(key)) is not bool:
            raise RegistryError("INVALID_SCHEMA", (f"{field}.{key}",))
    return rule


def _collect_input(current, request, prompt):
    missing = []

    def collect(container, key, path):
        if container.get(key) in (None, "", []) and prompt is not None:
            value = prompt(path)
            if value is not None:
                container[key] = value
        if container.get(key) in (None, "", []):
            missing.append(path)

    if not any(request.get(key) for key in COLLECTIONS) and not any(current[key] for key in COLLECTIONS):
        collect(request, "appCodes", "appCodes")
    for collection in COLLECTIONS:
        entries = request.get(collection, [])
        if not isinstance(entries, list):
            raise RegistryError("INVALID_SCHEMA", (collection,))
        known = {item["id"]: item for item in current[collection]}
        required = ["code"] if collection == "appCodes" else [
            "name", *(field for group, field in OWNERS if group == collection)
        ]
        for index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                raise RegistryError("INVALID_SCHEMA", (collection,))
            prefix = f"{collection}[{index}]"
            collect(entry, "id", f"{prefix}.id")
            item_id = entry.get("id")
            previous = known.get(item_id, {}) if isinstance(item_id, str) else {}
            for field in required:
                if field not in previous or field in entry:
                    collect(entry, field, f"{prefix}.{field}")
    if "repositoryDiscovery" in request:
        field = "repositoryDiscovery"
        proposed = request[field]
        if not isinstance(proposed, dict):
            raise RegistryError("INVALID_SCHEMA", (field,))
        request[field] = {**current.get(field, {}), **proposed}
        for key in ("provider", "host", "organization", "delimiter", "caseSensitive"):
            collect(request[field], key, f"{field}.{key}")
    if missing:
        raise RegistryError("NEEDS_INPUT", missing)


def _merge(current, request):
    records = {}
    changes = {}
    reused = []
    for collection, prefix in COLLECTIONS.items():
        entries = {item["id"]: item for item in current[collection]}
        folded_ids = {item_id.casefold(): item_id for item_id in entries}
        incoming = request.get(collection, [])
        if not isinstance(incoming, list):
            raise RegistryError("INVALID_SCHEMA", (collection,))
        changed = []
        seen = set()
        for item in incoming:
            if not isinstance(item, dict) or set(item) - FIELDS[collection] - {"id"}:
                raise RegistryError("INVALID_SCHEMA", (collection,))
            item_id = item.get("id")
            if not _valid_id(item_id, prefix):
                raise RegistryError("INVALID_SCHEMA", (f"{collection}.id",))
            folded = item_id.casefold()
            if folded in folded_ids and folded_ids[folded] != item_id:
                raise RegistryError("CASE_COLLISION", (f"{collection}.id",))
            if item_id in seen:
                raise RegistryError("INVALID_SCHEMA", (f"{collection}.id",))
            seen.add(item_id)
            folded_ids[folded] = item_id
            previous = entries.get(item_id, {})
            merged = deepcopy(previous)
            for field, value in item.items():
                if (collection, field) in LINKS and isinstance(value, list):
                    if any(not isinstance(ref, str) for ref in value):
                        raise RegistryError("INVALID_SCHEMA", (f"{collection}.{field}",))
                    value = sorted(set(merged.get(field, [])) | set(value))
                if field in previous and field in {"code", "appCodeId", "parentId", "applicationId", "repositoryId"}:
                    if previous[field] != value:
                        raise RegistryError("OWNERSHIP_CONFLICT", (f"{collection}.{field}",))
                merged[field] = value
            if merged != previous:
                changed.append(merged)
            elif previous:
                reused.append(item_id)
            entries[item_id] = merged
        records[collection] = entries
        if changed:
            changes[collection] = sorted(changed, key=lambda item: item["id"])
    _validate_records(records)
    if "repositoryDiscovery" in request:
        discovery = _discovery_rule(request["repositoryDiscovery"])
        if discovery != current.get("repositoryDiscovery"):
            changes["repositoryDiscovery"] = deepcopy(discovery)
    if "providerMappings" in request:
        incoming = request["providerMappings"]
        if not isinstance(incoming, list):
            raise RegistryError("INVALID_SCHEMA", ("providerMappings",))
        known = {(item["serviceKey"], item["applicationId"]) for item in current.get("providerMappings", [])}
        reviewed = set()
        for item in incoming:
            if not isinstance(item, dict) or item.keys() != {"serviceKey", "applicationId"}:
                raise RegistryError("INVALID_SCHEMA", ("providerMappings",))
            key, app = item["serviceKey"], item["applicationId"]
            if (not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", key)
                    or not isinstance(app, str) or app not in records["applications"]):
                raise RegistryError("INVALID_SCOPE", ("providerMappings",))
            reviewed.add((key, app))
        if additions := reviewed - known:
            changes["providerMappings"] = [
                {"serviceKey": key, "applicationId": app} for key, app in sorted(additions)
            ]
    return records, changes, sorted(reused)


def setup(workspace, request, *, actor, policy, prompt=None):
    """Preview a registry proposal. The optional prompt is supplied by the host."""
    if not isinstance(request, dict) or request.get("schemaVersion", SCHEMA_VERSION) != SCHEMA_VERSION:
        raise RegistryError("INVALID_SCHEMA")
    request = deepcopy(request)
    enterprise = request.get("enterpriseId")
    if not enterprise and prompt is not None:
        enterprise = prompt("enterpriseId")
    if not enterprise:
        raise RegistryError("NEEDS_INPUT", ("enterpriseId",))
    if not _valid_id(enterprise, "enterprise"):
        raise RegistryError("INVALID_SCOPE", ("enterpriseId",))
    _authorize(actor, policy, "propose_registry", enterprise)
    current = _load(workspace, enterprise)
    _collect_input(current, request, prompt)
    _, changes, reused = _merge(current, request)
    payload = {
        "enterpriseId": enterprise,
        "baseRevision": current["revision"],
        "proposedBy": actor,
        "changes": changes,
    }
    return {**payload, "digest": _digest(payload), "reusedIds": reused}


def approve_registry(workspace, proposal, reviewed_digest, *, actor, policy):
    """Commit the reviewed registry delta under a single-writer lock."""
    required = {"enterpriseId", "baseRevision", "proposedBy", "changes", "digest"}
    if not isinstance(proposal, dict) or required - proposal.keys():
        raise RegistryError("INVALID_SCHEMA")
    enterprise = proposal["enterpriseId"]
    _authorize(actor, policy, "approve_registry", enterprise)
    payload = {key: proposal[key] for key in ("enterpriseId", "baseRevision", "proposedBy", "changes")}
    if (not isinstance(payload["changes"], dict)
            or payload["changes"].keys() - (COLLECTIONS.keys() | {"repositoryDiscovery", "providerMappings"})):
        raise RegistryError("INVALID_SCHEMA")
    if reviewed_digest != proposal.get("digest") or reviewed_digest != _digest(payload):
        raise RegistryError("APPROVAL_MISMATCH")
    if actor == proposal["proposedBy"]:
        raise RegistryError("SELF_APPROVAL")
    _authorize(proposal["proposedBy"], policy, "propose_registry", enterprise)
    path = _registry_path(workspace)
    path.parent.mkdir(exist_ok=True)
    lock = path.with_suffix(".lock")
    try:
        with lock.open("x", encoding="utf-8"):
            pass
    except FileExistsError:
        raise RegistryError("REGISTRY_BUSY") from None
    pending = None
    try:
        current = _load(workspace, enterprise)
        if current["revision"] != proposal["baseRevision"]:
            raise RegistryError("REGISTRY_STALE_BASE")
        records, changes, _ = _merge(current, proposal["changes"])
        if changes != proposal["changes"]:
            raise RegistryError("APPROVAL_MISMATCH")
        if not changes:
            return current
        approval = {
            "actor": actor,
            "proposedBy": proposal["proposedBy"],
            "baseRevision": proposal["baseRevision"],
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "changes": changes,
        }
        accepted = {
            "schemaVersion": SCHEMA_VERSION,
            "enterpriseId": enterprise,
            "revision": reviewed_digest,
            "approvals": {**current.get("approvals", {}), reviewed_digest: approval},
            **{key: [items[item_id] for item_id in sorted(items)] for key, items in records.items()},
        }
        discovery = changes.get("repositoryDiscovery", current.get("repositoryDiscovery"))
        if discovery is not None:
            accepted["repositoryDiscovery"] = discovery
        mappings = [*current.get("providerMappings", []), *(
            {**item, "approvalId": "approval:" + reviewed_digest}
            for item in changes.get("providerMappings", [])
        )]
        if mappings:
            accepted["providerMappings"] = mappings
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as output:
            pending = Path(output.name)
            json.dump(accepted, output, indent=2, ensure_ascii=True)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        os.replace(pending, path)
        return accepted
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)
        lock.unlink()
