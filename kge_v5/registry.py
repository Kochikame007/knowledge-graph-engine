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
OPTIONAL_SCOPE_VERSION = "1.1"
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
    "applications": {"name", "appCodeId", "repositoryId"},
    "repositories": {"name", "appCodeId", "ownershipMode", "providerHost", "providerId", "technicalApplicationId",
                     "moduleDiscovery"},
    "modules": {"name", "applicationId", "repositoryId", "sourcePath", "ownershipMode"},
}
LINKS = {
    ("journeys", "discoveryRefs"): "discoveries",
    ("journeys", "legacyAppCodeRefs"): "appCodes",
    ("discoveries", "appCodeRefs"): "appCodes",
}
OWNERS = {
    ("appCodes", "parentId"): "appCodes",
    ("applications", "appCodeId"): "appCodes",
    ("applications", "repositoryId"): "repositories",
    ("repositories", "appCodeId"): "appCodes",
    ("repositories", "technicalApplicationId"): "applications",
    ("modules", "applicationId"): "applications",
    ("modules", "repositoryId"): "repositories",
}
OPTIONAL_OWNERS = {("applications", "appCodeId"), ("applications", "repositoryId"),
                   ("repositories", "appCodeId"), ("repositories", "technicalApplicationId")}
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
    if data.get("schemaVersion") not in {SCHEMA_VERSION, OPTIONAL_SCOPE_VERSION}:
        raise RegistryError("INVALID_SCHEMA")
    return data


def repository_ownership(registry, repository_id):
    repository = next(item for item in registry["repositories"] if item["id"] == repository_id)
    code = repository.get("appCodeId")
    explicit = repository.get("ownershipMode") == "repository"
    apps = {item["id"] for item in registry.get("applications", [])
            if item.get("repositoryId") == repository_id
            or not explicit and code and item.get("appCodeId") == code and "repositoryId" not in item}
    if pinned := repository.get("technicalApplicationId"):
        apps.add(pinned)
    modules = {item["sourcePath"]: item["applicationId"] for item in registry.get("modules", [])
               if item["repositoryId"] == repository_id and "sourcePath" in item and "applicationId" in item}
    return explicit, apps, modules


def independent_modules(registry, repository_id):
    return {item["sourcePath"]: item["id"] for item in registry.get("modules", ())
            if item["repositoryId"] == repository_id and item.get("ownershipMode") == "independent"}


def _freeze_legacy_ownership(records, repository):
    if repository.get("ownershipMode") == "repository":
        return
    scope = {key: list(items.values()) for key, items in records.items()}
    _, apps, modules = repository_ownership(scope, repository["id"])
    if not modules and len(apps) != 1:
        raise RegistryError("NEEDS_INPUT", ("technicalApplicationId",))
    if not modules:
        repository["technicalApplicationId"] = next(iter(apps))
    repository["ownershipMode"] = "repository"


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
                    if (parent_collection == collection and field not in entry
                            and (collection, field) not in OPTIONAL_OWNERS
                            and not (collection == "modules" and field == "applicationId"
                                     and entry.get("ownershipMode") == "independent")):
                        raise RegistryError("NEEDS_INPUT", (f"{collection}.{field}",))

    applications = records["applications"]
    repositories = records["repositories"]
    identities = set()
    for repository in repositories.values():
        if repository.get("ownershipMode", "repository") != "repository":
            raise RegistryError("INVALID_SCHEMA", ("repositories.ownershipMode",))
        if "moduleDiscovery" in repository and repository["moduleDiscovery"] != "independent":
            raise RegistryError("INVALID_SCHEMA", ("repositories.moduleDiscovery",))
        host, provider = repository.get("providerHost"), repository.get("providerId")
        if host is not None or provider is not None:
            if (not isinstance(host, str) or not re.fullmatch(r"[A-Za-z0-9.-]+", host)
                    or not isinstance(provider, str) or not re.fullmatch(r"[A-Za-z0-9._:-]+", provider)):
                raise RegistryError("INVALID_SCHEMA", ("repositories.providerId",))
            identity = (host.casefold(), provider)
            if identity in identities:
                raise RegistryError("DUPLICATE_REPOSITORY_IDENTITY")
            identities.add(identity)
    module_paths = set()
    for module in records["modules"].values():
        mode = module.get("ownershipMode")
        if mode is not None and (mode != "independent" or "applicationId" in module or "sourcePath" not in module):
            raise RegistryError("INVALID_SCOPE", ("modules.ownershipMode",))
        app_code = applications[module["applicationId"]].get("appCodeId") if "applicationId" in module else None
        repo_code = repositories[module["repositoryId"]].get("appCodeId")
        if app_code is not None and repo_code is not None and app_code != repo_code:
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
            "name", *(field for group, field in OWNERS if group == collection
                      and (group, field) not in OPTIONAL_OWNERS)
        ]
        for index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                raise RegistryError("INVALID_SCHEMA", (collection,))
            prefix = f"{collection}[{index}]"
            collect(entry, "id", f"{prefix}.id")
            item_id = entry.get("id")
            previous = known.get(item_id, {}) if isinstance(item_id, str) else {}
            fields = (("name", "repositoryId", "sourcePath") if collection == "modules" and
                      entry.get("ownershipMode", previous.get("ownershipMode")) == "independent" else required)
            for field in fields:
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
                if field == "appCodeId" and previous and field not in previous:
                    raise RegistryError("OWNERSHIP_CONFLICT", (f"{collection}.{field}",))
                if (collection == "modules" and previous and field in {"ownershipMode", "applicationId"}
                        and field not in previous):
                    raise RegistryError("OWNERSHIP_CONFLICT", (f"{collection}.{field}",))
                if (collection == "modules" and previous.get("ownershipMode") == "independent" and
                        field == "sourcePath" and previous[field] != value):
                    raise RegistryError("OWNERSHIP_CONFLICT", ("modules.sourcePath",))
                if field in previous and field in {"code", "appCodeId", "parentId", "applicationId", "repositoryId",
                                                  "ownershipMode", "providerHost", "providerId", "technicalApplicationId"}:
                    if previous[field] != value:
                        raise RegistryError("OWNERSHIP_CONFLICT", (f"{collection}.{field}",))
                merged[field] = value
            if collection == "repositories" and not previous and "appCodeId" not in merged:
                merged["ownershipMode"] = "repository"
            if merged != previous:
                changed.append(deepcopy(merged))
            elif previous:
                reused.append(item_id)
            entries[item_id] = merged
        records[collection] = entries
        if changed:
            changes[collection] = sorted(changed, key=lambda item: item["id"])
    if "associations" in request:
        operations = request["associations"]
        if (not isinstance(operations, list) or any(
                not isinstance(operation, dict) or operation.keys() != {"id", "field", "value"}
                or not isinstance(operation["id"], str) or not isinstance(operation["field"], str)
                for operation in operations)):
            raise RegistryError("INVALID_SCHEMA", ("associations",))
        normalized = []
        targets = set()
        for operation in sorted(operations, key=lambda item: (item["id"], item["field"])):
            item_id, field, value = operation["id"], operation["field"], operation["value"]
            collection = next((key for key, items in records.items() if item_id in items), None)
            if (collection, field) not in {*LINKS, ("repositories", "appCodeId"), ("applications", "appCodeId")}:
                raise RegistryError("INVALID_SCOPE", ("associations",))
            if (item_id, field) in targets:
                raise RegistryError("INVALID_SCHEMA", ("associations",))
            targets.add((item_id, field))
            if collection == "repositories" and field == "appCodeId":
                _freeze_legacy_ownership(records, records[collection][item_id])
            if collection == "applications" and field == "appCodeId":
                affected = {records[collection][item_id].get(field), value} - {None} if (
                    value is None or isinstance(value, str)
                ) else set()
                for repository in records["repositories"].values():
                    if repository.get("appCodeId") in affected:
                        _freeze_legacy_ownership(records, repository)
            if (collection, field) in LINKS:
                if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
                    raise RegistryError("INVALID_SCHEMA", ("associations.value",))
                value = sorted(set(value))
                records[collection][item_id][field] = value
            elif value is None:
                records[collection][item_id].pop(field, None)
            elif isinstance(value, str):
                records[collection][item_id][field] = value
            else:
                raise RegistryError("INVALID_SCHEMA", ("associations.value",))
            normalized.append({**operation, "value": value})
        if normalized:
            changes["associations"] = normalized
    _validate_records(records)
    if "repositoryDiscovery" in request:
        discovery = _discovery_rule(request["repositoryDiscovery"])
        if discovery != current.get("repositoryDiscovery"):
            changes["repositoryDiscovery"] = deepcopy(discovery)
    if "providerMappings" in request:
        incoming = request["providerMappings"]
        if not isinstance(incoming, list):
            raise RegistryError("INVALID_SCHEMA", ("providerMappings",))
        owner_types = {"applicationId": "applications", "repositoryId": "repositories", "moduleId": "modules"}
        known = {(item["serviceKey"], field, item[field], item.get("protocol", ""), item.get("namespace", ""))
                 for item in current.get("providerMappings", [])
                 for field in item.keys() & owner_types.keys()}
        reviewed = set()
        for item in incoming:
            if not isinstance(item, dict) or "serviceKey" not in item:
                raise RegistryError("INVALID_SCHEMA", ("providerMappings",))
            fields = item.keys() & owner_types.keys()
            typed = "protocol" in item or "namespace" in item
            if len(fields) != 1 or item.keys() != {"serviceKey"} | fields | (
                    {"protocol", "namespace"} if typed else set()):
                raise RegistryError("INVALID_SCHEMA", ("providerMappings",))
            field, = fields
            key, owner = item["serviceKey"], item[field]
            protocol, namespace = item.get("protocol", ""), item.get("namespace", "")
            if (not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", key)
                    or not isinstance(owner, str) or owner not in records[owner_types[field]]
                    or not typed and field == "moduleId"
                    or typed and (field not in {"repositoryId", "moduleId"} or protocol not in ("rpc", "message", "schema")
                                  or not isinstance(namespace, str)
                                  or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", namespace)
                                  or field == "moduleId" and records["modules"][owner].get("ownershipMode") != "independent")):
                raise RegistryError("INVALID_SCOPE", ("providerMappings",))
            reviewed.add((key, field, owner, protocol, namespace))
        if additions := reviewed - known:
            changes["providerMappings"] = [
                {"serviceKey": key, field: owner,
                 **({"protocol": protocol, "namespace": namespace} if protocol else {})}
                for key, field, owner, protocol, namespace in sorted(additions)
            ]
    return records, changes, sorted(reused)


def setup(workspace, request, *, actor, policy, prompt=None, structural_review=None):
    """Preview a registry proposal. The optional prompt is supplied by the host."""
    if not isinstance(request, dict) or request.get("schemaVersion", SCHEMA_VERSION) not in {
            SCHEMA_VERSION, OPTIONAL_SCOPE_VERSION}:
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
    if structural_review is not None:
        payload["structuralReview"] = structural_review
    return {**payload, "digest": _digest(payload), "reusedIds": reused}


def approve_registry(workspace, proposal, reviewed_digest, *, actor, policy, verify_structure=None):
    """Commit the reviewed registry delta under a single-writer lock."""
    required = {"enterpriseId", "baseRevision", "proposedBy", "changes", "digest"}
    if not isinstance(proposal, dict) or required - proposal.keys():
        raise RegistryError("INVALID_SCHEMA")
    enterprise = proposal["enterpriseId"]
    _authorize(actor, policy, "approve_registry", enterprise)
    payload = {key: proposal[key] for key in ("enterpriseId", "baseRevision", "proposedBy", "changes")}
    review = proposal.get("structuralReview")
    if review is not None:
        payload["structuralReview"] = review
    if (not isinstance(payload["changes"], dict)
            or payload["changes"].keys() - (COLLECTIONS.keys() | {"repositoryDiscovery", "providerMappings",
                                                                   "associations"})):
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
        if review is not None and verify_structure is None:
            raise RegistryError("VERIFICATION_REQUIRED")
        verified = verify_structure(proposal) if review is not None else {}
        if not changes and review is None:
            return current
        approval = {
            "actor": actor,
            "proposedBy": proposal["proposedBy"],
            "baseRevision": proposal["baseRevision"],
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "changes": changes,
        }
        if review is not None:
            approval["structuralReview"] = review
        optional_scope = ("associations" in changes or current["schemaVersion"] == OPTIONAL_SCOPE_VERSION
                          or any("ownershipMode" in item or "providerId" in item
                                 for item in records["repositories"].values())
                          or any("repositoryId" in item or "appCodeId" not in item
                                 for item in records["applications"].values()))
        accepted = {
            "schemaVersion": OPTIONAL_SCOPE_VERSION if optional_scope else SCHEMA_VERSION,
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
        provenance = {**current.get("structuralProvenance", {}), **verified}
        if provenance:
            accepted["structuralProvenance"] = provenance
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
