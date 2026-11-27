"""Build the KGE logical ID index from Markdown and compact graph records."""
import json
import os
import re
import stat
import unicodedata
from pathlib import Path


INDEX_PATH = "knowledge/graph/identity-index.json"
NODE_PATH = "knowledge/graph/nodes.json"
ID_PATTERN = re.compile(r"[a-z][a-z0-9-]*:(?:[A-Za-z0-9][A-Za-z0-9._-]*:)*[A-Za-z0-9][A-Za-z0-9._-]*")
WINDOWS_RESERVED = re.compile(r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9¹²³]", re.IGNORECASE)
IDENTITY_FIELDS = ("x-kge-id", "x-kge-aliases")


def _logical_id(value, label):
    if not isinstance(value, str) or not ID_PATTERN.fullmatch(value):
        raise ValueError(f"{label}: expected a namespaced logical ID, got {value!r}")
    return value


def _register(entries, value, label, description):
    key = value.casefold()
    if key in entries:
        raise ValueError(f"duplicate or case-colliding {label}: {entries[key]} and {description}")
    entries[key] = description


def _check_portable_path(parts, paths):
    for part in parts:
        base_name = part.split(".", 1)[0].rstrip(" ")
        if (part.endswith((".", " ")) or WINDOWS_RESERVED.fullmatch(base_name)
                or any(char in '<>:"/\\|?*' or ord(char) < 32 for char in part)):
            raise ValueError(f"Windows-incompatible knowledge path: {'/'.join(parts)}")
    locator = "/".join(parts)
    key = unicodedata.normalize("NFC", locator.casefold())
    if key in paths and paths[key] != locator:
        raise ValueError(f"case/Unicode knowledge path collision: {paths[key]} and {locator}")
    paths[key] = locator


def _check_local_path(path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"symbolic link or reparse point in identity input: {path}")


def _raise_walk_error(error):
    raise error


def _markdown_paths(output):
    knowledge = output / "knowledge"
    _check_local_path(knowledge)
    portable_paths = {}
    for directory, folders, files in os.walk(knowledge, followlinks=False, onerror=_raise_walk_error):
        current = Path(directory)
        folders[:] = sorted(name for name in folders if not name.startswith("."))
        markdown = sorted(name for name in files if not name.startswith(".") and name.lower().endswith(".md"))
        for name in folders + markdown:
            path = current / name
            _check_local_path(path)
            _check_portable_path(path.relative_to(output).parts, portable_paths)
        for name in markdown:
            if name.casefold() not in ("index.md", "log.md"):
                yield current / name


def _markdown_identity(path, locator):
    with path.open(encoding="utf-8") as document:
        if document.readline().rstrip("\n") != "---":
            return {}
        fields = {}
        for line in document:
            if line.rstrip("\n") == "---":
                return fields
            key, _, value = line.partition(":")
            if key not in IDENTITY_FIELDS:
                continue
            if key in fields:
                raise ValueError(f"{locator}: duplicate frontmatter key {key}")
            try:
                fields[key] = json.loads(value.strip())
            except json.JSONDecodeError as exc:
                raise ValueError(f"{locator}: {key} requires an inline JSON value") from exc
    if fields:
        raise ValueError(f"{locator}: unclosed identity frontmatter")
    return {}


def _aliases(value, label):
    if not isinstance(value, list):
        raise ValueError(f"{label}: aliases must be an array of logical IDs")
    return [_logical_id(alias, label) for alias in value]


def _check_operations(nodes, aliases):
    operations = {}
    owner_aliases = {alias.casefold(): owner.casefold() for alias, owner in aliases.items()}
    for node in nodes:
        identity = node.get("properties", {}).get("httpIdentity")
        if identity is None:
            continue
        label = node["id"]
        if node["type"] not in ("APIOperation", "ExternalAPIOperation") or not isinstance(identity, dict):
            raise ValueError(f"{label}: httpIdentity requires an API operation and an object")
        owner = _logical_id(identity.get("ownerId"), label).casefold()
        method = identity.get("method")
        route = identity.get("route")
        if (not isinstance(method, str) or not re.fullmatch(r"[A-Z][A-Z0-9-]*", method)
                or not isinstance(route, str) or not re.fullmatch(r"/[^?#\s]*", route)):
            raise ValueError(f"{label}: httpIdentity requires an uppercase method and an absolute route path")
        key = (owner_aliases.get(owner, owner), method, route)
        if key in operations:
            raise ValueError(f"duplicate HTTP operation identity: {operations[key]} and {label}")
        operations[key] = label


def build_identity_index(output, nodes):
    """Return a deterministic index. The caller publishes it only after validation."""
    entries = {}
    canonical = {}
    alias_lists = {}
    for path in _markdown_paths(output):
        locator = path.relative_to(output).as_posix()
        fields = _markdown_identity(path, locator)
        if not fields:
            continue
        concept_id = _logical_id(fields.get("x-kge-id"), locator)
        _register(canonical, concept_id, "concept ID", f"{concept_id} ({locator})")
        entries[concept_id] = {"markdownPath": locator}
        alias_lists[concept_id] = _aliases(fields.get("x-kge-aliases", []), locator)

    for node in nodes:
        concept_id = _logical_id(node["id"], NODE_PATH)
        properties = node.get("properties", {})
        if "conceptId" in properties:
            if properties["conceptId"] != concept_id or concept_id not in entries:
                raise ValueError(f"{concept_id}: conceptId must match its ID and reference an indexed Markdown concept")
            if "aliases" in properties:
                raise ValueError(f"{concept_id}: declare aliases on the Markdown concept")
        else:
            _register(canonical, concept_id, "concept ID", f"{concept_id} ({NODE_PATH})")
            entries[concept_id] = {}
            alias_lists[concept_id] = _aliases(properties.get("aliases", []), concept_id)
        entries[concept_id]["nodePath"] = NODE_PATH

    aliases = {}
    namespace = canonical.copy()
    for concept_id, alias_ids in sorted(alias_lists.items()):
        for alias in alias_ids:
            _register(namespace, alias, "identity or alias", f"{alias} (alias for {concept_id})")
            aliases[alias] = concept_id
    _check_operations(nodes, aliases)
    return {
        "schemaVersion": "1.0",
        "concepts": dict(sorted(entries.items())),
        "aliases": dict(sorted(aliases.items())),
    }
