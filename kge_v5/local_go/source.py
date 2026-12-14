"""Bounded, read-only Git object intake for the standalone lane."""

from hashlib import new
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from kge_v5.sources.registry import RegistryError
from kge_v5.sources.source import (
    LocalBinding, _check_git_config, _checked_commit, _checkout_root, _excluded, _git, _git_environment,
    _portable_parts, _redirects, _tree,
)


MAX_ENTRIES = 10_000
MAX_BLOB = 1024 * 1024
MAX_BYTES = 32 * MAX_BLOB
MAX_GIT_METADATA = 150_000
MAX_DECLARATION_BYTES = 8 * MAX_BLOB
MAX_TOPOLOGY_BYTES = 16 * MAX_BLOB
_OID = re.compile(rb"(?:[0-9a-f]{40}|[0-9a-f]{64})")
_GITHUB = re.compile(r"https://github\.com/([A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?)/"
                     r"([A-Za-z0-9_.-]{1,100})/?")


def github_url(value):
    match = _GITHUB.fullmatch(value)
    if match:
        owner, repository = match.groups()
        repository = repository.removesuffix(".git")
        if repository not in ("", ".", ".."):
            return f"https://github.com/{owner}/{repository}.git", repository
    raise RegistryError("INVALID_GITHUB_URL")


def _public_git(directory, *arguments):
    # Strip inherited Git options and disable credential contributors, redirects and other protocols.
    options = ["-c", "credential.helper=", "-c", "core.askPass=", "-c", "http.followRedirects=false",
               "-c", "protocol.allow=never", "-c", "protocol.https.allow=always"]
    # Libcurl can otherwise discover a user's netrc independently of Git helpers.
    environment = {key: value for key, value in _git_environment().items()
                   if key.upper() not in {"HOME", "USERPROFILE", "NETRC"}}
    try:
        with TemporaryDirectory(prefix="anonymous-", dir=directory) as home:
            environment.update(HOME=home, USERPROFILE=home, NETRC=str(Path(home) / ".netrc"), GCM_INTERACTIVE="never")
            subprocess.run(["git", *options, *arguments], cwd=directory, env=environment,
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=90, check=True)
    except (OSError, subprocess.SubprocessError):
        raise RegistryError("PUBLIC_CLONE_FAILED") from None


def _clone(url, target, commit=None):
    if commit is None:
        _public_git(target.parent, "clone", "--depth=1", "--no-tags", "--no-checkout",
                    "--no-recurse-submodules", "--template=", "--", url, str(target))
        return
    _public_git(target.parent, "init", "--quiet", "--template=", str(target))
    _git(target, "remote", "add", "origin", url, error="PUBLIC_CLONE_FAILED")
    _public_git(target, "fetch", "--depth=1", "--no-tags", "--no-recurse-submodules", "--", url, commit)
    if _revision(target, "FETCH_HEAD^{commit}") != commit:
        raise RegistryError("REVISION_UNAVAILABLE")
    _git(target, "update-ref", "--no-deref", "HEAD", commit, error="PUBLIC_CLONE_FAILED")


def _revision(root, expression):
    value = _git(root, "rev-parse", "--verify", expression, error="REVISION_UNAVAILABLE").strip()
    if not _OID.fullmatch(value):
        raise RegistryError("REVISION_UNAVAILABLE")
    return value.decode("ascii")


def _blob(root, object_id, size):
    data = _git(root, "cat-file", "blob", object_id.decode("ascii"), error="GIT_BLOB_UNAVAILABLE")
    digest = new("sha1" if len(object_id) == 40 else "sha256")
    digest.update(f"blob {len(data)}\0".encode("ascii"))
    digest.update(data)
    if len(data) != size or digest.hexdigest().encode("ascii") != object_id:
        raise RegistryError("GIT_BLOB_CHANGED")
    return data


def _declaration_lane(parts):
    lower = parts[-1].casefold()
    if lower.endswith((".md", ".markdown")):
        return "Docs"
    if parts[-1] == "go.mod":
        return "Modules"
    if len(parts) == 3 and parts[:2] == [".github", "workflows"] and lower.endswith((".yaml", ".yml")):
        return "Workflows"
    return None


def _compose(path):
    return re.fullmatch(r"(?:docker-)?compose(?:\.[a-z0-9_-]+)?\.ya?ml", path.rsplit("/", 1)[-1]) is not None


def _topology_inputs(root, candidates):
    if not any(_compose(path) for path in candidates):
        return None
    data, withheld, used = {}, {}, 0
    # Read manifests first so a bounded scan retains the inventory of service declarations.
    for path in sorted(candidates, key=lambda path: (not _compose(path), path)):
        object_id, size, ordinary = candidates[path]
        if not ordinary:
            withheld[path] = "source_excluded"
        elif size > MAX_BLOB or used + size > MAX_TOPOLOGY_BYTES:
            withheld[path] = "blob_budget"
        else:
            data[path] = _blob(root, object_id, size)
            used += size
    return data, withheld


def pin_checkout(root, origin=None, expected=None, *, require_clean=False):
    """Validate local Git metadata and bind HEAD without enumerating source paths."""
    root = _checkout_root(LocalBinding("repo:local-go", root))
    metadata = root / ".git"
    if any(os.path.lexists(metadata / name) for name in ("commondir", "gitdir")):
        raise RegistryError("UNSUPPORTED_CHECKOUT_CONFIG")
    count = 0
    pending = [metadata]
    while pending:
        for path in pending.pop().iterdir():
            count += 1
            if count > MAX_GIT_METADATA:
                raise RegistryError("GIT_METADATA_BUDGET_EXCEEDED")
            if _redirects(path):
                raise RegistryError("UNSAFE_PATH")
            if path.is_dir():
                pending.append(path)
    _check_git_config(root)
    commit = _revision(root, "HEAD^{commit}")
    if expected is not None and expected != commit:
        raise RegistryError("REVISION_UNAVAILABLE")
    _checked_commit(root, commit, origin, metadata_only=not require_clean)
    tree = _revision(root, f"{commit}^{{tree}}")
    return root, commit, tree


def pinned_tree(root, origin=None, expected=None, *, require_clean=False):
    root, commit, tree = pin_checkout(root, origin, expected, require_clean=require_clean)
    rows, truncated = _tree(root, commit, 8 * MAX_BLOB)
    if truncated or len(rows) > MAX_ENTRIES:
        raise RegistryError("GIT_TREE_BUDGET_EXCEEDED")
    return root, commit, tree, rows


def tracked_entries(rows):
    seen = {}
    for row in rows:
        header, path = row.split(b"\t", 1)
        parts = _portable_parts(path, seen)
        path = "/".join(parts)
        mode, kind, object_id, size = header.split()
        regular = kind == b"blob" and mode in (b"100644", b"100755")
        yield parts, path, kind, object_id, size, regular


def _snapshot(root, name, origin=None, expected=None, *, include_examples=False, pinned=None):
    root, commit, tree, rows = pinned if pinned is not None else pinned_tree(root, origin, expected)
    go, manifests, skipped, inventory, declaration_inputs = {}, {}, {}, {}, {}
    used = declaration_bytes = 0
    topology_candidates = {}
    for parts, path, kind, object_id, size, regular in tracked_entries(rows):
        inventory[path] = {"kind": kind.decode("ascii"), "bytes": None if size == b"-" else int(size),
                           "ordinary": regular and not _excluded(parts)}
        if (_compose(path) or parts[-1].startswith("Dockerfile")
                or parts[-1].endswith((".py", ".html", ".jinja", ".jinja2", ".js", ".mjs", ".dockerignore"))):
            topology_candidates[path] = (object_id, int(size) if regular else 0, inventory[path]["ordinary"])
        declared_lane = _declaration_lane(parts)
        if declared_lane:
            if not inventory[path]["ordinary"]:
                declaration_inputs[path] = (declared_lane, None, "source_excluded")
            elif int(size) > MAX_BLOB or declaration_bytes + int(size) > MAX_DECLARATION_BYTES:
                declaration_inputs[path] = (declared_lane, None, "blob_budget")
            else:
                declaration_inputs[path] = (declared_lane, _blob(root, object_id, int(size)), None)
                declaration_bytes += int(size)
        if not (parts[-1] == "go.mod" or path.endswith(".go")):
            continue
        hidden = any(p == "testdata" or p.startswith((".", "_")) and
                     not (include_examples and p == "_examples" and index < len(parts) - 1)
                     for index, p in enumerate(parts))
        if _excluded(parts) or hidden:
            skipped[path] = "excluded_path"
        elif not regular:
            skipped[path] = "nonregular_git_entry"
        elif int(size) > MAX_BLOB or used + int(size) > MAX_BYTES:
            skipped[path] = "blob_budget"
        else:
            data = declaration_inputs.get(path, (None, None, None))[1]
            if data is None:
                data = _blob(root, object_id, int(size))
            used += len(data)
            (go if path.endswith(".go") else manifests)[path] = data
    topology_inputs = _topology_inputs(root, topology_candidates)
    _checked_commit(root, commit, origin, metadata_only=True)
    if origin is None and pinned is None:
        try:
            configured = _git(root, "config", "--local", "--no-includes", "--get", "remote.origin.url")
            _, name = github_url(configured.decode("utf-8").rstrip("\r\n"))
        except (RegistryError, UnicodeError):
            pass
    return commit, tree, name, go, manifests, skipped, len(rows), inventory, declaration_inputs, topology_inputs


def load_snapshot(checkout, url, output, expected=None, *, include_examples=False):
    if expected is not None and not _OID.fullmatch(expected.encode("ascii", errors="replace")):
        raise RegistryError("INVALID_COMMIT")
    if url is not None:
        origin, name = github_url(url)
        with TemporaryDirectory(prefix="kge-go-") as temporary:
            root = Path(temporary) / "checkout"
            _clone(origin, root, expected)
            return _snapshot(root, name, origin, expected, include_examples=include_examples)
    root = Path(os.path.abspath(checkout))
    if output.is_relative_to(root.resolve()):
        raise RegistryError("OUTPUT_WITHIN_SOURCE")
    return _snapshot(root, root.name, expected=expected, include_examples=include_examples)
