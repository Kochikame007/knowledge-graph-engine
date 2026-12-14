"""Bounded local routing and exact plans for the standalone entry point."""

from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
from xml.etree.ElementTree import ParseError

from kge_v5.acquisition.build_delivery import _maven
from kge_v5.graph.compiler import canonical_json
from kge_v5.local.source_identity import repository_identity
from kge_v5.local_go import declared_text, source
from kge_v5.local_go.bundle import MAX_BUNDLE, _id
from kge_v5.sources.registry import RegistryError
from kge_v5.sources.source import _checked_commit, _excluded, _git, _portable_parts, _redirects


SCHEMA = "kge-local-intake/1"
MAX_PLAN_BYTES = 16 * 1024 * 1024
MAX_DOCUMENT_BYTES = source.MAX_BLOB
MAX_DOCUMENT_GRAPH_BYTES = 2 * 1024 * 1024
MAX_HEADINGS = 512
_BINARY_FORMATS = {".docx", ".pdf"}
_MARKDOWN_FORMATS = {".md", ".markdown"}


@dataclass(frozen=True)
class Discovery:
    plan: dict
    pinned: tuple | None = None
    repository: tuple | None = None
    document: bytes | None = None


def local_path(path, *, fresh=False):
    if ".." in path.parts or path.drive and not path.is_absolute():
        raise RegistryError("UNSAFE_PATH")
    path = path.absolute()
    if path.anchor.startswith("\\"):
        raise RegistryError("UNSAFE_PATH")
    if os.name == "nt":
        from ctypes import windll

        if windll.kernel32.GetDriveTypeW(path.anchor) not in {2, 3, 5, 6}:
            raise RegistryError("UNSAFE_PATH")
    if len(path.parts) > 1:
        _portable_parts("/".join(path.parts[1:]).encode(), {})
    try:
        for parent in reversed(path.parents):
            if _redirects(parent):
                raise RegistryError("UNSAFE_PATH")
        if (not fresh or os.path.lexists(path)) and _redirects(path):
            raise RegistryError("UNSAFE_PATH")
    except (FileNotFoundError, NotADirectoryError):
        raise RegistryError("OUTPUT_PARENT_MISSING" if fresh else "SOURCE_NOT_FOUND") from None
    except PermissionError:
        raise RegistryError("ACCESS_DENIED") from None
    return path


def _read_file(path, maximum, budget_error):
    """Match the opened ordinary file to the validated path before reading its bytes."""
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise RegistryError("UNSAFE_PATH")
    if before.st_size > maximum:
        raise RegistryError(budget_error)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as handle:
        opened = os.fstat(handle.fileno())
        if not stat.S_ISREG(opened.st_mode) or not os.path.samestat(before, opened):
            raise RegistryError("LOCAL_INPUT_CHANGED")
        if opened.st_size > maximum:
            raise RegistryError(budget_error)
        data = handle.read(maximum + 1)
        after = os.fstat(handle.fileno())
    if (len(data) != before.st_size or before.st_size != after.st_size
            or before.st_mtime_ns != after.st_mtime_ns or _redirects(path)
            or not os.path.samestat(before, path.lstat())):
        raise RegistryError("LOCAL_INPUT_CHANGED")
    return data


def _plan(source_binding, objective, status, reason, *, inventory=(), adapter=None, evidence=None, limits=None):
    payload = {"schemaVersion": SCHEMA, "source": source_binding, "objective": objective,
               "status": status, "reason": reason, "inventory": list(inventory), "adapter": adapter,
               "discovery": evidence or {}, "limits": {"planBytes": MAX_PLAN_BYTES, **(limits or {})}}
    return {**payload, "planId": _id("plan", payload)}


def _declined(binding, objective, reason, **fields):
    return Discovery(_plan(binding, objective, "unsupported", reason, **fields))


def read_plan(path, expected, input_path, *, status="plan-ready"):
    if path.suffix.casefold() != ".json":
        raise RegistryError("INVALID_LOCAL_PLAN")
    path = local_path(path)
    raw = _read_file(path, MAX_PLAN_BYTES, "LOCAL_PLAN_BUDGET_EXCEEDED")
    try:
        plan = json.loads(raw)
        if (raw != (canonical_json(plan) + "\n").encode() or plan["schemaVersion"] != SCHEMA
                or not re.fullmatch(r"plan:[0-9a-f]{64}", expected)
                or plan["planId"] != expected
                or _id("plan", {key: value for key, value in plan.items() if key != "planId"}) != expected
                or plan["status"] != status):
            raise ValueError
        if plan["source"]["path"] != str(input_path):
            raise RegistryError("LOCAL_PLAN_SOURCE_MISMATCH")
        binding = plan["source"]
        if binding["kind"] == "git":
            if any(not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", binding[key])
                   for key in ("commit", "tree")):
                raise ValueError
        elif binding["kind"] != "document" or not re.fullmatch(r"[0-9a-f]{64}", binding["sha256"]):
            raise ValueError
        return plan
    except RegistryError:
        raise
    except (KeyError, TypeError, ValueError, RecursionError):
        raise RegistryError("INVALID_LOCAL_PLAN") from None


def check_checkout(root, commit, inventory):
    # A status check cannot establish cleanliness when Git is told to skip a path.
    records = _git(root, "ls-files", "-v", "-z")
    if any(row[:1] == b"S" or row[:1].islower() for row in records.rstrip(b"\0").split(b"\0")):
        raise RegistryError("UNSUPPORTED_CHECKOUT_INDEX")
    checked = set()
    for entry in inventory:
        path = root / entry["path"]
        candidates = reversed([candidate for candidate in path.parents if candidate != root
                               and candidate.is_relative_to(root)])
        for candidate in candidates:
            if candidate not in checked and os.path.lexists(candidate) and _redirects(candidate):
                raise RegistryError("UNSAFE_PATH")
            checked.add(candidate)
        if entry["mode"] != "120000" and os.path.lexists(path) and _redirects(path):
            raise RegistryError("UNSAFE_PATH")
    _checked_commit(root, commit, None)


def qualify_git_lane(root, lane, manifest_ref, limits):
    manifest = "go.mod" if lane == "go" else "pom.xml"
    adapter = {"id": lane, "version": "1.0" if lane == "go" else "kge-local-java/1"}
    try:
        text = source._blob(root, *manifest_ref).decode("utf-8-sig")
        if lane == "go":
            declared_text.module(text.splitlines())
            limits.update(declarationBytes=source.MAX_DECLARATION_BYTES, topologyBytes=source.MAX_TOPOLOGY_BYTES)
        else:
            from kge_v5.local_java import proof

            _maven(manifest, text, literal_modules=True)
            limits.update(javaRouteAnnotationsPerFile=proof.MAX_MAPPINGS, extractedFacts=proof.MAX_FACTS)
    except RegistryError:
        raise
    except (ValueError, ParseError):
        return None, "UNSUPPORTED_LOCAL_MANIFEST"
    if lane == "go":
        from kge_v5.local_go import build_profile, proof

        try:
            proof.parser()
        except RegistryError as error:
            return None, error.code
        adapter["dependencies"] = proof.DEPENDENCIES
        adapter["profile"] = build_profile.Profile.from_args(None, None, [], False, False).summary()
    return adapter, None


def git_binding(root, commit, tree):
    repository = repository_identity(root)
    binding = {"path": str(root), "kind": "git", "commit": commit, "tree": tree,
               "repositoryId": repository[0], "repository": repository[1]}
    return binding, repository


def _git_plan(path, objective, expected=None, *, reviewed_source=None):
    expected_source = expected["source"] if expected else reviewed_source
    pinned = source.pinned_tree(path, expected=expected_source["commit"] if expected_source else None)
    root, commit, tree, rows = pinned
    binding, repository = git_binding(root, commit, tree)
    if expected_source and binding != expected_source:
        raise RegistryError("LOCAL_INPUT_CHANGED")
    limits = {"gitEntries": source.MAX_ENTRIES, "gitMetadataEntries": source.MAX_GIT_METADATA,
              "blobBytes": source.MAX_BLOB, "totalBlobBytes": source.MAX_BYTES, "graphBytes": MAX_BUNDLE}
    eligible = {"go": 0, "java": 0}
    manifests = {}
    inventory = []
    for row, entry in zip(rows, source.tracked_entries(rows), strict=True):
        parts, relative, kind, oid, raw_size, regular = entry
        size = None if raw_size == b"-" else int(raw_size)
        inventory.append({"path": relative, "kind": kind.decode(), "mode": row[:6].decode(),
                          "objectId": oid.decode(), "bytes": size})
        if not regular or _excluded(parts) or size > source.MAX_BLOB:
            continue
        if relative in {"go.mod", "pom.xml"}:
            manifests[relative] = oid, size
        if (relative.endswith(".go") and not relative.endswith("_test.go")
                and not any(part == "testdata" or part.startswith((".", "_")) for part in parts)):
            eligible["go"] += 1
        if (relative.endswith(".java") and not any(part.startswith(".") for part in parts)
                and any(parts[index:index + 3] == ["src", "main", "java"] for index in range(len(parts) - 3))):
            eligible["java"] += 1
    if expected and inventory != expected["inventory"]:
        raise RegistryError("LOCAL_INPUT_CHANGED")
    check_checkout(root, commit, inventory)
    candidates = [lane for lane, manifest in (("go", "go.mod"), ("java", "pom.xml"))
                  if manifest in manifests and eligible[lane]]
    evidence = {"trackedEntries": len(inventory), "rootManifests": sorted(manifests),
                "eligibleSourcePaths": eligible, "candidates": candidates}
    common = {"inventory": inventory, "evidence": evidence, "limits": limits}
    if len(candidates) == 2:
        return Discovery(_plan(binding, objective, "ambiguous", "MULTIPLE_LOCAL_ADAPTERS", **common),
                         pinned=pinned, repository=repository)
    if not candidates:
        return _declined(binding, objective, "INSUFFICIENT_LOCAL_EVIDENCE", **common)
    lane, = candidates
    manifest = "go.mod" if lane == "go" else "pom.xml"
    adapter, error = qualify_git_lane(root, lane, manifests[manifest], limits)
    if error:
        return _declined(binding, objective, error, **common)
    return Discovery(_plan(binding, objective, "plan-ready", "LOCAL_ADAPTER_SELECTED", adapter=adapter, **common),
                     pinned=pinned, repository=repository)


def discover(path, objective, *, expected=None, reviewed_source=None):
    if objective is not None and (not isinstance(objective, str)
                                  or len(objective.encode("utf-8")) > 2048 or "\0" in objective):
        raise RegistryError("INVALID_LOCAL_OBJECTIVE")
    ordinary = path.lstat()
    is_directory = stat.S_ISDIR(ordinary.st_mode)
    if reviewed_source is not None and (not is_directory or str(path) != reviewed_source["path"]):
        raise RegistryError("LOCAL_INPUT_CHANGED")
    if expected and (expected["source"]["kind"] == "git") != is_directory:
        raise RegistryError("LOCAL_INPUT_CHANGED")
    if is_directory:
        if not os.path.lexists(path / ".git"):
            return _declined({"path": str(path), "kind": "directory"}, objective, "LOCAL_CHECKOUT_REQUIRED")
        return _git_plan(path, objective, expected, reviewed_source=reviewed_source)
    binding = {"path": str(path), "kind": "document", "format": path.suffix.casefold().removeprefix(".")}
    entry = ({"path": path.name, "kind": "file", "bytes": ordinary.st_size},)
    evidence = {"trackedEntries": 1}
    if path.suffix.casefold() in _BINARY_FORMATS:
        return _declined(binding, objective, "UNSUPPORTED_LOCAL_DOCUMENT_FORMAT", inventory=entry, evidence=evidence)
    if path.suffix.casefold() not in _MARKDOWN_FORMATS:
        return _declined(binding, objective, "UNSUPPORTED_LOCAL_INPUT", inventory=entry, evidence=evidence)
    try:
        data = _read_file(path, MAX_DOCUMENT_BYTES, "LOCAL_DOCUMENT_BUDGET_EXCEEDED")
    except RegistryError as error:
        if error.code == "LOCAL_DOCUMENT_BUDGET_EXCEEDED":
            return _declined(binding, objective, error.code, inventory=entry, evidence=evidence,
                             limits={"documentBytes": MAX_DOCUMENT_BYTES})
        raise
    binding.update(documentId=_id("document", str(path)), sha256=sha256(data).hexdigest(), bytes=len(data))
    inventory = ({"path": path.name, "kind": "file", "bytes": len(data), "sha256": binding["sha256"]},)
    limits = {"documentBytes": MAX_DOCUMENT_BYTES, "headings": MAX_HEADINGS, "graphBytes": MAX_DOCUMENT_GRAPH_BYTES}
    try:
        text = data.decode("utf-8-sig")
        if "\0" in text or "\r" in text.replace("\r\n", ""):
            raise ValueError
    except ValueError:
        return _declined(binding, objective, "UNSUPPORTED_LOCAL_MARKDOWN_ENCODING",
                         inventory=inventory, evidence=evidence, limits=limits)
    document_plan = _plan(binding, objective, "plan-ready", "LOCAL_ADAPTER_SELECTED", inventory=inventory,
                          evidence=evidence, limits=limits, adapter={"id": "markdown", "version": "kge-local-markdown/1"})
    return Discovery(document_plan, document=data)
