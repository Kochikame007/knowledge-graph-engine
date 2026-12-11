"""Approval and bounded discovery for pinned local Git checkouts."""

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
import os
import re
import stat
import subprocess
import unicodedata

from kge_v5.sources.registry import RegistryError, _authorize, _digest, _load


@dataclass(frozen=True)
class LocalBinding:
    repository_id: str
    root: Path
    expected_origin: str | None = None


@dataclass(frozen=True)
class SourceScope:
    enterprise: str
    registry_revision: str
    repository_id: str
    commit: str
    approved_by: str


def propose_source_scope(workspace, enterprise, repository_id, commit, *, actor, policy):
    """Prepare a digest-bound request for one exact repository revision."""
    _authorize(actor, policy, "propose_source_scope", (enterprise, repository_id))
    registry = _load(workspace, enterprise)
    if repository_id not in {entry["id"] for entry in registry["repositories"]}:
        raise RegistryError("INVALID_SCOPE", ("repositoryId",))
    if not isinstance(commit, str) or not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", commit):
        raise RegistryError("REVISION_UNAVAILABLE", ("commit",))
    proposal = {
        "enterprise": enterprise,
        "registry_revision": registry["revision"],
        "repository_id": repository_id,
        "commit": commit,
        "proposed_by": actor,
    }
    return {**proposal, "digest": _digest(proposal)}


def approve_source_scope(workspace, proposal, reviewed_digest, *, actor, policy):
    """Issue a source-only approval. The trusted host retains this record."""
    allowed = {"enterprise", "repository_id", "commit", "registry_revision", "proposed_by"}
    if not isinstance(proposal, dict) or proposal.keys() != allowed | {"digest"}:
        raise RegistryError("INVALID_SCHEMA")
    scope = (proposal["enterprise"], proposal["repository_id"], proposal["commit"])
    _authorize(actor, policy, "approve_source_scope", scope)
    if actor == proposal["proposed_by"]:
        raise RegistryError("SELF_APPROVAL")
    payload = {key: proposal[key] for key in allowed}
    if reviewed_digest != proposal["digest"] or reviewed_digest != _digest(payload):
        raise RegistryError("APPROVAL_MISMATCH")
    current = propose_source_scope(workspace, *scope, actor=proposal["proposed_by"], policy=policy)
    if current["registry_revision"] != proposal["registry_revision"]:
        raise RegistryError("REGISTRY_STALE_BASE")
    del payload["proposed_by"]
    return SourceScope(**payload, approved_by=actor)


def _redirects(path):
    metadata = path.lstat()
    return stat.S_ISLNK(metadata.st_mode) or bool(
        getattr(metadata, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _checkout_root(binding):
    root = Path(binding.root)
    if not root.is_absolute() or ".." in root.parts:
        raise RegistryError("INVALID_SCOPE", ("binding.root",))
    try:
        if any(_redirects(path) for path in (*reversed(root.parents), root, root / ".git")):
            raise RegistryError("UNSAFE_PATH")
    except (FileNotFoundError, NotADirectoryError):
        raise RegistryError("SOURCE_NOT_FOUND") from None
    except PermissionError:
        raise RegistryError("ACCESS_DENIED") from None
    if not (root / ".git").is_dir():
        raise RegistryError("SOURCE_IDENTITY_MISMATCH")
    for relative in ("config", "HEAD", "objects", "objects/info", "objects/pack", "refs"):
        path = root / ".git" / relative
        if path.exists() and _redirects(path):
            raise RegistryError("UNSAFE_PATH")
    for filename in ("alternates", "http-alternates"):
        candidate = root / ".git" / "objects" / "info" / filename
        if os.path.lexists(candidate):
            raise RegistryError("UNSUPPORTED_CHECKOUT_CONFIG")
    return root


def _git_environment():
    environment = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    environment.update({
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_NO_REPLACE_OBJECTS": "1",
        "GIT_NO_LAZY_FETCH": "1",
    })
    return environment


def _git_args(root, args):
    return ["git", "-C", str(root), "-c", "core.fsmonitor=false", *args]


def _git(root, *args, error="SOURCE_IDENTITY_MISMATCH"):
    try:
        result = subprocess.run(
            _git_args(root, args), env=_git_environment(), stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=15, check=True,
        )
    except (OSError, subprocess.SubprocessError):
        raise RegistryError(error) from None
    return result.stdout


def _check_git_config(root):
    config = _git(root, "config", "--local", "--no-includes", "--null", "--name-only", "--list")
    risky = (b"include.", b"includeif.", b"filter.", b"core.worktree",
             b"extensions.worktreeconfig", b"extensions.partialclone")
    if any(key.lower().startswith(risky) or key.lower().endswith(b".promisor")
           for key in config.split(b"\x00")):
        raise RegistryError("UNSUPPORTED_CHECKOUT_CONFIG")


def _checked_commit(root, commit, origin, *, metadata_only=False):
    _check_git_config(root)
    if origin is not None:
        actual = _git(root, "config", "--local", "--no-includes", "--get", "remote.origin.url")
        if actual.rstrip(b"\r\n") != origin.encode("utf-8"):
            raise RegistryError("SOURCE_IDENTITY_MISMATCH")
    head = _git(root, "rev-parse", "--verify", "HEAD", error="REVISION_UNAVAILABLE").strip()
    if head != commit.encode("ascii"):
        raise RegistryError("REVISION_UNAVAILABLE")
    # The reviewed inventory authorizes pinned objects only. Git status can
    # read changed working-tree bytes when its cached stat information is stale.
    if not metadata_only and _git(root, "status", "--porcelain=v1", "--untracked-files=normal",
                                 "--ignore-submodules=all"):
        raise RegistryError("DIRTY_CHECKOUT")


_EXCLUDED = {".git", "node_modules", "vendor", "target", "dist", "build", ".venv"}
_MANIFESTS = {
    "pom.xml": "maven",
    "build.gradle": "gradle",
    "build.gradle.kts": "gradle",
    "package.json": "npm",
    "project.json": "project-json",
    "pyproject.toml": "python",
    "go.mod": "go",
    "cargo.toml": "cargo",
}
_WINDOWS_DEVICES = {"con", "prn", "aux", "nul"} | {
    f"{prefix}{number}" for prefix in ("com", "lpt") for number in "123456789¹²³"
}


def _portable_parts(raw, seen):
    try:
        name = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise RegistryError("UNSAFE_PATH") from None
    parts = name.split("/")
    if any(
        not part or part in {".", ".."} or part.endswith((".", " "))
        or part.split(".", 1)[0].casefold() in _WINDOWS_DEVICES
        or any(character in '<>:"\\|?*' or ord(character) < 32 for character in part)
        for part in parts
    ):
        raise RegistryError("UNSAFE_PATH")
    for length in range(1, len(parts) + 1):
        prefix = "/".join(parts[:length])
        key = unicodedata.normalize("NFC", prefix).casefold()
        if seen.setdefault(key, prefix) != prefix:
            raise RegistryError("CASE_COLLISION")
    return parts


def _excluded(parts):
    folded = [part.casefold() for part in parts]
    basename = folded[-1]
    return (any(part in _EXCLUDED for part in folded) or basename.startswith(".env")
            or basename in {"id_rsa", "id_ed25519", "credentials.json"}
            or basename.endswith((".pem", ".key", ".p12", ".pfx")))


def _excluded_dependency_link(root, parts, object_id, size):
    """Recognize an ignored dependency link from Git metadata without opening its target."""
    if not 0 < size <= 4096:
        return False
    raw = _git(root, "cat-file", "blob", object_id.decode("ascii"), error="UNSAFE_PATH")
    try:
        target = raw.decode("utf-8")
    except UnicodeError:
        return False
    if len(raw) != size or target.startswith("/") or "\\" in target or ":" in target:
        return False
    resolved = list(parts[:-1])
    for part in target.split("/"):
        if part == "..":
            if not resolved:
                return False
            resolved.pop()
        elif part and part != ".":
            resolved.append(part)
    if not resolved:
        return False
    _portable_parts("/".join(resolved).encode(), {})
    folded = {part.casefold() for part in resolved}
    return ".git" not in folded and bool(folded & _EXCLUDED)


def _tree(root, commit, maximum):
    # Bound the tree bytes before parsing them, including entries later excluded.
    try:
        with subprocess.Popen(
            _git_args(root, ("ls-tree", "-r", "-z", "-l", commit)),
            env=_git_environment(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        ) as process:
            data = process.stdout.read(maximum + 1)
            if len(data) > maximum:
                process.kill()
                return data[:maximum].split(b"\x00")[:-1], True
            try:
                status = process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                raise
            if status != 0:
                raise RegistryError("REVISION_UNAVAILABLE")
    except (OSError, subprocess.SubprocessError):
        raise RegistryError("REVISION_UNAVAILABLE") from None
    return data.split(b"\x00")[:-1], False


def snapshot_identity(scope):
    return "snap:" + _digest({"enterprise": scope.enterprise, "repository": scope.repository_id,
                              "commit": scope.commit})


def discover_local_source(workspace, scope, binding, *, actor, policy,
                          max_entries=10000, max_file_bytes=1024 * 1024, reviewed=None):
    """Inventory tracked metadata after the host supplies an approved scope and binding."""
    if not isinstance(scope, SourceScope):
        raise RegistryError("SOURCE_SCOPE_REQUIRED")
    if not isinstance(binding, LocalBinding) or scope.repository_id != binding.repository_id:
        raise RegistryError("SOURCE_IDENTITY_MISMATCH")
    _authorize(actor, policy, "read_local_source",
               (scope.enterprise, scope.repository_id, scope.commit, binding.root))
    if _load(workspace, scope.enterprise)["revision"] != scope.registry_revision:
        raise RegistryError("REGISTRY_STALE_BASE")
    if (type(max_entries) is not int or not 1 <= max_entries <= 100000
            or type(max_file_bytes) is not int or max_file_bytes < 1):
        raise RegistryError("INVALID_BUDGET")
    root = _checkout_root(binding)
    _checked_commit(root, scope.commit, binding.expected_origin, metadata_only=reviewed is not None)
    raw_limit = max_entries if reviewed is None else max_entries + len(reviewed.excluded)
    entries, truncated = _tree(root, scope.commit, min(raw_limit * 4096, 8 * 1024 * 1024))
    if reviewed is not None and (truncated or len(entries) > raw_limit):
        raise RegistryError("REVIEWED_INVENTORY_MISMATCH")
    files = []
    modules = {}
    seen = {}
    excluded = 0
    dependency_links = 0
    reviewed_files, reviewed_exclusions = {}, {}
    for item in entries[:raw_limit]:
        metadata, raw_path = item.split(b"\t", 1)
        mode, kind, object_id, size = metadata.split()
        parts = _portable_parts(raw_path, seen)
        path = PurePosixPath(*parts)
        if reviewed is not None:
            if mode not in {b"100644", b"100755"} or kind != b"blob":
                raise RegistryError("REVIEWED_INVENTORY_MISMATCH")
            record = object_id.decode("ascii"), int(size)
            if _excluded(parts) or int(size) > max_file_bytes:
                if (path.suffix.casefold() not in {".pdf", ".docx"} or _excluded(parts)
                        or reviewed.excluded.get(str(path)) != record):
                    raise RegistryError("REVIEWED_INVENTORY_MISMATCH")
                reviewed_exclusions[str(path)] = record
            else:
                reviewed_files[str(path)] = record
        if mode == b"120000":
            if not _excluded_dependency_link(root, parts, object_id, int(size)):
                raise RegistryError("UNSAFE_PATH")
            excluded += 1
            dependency_links += 1
            continue
        if kind != b"blob" or _excluded(parts) or int(size) > max_file_bytes:
            excluded += 1
            continue
        current = root
        for part in parts:
            current /= part
            try:
                if _redirects(current):
                    raise RegistryError("UNSAFE_PATH")
            except (FileNotFoundError, NotADirectoryError, PermissionError):
                raise RegistryError("CHECKOUT_CHANGED") from None
        files.append({"path": str(path), "bytes": int(size)})
        if technology := _MANIFESTS.get(path.name.casefold()):
            modules.setdefault(str(path.parent), []).append({"path": str(path), "technology": technology})
    if reviewed is not None:
        if len(files) > max_entries:
            raise RegistryError("REVIEWED_INVENTORY_MISMATCH")
        reviewed.check(reviewed_files, reviewed_exclusions)
    else:
        truncated = truncated or len(entries) > max_entries
    _checked_commit(root, scope.commit, binding.expected_origin, metadata_only=reviewed is not None)
    return {
        "repositoryId": scope.repository_id,
        "commit": scope.commit,
        "files": sorted(files, key=lambda entry: entry["path"]),
        "moduleCandidates": [{"path": path, "manifests": manifests} for path, manifests in sorted(modules.items())],
        "excludedCount": excluded,
        **({"excludedDependencyLinks": dependency_links} if dependency_links else {}),
        "truncated": truncated,
    }
