#!/usr/bin/env python3
"""Small offline file-based application knowledge graph toolkit.

Python stdlib only. All writes are limited to an explicit --output folder.
Does not modify registered source repos or make network calls.
"""
from __future__ import annotations

import argparse
from collections import Counter, deque
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import subprocess
import sys
import tempfile

from kg_identity import INDEX_PATH, build_identity_index

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_VERSION = "1.0"
COMPILED_PATH = "knowledge/graph/compiled.json"
PROFILE_VERSION = "1.0"
OKF_VERSION = "0.2"
OKF_SPEC = (
    "https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/"
    "62432a095456147ee71e70ac6e4dc0d2dea3ac30/okf/SPEC.md"
)
STATUSES = {"SYNTHETIC", "REPORTED", "INFERRED", "SOURCE_VERIFIED", "APPROVED", "UNRESOLVED"}
IGNORE_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "node_modules", "dist", "build",
    "target", ".next", ".angular", ".gradle", "coverage", "out", "__pycache__",
    "tmp", "temp", ".idea", ".vscode", "logs", ".terraform", "vendor", "dump", "dumps",
    "secrets", "credentials", "customer-data", "private",
}
SCAN_EXT = {".java", ".ts", ".tsx", ".js", ".jsx", ".xml", ".json", ".yml", ".yaml", ".md", ".gradle", ".sql"}
SENSITIVE_SUFFIXES = {".pem", ".p12", ".pfx", ".key", ".jks", ".keystore", ".env", ".log", ".csv", ".xlsx", ".pdf"}
SENSITIVE_TERMS = {"secret", "credential", "password", "token", "private-key", "customer-data", "account-export"}


def now():
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: dict, *, overwrite=True, newline=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not overwrite:
        return False
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline=newline)
    os.replace(temp, path)
    return True


def write_text(path: Path, text: str, *, overwrite=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not overwrite:
        return False
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, path)
    return True


def _atomic_json(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    descriptor, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except (OSError, UnicodeError):
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def validate_slug(s: str, label: str) -> str:
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}", s):
        raise ValueError(f"{label} must use letters, numbers, ., _, or - (max 80 characters)")
    return s


def output_root(s: str) -> Path:
    p = Path(s).expanduser().resolve()
    if p == Path(p.anchor):
        raise ValueError("Refusing filesystem root as output directory")
    return p


@contextmanager
def _bundle_write_lock(out):
    reports = out / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    lock_path = reports / "writer.lock"
    try:
        descriptor = os.open(
            str(lock_path),
            os.O_CREAT | os.O_EXCL | os.O_WRONLY,
            0o600,
        )
    except FileExistsError as exc:
        raise ValueError(
            f"Another bundle writer is active or left a lock at {lock_path}; "
            "verify no writer is active before removing it"
        ) from exc
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as lock_file:
            lock_file.write(f"pid={os.getpid()}\n")
        yield
    finally:
        lock_path.unlink()


def relative_or_parent(a: Path, b: Path) -> bool:
    """True if a and b overlap as directory trees."""
    return a == b or a in b.parents or b in a.parents


def _is_reparse_point(path: Path) -> bool:
    info = path.lstat()
    if path.is_symlink():
        return True
    is_junction = getattr(path, "is_junction", None)
    if callable(is_junction) and is_junction():
        return True
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return bool(getattr(info, "st_file_attributes", 0) & reparse_flag)


def repository_path(value, *, registered=False):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Repository path must be explicit and nonempty")
    path = Path(value).expanduser()
    if registered and not path.is_absolute():
        raise ValueError(f"Registered repository path must be absolute: {path}")
    if _is_reparse_point(path):
        raise ValueError(f"Symlink or reparse-point repository root is not permitted: {path}")
    repo = path.resolve(strict=True)
    if not repo.is_dir():
        raise ValueError(f"Repository path is not a directory: {repo}")
    if Path(os.path.abspath(path)) != repo:
        raise ValueError(f"Repository path crosses a symlink or junction: {path}")
    return repo


def repo_snapshot(repo: Path):
    if not repo.is_dir() or _is_reparse_point(repo):
        raise ValueError("Selected repository must be an existing non-symlink directory")
    git_metadata = repo / ".git"
    if not git_metadata.exists() or _is_reparse_point(git_metadata):
        return {
            "branch": "UNKNOWN",
            "commit": "UNVERSIONED",
            "dirtyTrackedFiles": None,
            "dirtyWorkingTree": None,
        }

    def run_git(*args):
        result = subprocess.run(
            ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", str(repo), *args],
            capture_output=True, text=True, timeout=10, check=False,
        )
        return result.stdout.strip() if result.returncode == 0 else None
    try:
        top_level = run_git("rev-parse", "--show-toplevel")
        if not top_level or Path(top_level) != repo:
            return {
                "branch": "UNKNOWN", "commit": "UNVERSIONED",
                "dirtyTrackedFiles": None, "dirtyWorkingTree": None,
            }
        commit = run_git("rev-parse", "HEAD") or "UNVERSIONED"
        branch = run_git("branch", "--show-current") or "DETACHED_OR_UNKNOWN"
        dirty_tracked = run_git("status", "--porcelain", "--untracked-files=no")
        dirty_working_tree = run_git("status", "--porcelain", "--untracked-files=all")
    except (OSError, subprocess.TimeoutExpired):
        commit, branch, dirty_tracked, dirty_working_tree = "UNVERSIONED", "UNKNOWN", None, None
    return {
        "branch": branch,
        "commit": commit,
        "dirtyTrackedFiles": bool(dirty_tracked) if dirty_tracked is not None else None,
        "dirtyWorkingTree": bool(dirty_working_tree) if dirty_working_tree is not None else None,
    }


def _as_list(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _repo_records(args, output):
    paths = _as_list(getattr(args, "repo", None))
    ids = _as_list(getattr(args, "repo_id", None))
    purposes = _as_list(getattr(args, "repo_purpose", None))
    if ids and len(ids) != len(paths):
        raise ValueError("Provide one --repo-id for each --repo")
    if purposes and len(purposes) != len(paths):
        raise ValueError("Provide one --repo-purpose for each --repo")
    records = []
    for index, value in enumerate(paths):
        repo = repository_path(value)
        if relative_or_parent(output, repo):
            if not getattr(args, "allow_output_overlap", False):
                raise ValueError("Knowledge output and source repository must be separate non-overlapping directories")
            if repo == output or repo not in output.parents:
                raise ValueError("Explicit output overlap is allowed only when output is isolated beneath a source repository")
        raw_id = ids[index] if ids else re.sub(r"[^a-zA-Z0-9._-]+", "-", repo.name).strip("-")
        slug = validate_slug(raw_id, "repository id")
        purpose = purposes[index] if purposes else "Application repository; purpose not yet confirmed"
        records.append({"id": f"repo:{slug}", "path": str(repo), "purpose": purpose})
    if len({item["id"] for item in records}) != len(records):
        raise ValueError("Repository IDs must be unique; provide explicit --repo-id values")
    resolved_paths = [Path(item["path"]) for item in records]
    for index, repo in enumerate(resolved_paths):
        for other in resolved_paths[index + 1:]:
            if relative_or_parent(repo, other):
                raise ValueError("Registered repositories must be separate, non-overlapping directory trees")
    return [{**record, **repo_snapshot(Path(record["path"]))} for record in records]


def _yaml_quote(value):
    return json.dumps(str(value), ensure_ascii=False)


def _render_manifest(scope):
    app_code = _yaml_quote(scope["appCode"])
    app_id = _yaml_quote(scope.get("appId", scope["appCode"]))
    project_id = _yaml_quote(scope["project"]["id"])
    project_name = _yaml_quote(scope["project"]["name"])
    lines = [
        "schema_version: \"1.0\"",
        "application:",
        f"  app_id: {app_id}",
        f"  app_code: {app_code}",
        f"  project_id: {project_id}",
        f"  name: {project_name}",
        "  owner: \"UNASSIGNED\"",
        "  risk_tier: \"UNASSESSED\"",
        "  default_sensitivity: \"UNCLASSIFIED\"",
        "knowledge_framework:",
        "  id: \"application-knowledge-repository\"",
        "  version: \"0.1.0\"",
        "  ontology_version: \"1.0\"",
        "  profile:",
        f"    version: {_yaml_quote(PROFILE_VERSION)}",
        f"    okf_version: {_yaml_quote(OKF_VERSION)}",
        f"    okf_spec: {_yaml_quote(OKF_SPEC)}",
        "repository_registry: \"config/scope.json\"",
        "# BEGIN GENERATED REPOSITORY REGISTRY",
        "repositories:",
    ]
    repositories = scope.get("repositories", [])
    if not repositories:
        lines[-1] = "repositories: []"
    else:
        for repo in repositories:
            lines.extend([
                f"  - id: {_yaml_quote(repo['id'])}",
                f"    path: {_yaml_quote(repo['path'])}",
                f"    purpose: {_yaml_quote(repo.get('purpose', 'Purpose not documented'))}",
                f"    branch: {_yaml_quote(repo.get('branch', 'UNKNOWN'))}",
                f"    commit: {_yaml_quote(repo.get('commit', 'UNVERSIONED'))}",
            ])
    lines.extend([
        "# END GENERATED REPOSITORY REGISTRY",
        "sources:",
        "  provenance_registry: \"knowledge/sources/provenance.json\"",
        "  api_catalog: \"knowledge/api-contracts/api-catalog.json\"",
        "review:",
        "  cadence: \"UNSET\"",
        "  last_reviewed: null",
        "",
    ])
    return "\n".join(lines)


def _update_manifest_repositories(out, scope):
    manifest_path = out / "manifest.yaml"
    if not manifest_path.exists():
        return False
    content = manifest_path.read_text(encoding="utf-8")
    start_marker = "# BEGIN GENERATED REPOSITORY REGISTRY"
    end_marker = "# END GENERATED REPOSITORY REGISTRY"
    start = content.find(start_marker)
    end = content.find(end_marker, start + len(start_marker))
    if start < 0 or end < 0:
        return False
    generated = _render_manifest(scope)
    generated_start = generated.find(start_marker)
    generated_end = generated.find(end_marker, generated_start) + len(end_marker)
    end_line = content.find("\n", end)
    end = len(content) if end_line < 0 else end_line
    updated = content[:start] + generated[generated_start:generated_end] + content[end:]
    return write_text(manifest_path, updated, overwrite=True)


def _record_change(out, message):
    log_path = out / "log.md"
    date = datetime.now(timezone.utc).date().isoformat()
    entry = "- " + " ".join(message.splitlines())
    content = log_path.read_text(encoding="utf-8") if log_path.exists() else "# Knowledge change log\n"
    groups = list(re.finditer(r"^## (\d{4}-\d{2}-\d{2})$", content, re.MULTILINE))
    if not groups and re.search(r"^- \d{4}-\d{2}-\d{2} — ", content, re.MULTILINE):
        # Existing bundles use dated bullets without headings.
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(f"\n- {date} — {entry[2:]}\n")
        return
    for group in groups:
        if group[1] == date:
            start = group.end()
            content = content[:start] + "\n\n" + entry + "\n" + content[start:].lstrip("\n")
            break
        if group[1] < date:
            start = group.start()
            content = content[:start] + f"## {date}\n\n{entry}\n\n" + content[start:]
            break
    else:
        content = content.rstrip() + f"\n\n## {date}\n\n{entry}\n"
    write_text(log_path, content)


def _concept(kind, body, *, concept_id=None):
    identity = f"x-kge-id: {json.dumps(concept_id)}\n" if concept_id else ""
    return f"---\ntype: {kind}\n{identity}---\n\n{body}"


def init(args):
    out = output_root(args.output)
    app = validate_slug(args.app_code, "app code")
    project = validate_slug(args.project, "project")
    requested_app_id = getattr(args, "app_id", None)
    app_id = validate_slug(requested_app_id if requested_app_id is not None else app, "application ID")
    scope_path = out / "config/scope.json"
    if scope_path.exists():
        scope = read_json(scope_path)
        if (scope["appCode"] != app or scope["project"]["id"] != project
                or (requested_app_id is not None and scope.get("appId", app) != app_id)):
            raise ValueError("Output already belongs to a different application or project")
        approved = {repository_path(repo["path"], registered=True) for repo in scope["repositories"]}
        for path in _as_list(getattr(args, "repo", None)):
            if repository_path(path) not in approved:
                raise ValueError("Existing scope preserved; use register-repo to approve another repository")
    else:
        _repo_records(args, out)
    with _bundle_write_lock(out):
        return _init_unlocked(args)


def _init_unlocked(args):
    out = output_root(args.output)
    app = validate_slug(args.app_code, "app code")
    project = validate_slug(args.project, "project")
    requested_app_id = getattr(args, "app_id", None)
    app_id = validate_slug(requested_app_id if requested_app_id is not None else app, "application ID")
    scope_path = out / "config/scope.json"
    if scope_path.exists():
        scope = read_json(scope_path)
        if (scope["appCode"] != app or scope["project"]["id"] != project
                or (requested_app_id is not None and scope.get("appId", app) != app_id)):
            raise ValueError("Output already belongs to a different application or project")
        approved = {repository_path(repo["path"], registered=True) for repo in scope["repositories"]}
        for path in _as_list(getattr(args, "repo", None)):
            if repository_path(path) not in approved:
                raise ValueError("Existing scope preserved; use register-repo to approve another repository")
    else:
        scope = {
            "schemaVersion": SCHEMA_VERSION,
            "appId": app_id,
            "appCode": app,
            "project": {"id": project, "name": project},
            "repositories": _repo_records(args, out),
        }
    out.mkdir(parents=True, exist_ok=True)
    files = {
        "config/scope.json": scope,
        "knowledge/graph/nodes.json": {"schemaVersion": SCHEMA_VERSION, "nodes": []},
        "knowledge/graph/edges.json": {"schemaVersion": SCHEMA_VERSION, "edges": []},
        "knowledge/sources/provenance.json": {"schemaVersion": SCHEMA_VERSION, "sources": []},
        "knowledge/api-contracts/api-catalog.json": {"schemaVersion": SCHEMA_VERSION, "operations": []},
    }
    for name, obj in files.items():
        write_json(out / name, obj, overwrite=False)
    for name, body in {
        "knowledge/architecture/application.md": _concept(
            "Application Architecture", "# Application architecture\n\nNo verified implementation information has been indexed.\n",
            concept_id="architecture:application",
        ),
        "knowledge/business-rules/rules.md": _concept(
            "Business Rules", "# Business rules\n\nRecord rules with evidence and verification status.\n",
            concept_id="domain:business-rules",
        ),
        "knowledge/unresolved-questions.md": _concept(
            "Open Questions", "# Unresolved questions\n\n- What source files and contracts prove the intended dependencies?\n",
            concept_id="questions:application",
        ),
        "knowledge/domain/index.md": "# Glossary and domain concepts\n",
        "knowledge/decisions/index.md": "# Decisions\n",
        "knowledge/operations/index.md": "# Operations\n",
        "knowledge/compliance/index.md": "# Compliance\n",
        "manifest.yaml": _render_manifest(scope),
        "index.md": f"""---
okf_version: "{OKF_VERSION}"
---

# {project} knowledge repository

- [Manifest](./manifest.yaml) - application identity, governance, and profile.
- [Repository registry](./config/scope.json) - selected source repositories and snapshots.
- [Change history](./log.md) - durable knowledge changes.

## Application knowledge

- [Architecture](./knowledge/architecture/application.md) - components and integration context.
- [Domain concepts](./knowledge/domain/index.md) - glossary and domain terminology.
- [Business rules](./knowledge/business-rules/rules.md) - behavior and policy with evidence.
- [API catalog](./knowledge/api-contracts/api-catalog.json) - operation and ownership references.
- [Decisions](./knowledge/decisions/index.md) - architectural decisions.
- [Operations](./knowledge/operations/index.md) - application runbooks and monitoring.
- [Compliance](./knowledge/compliance/index.md) - approved obligations and controls.
- [Open questions](./knowledge/unresolved-questions.md) - unresolved claims and gaps.

## Graph and evidence

- [Nodes](./knowledge/graph/nodes.json) - typed entities.
- [Edges](./knowledge/graph/edges.json) - typed relationships.
- [Provenance](./knowledge/sources/provenance.json) - evidence records.
""",
        "log.md": f"""# Knowledge change log

## {datetime.now(timezone.utc).date().isoformat()}

- Initialized the knowledge repository scaffold for {app} / {project}.
""",
        "README.md": _concept("Bundle Guide", "# Application knowledge repository\n\nStart at [index.md](./index.md). Keep feature requirements and harness run state in their own workspaces.\n"),
    }.items():
        write_text(out / name, body, overwrite=False)
    write_text(out / "schema/ontology.json", (SKILL_ROOT / "assets/ontology.json").read_text(encoding="utf-8"), overwrite=False)
    write_text(out / "schema/graph.schema.json", (SKILL_ROOT / "assets/graph.schema.json").read_text(encoding="utf-8"), overwrite=False)
    (out / "diagrams").mkdir(exist_ok=True)
    (out / "reports").mkdir(exist_ok=True)
    print(f"Initialized (without overwriting existing artifacts): {out}")
    for repo in scope["repositories"]:
        print(f"Repository registered (no code read): {repo['id']} {repo['path']} @ {repo['commit']}")


def register_repo(args):
    out = output_root(args.output)
    scope_file = out / "config/scope.json"
    scope = read_json(scope_file)
    repo = repository_path(args.repo)
    if relative_or_parent(out, repo):
        if not getattr(args, "allow_output_overlap", False):
            raise ValueError("Knowledge output and source repository must be separate non-overlapping directories")
        if repo == out or repo not in out.parents:
            raise ValueError("Explicit output overlap is allowed only when output is isolated beneath a source repository")
    records = scope.get("repositories", [])
    approved = [repository_path(existing["path"], registered=True) for existing in records]
    if repo in approved:
        print(f"Already registered repository: {repo}")
        return
    if any(relative_or_parent(old, repo) for old in approved):
        raise ValueError("Registered repositories must be separate, non-overlapping directory trees")
    raw_id = getattr(args, "repo_id", None) or re.sub(r"[^a-zA-Z0-9._-]+", "-", repo.name).strip("-")
    repo_id = f"repo:{validate_slug(raw_id, 'repository id')}"
    if repo_id in {item.get("id") for item in records}:
        raise ValueError(f"Repository ID is already registered: {repo_id}; provide --repo-id")
    purpose = getattr(args, "repo_purpose", None) or "Application repository; purpose not yet confirmed"
    snap = repo_snapshot(repo)
    records.append({"id": repo_id, "path": str(repo), "purpose": purpose, **snap})
    scope["repositories"] = records
    write_json(scope_file, scope)
    if not _update_manifest_repositories(out, scope):
        print("WARNING: manifest.yaml has no generated repository section; update its repository list manually.")
    _record_change(out, f"Registered {repo_id} ({purpose}); snapshot {snap['commit']}.")
    print(f"Registered repo (source remains read-only): {repo_id} {repo} @ {snap['commit']}")


def get_data(out: Path):
    scope = read_json(out / "config/scope.json")
    ns = read_json(out / "knowledge/graph/nodes.json")["nodes"]
    es = read_json(out / "knowledge/graph/edges.json")["edges"]
    sources = read_json(out / "knowledge/sources/provenance.json")["sources"]
    return scope, ns, es, sources


def node(i, typ, name, source="src:demo", props=None):
    return {"id": i, "type": typ, "name": name, "sourceIds": [source], "verificationStatus": "SYNTHETIC", "properties": props or {}}


def edge(i, src, dest, typ, props=None):
    return {"id": i, "from": src, "to": dest, "type": typ, "sourceIds": ["src:demo"], "verificationStatus": "SYNTHETIC", "properties": props or {}}


def seed_demo(args):
    out = output_root(args.output)
    scope, current_nodes, current_edges, current_sources = get_data(out)
    if current_nodes or current_edges or current_sources:
        raise ValueError("Demo seed refused: graph or provenance already populated. Use a newly initialized output.")
    if scope.get("repositories"):
        raise ValueError("Demo seed refused: repository is registered. Use a separate demo output.")
    a = f"appcode:{scope['appCode'].lower()}"
    p = f"project:{scope['project']['id']}"
    nodes = [
        node(a, "AppCode", scope["appCode"]),
        node(p, "Project", scope["project"]["name"]),
        node("repo:demo-mutual-fund", "Repository", "Synthetic mutual-fund-services repository"),
        node("service:mutual-fund", "Service", "Mutual Fund Services"),
        node("code:get-account-list", "CodeSymbol", "getAccountList()", props={"filePath": "<synthetic>"}),
        node("api:get-account-list", "APIOperation", "getAccountList"),
        node("ext-service:ccp", "ExternalService", "CCP"),
        node("ext-service:switch", "ExternalService", "Switch Domain Service"),
        node("ext-service:rbis", "ExternalService", "RBIS"),
        node("ext-api:ccp-list", "ExternalAPIOperation", "CCP account list", props={"ownerAppCode": "UNKNOWN"}),
        node("ext-api:switch-eligibility", "ExternalAPIOperation", "Switch Domain eligibility", props={"ownerAppCode": "UNKNOWN"}),
        node("ext-api:rbis-restraint", "ExternalAPIOperation", "RBIS getAccountRestraint", props={"ownerAppCode": "UNKNOWN"}),
        node("invocation:ccp-list", "APIInvocation", "Mutual Fund -> CCP account retrieval"),
        node("invocation:switch-eligibility", "APIInvocation", "Mutual Fund -> Switch eligibility"),
        node("invocation:rbis-restraint", "APIInvocation", "Switch Domain -> RBIS restraint lookup (reported downstream)"),
        node("condition:sds-present", "Condition", "SDS accounts present"),
        node("rule:sds-eligibility", "BusinessRule", "Include SDS only when switch eligible"),
        node("rule:dda-fallback", "BusinessRule", "DDA-only fallback on ineligibility or error"),
        node("outcome:dda-only", "Outcome", "DDA only"),
        node("outcome:dda-sds", "Outcome", "DDA + SDS"),
        node("test:eligibility-error", "TestCase", "Eligibility error preserves DDA account list (candidate)"),
    ]
    edges = [
        edge("edge:01", a, p, "HAS_PROJECT"),
        edge("edge:02", p, "repo:demo-mutual-fund", "USES_REPOSITORY"),
        edge("edge:03", p, "service:mutual-fund", "CONTAINS_SERVICE"),
        edge("edge:04", "service:mutual-fund", "code:get-account-list", "DEFINES_SYMBOL"),
        edge("edge:05", "code:get-account-list", "repo:demo-mutual-fund", "DEFINED_IN"),
        edge("edge:06", "service:mutual-fund", "api:get-account-list", "EXPOSES_OPERATION"),
        edge("edge:07", "code:get-account-list", "invocation:ccp-list", "PERFORMS_INVOCATION"),
        edge("edge:08", "invocation:ccp-list", "ext-api:ccp-list", "TARGETS_OPERATION"),
        edge("edge:09", "ext-service:ccp", "ext-api:ccp-list", "EXPOSES_OPERATION"),
        edge("edge:10", "code:get-account-list", "invocation:switch-eligibility", "PERFORMS_INVOCATION"),
        edge("edge:11", "invocation:switch-eligibility", "ext-api:switch-eligibility", "TARGETS_OPERATION"),
        edge("edge:12", "ext-service:switch", "ext-api:switch-eligibility", "EXPOSES_OPERATION"),
        edge("edge:13", "invocation:switch-eligibility", "condition:sds-present", "EXECUTES_WHEN"),
        edge("edge:14", "invocation:switch-eligibility", "rule:sds-eligibility", "SUPPORTS_RULE"),
        edge("edge:15", "ext-service:switch", "invocation:rbis-restraint", "PERFORMS_INVOCATION", props={"evidenceScope": "reported-downstream-no-repo"}),
        edge("edge:16", "invocation:rbis-restraint", "ext-api:rbis-restraint", "TARGETS_OPERATION"),
        edge("edge:17", "ext-service:rbis", "ext-api:rbis-restraint", "EXPOSES_OPERATION"),
        edge("edge:18", "invocation:rbis-restraint", "rule:sds-eligibility", "SUPPORTS_RULE"),
        edge("edge:19", "rule:sds-eligibility", "outcome:dda-sds", "PRODUCES_OUTCOME", props={"when": "allowed"}),
        edge("edge:20", "rule:sds-eligibility", "outcome:dda-only", "PRODUCES_OUTCOME", props={"when": "not-allowed"}),
        edge("edge:21", "rule:dda-fallback", "outcome:dda-only", "PRODUCES_OUTCOME", props={"when": "error"}),
        edge("edge:22", "rule:dda-fallback", "test:eligibility-error", "VERIFIED_BY", props={"note": "candidate test concept, not executed"}),
    ]
    write_json(out / "knowledge/graph/nodes.json", {"schemaVersion": SCHEMA_VERSION, "nodes": nodes})
    write_json(out / "knowledge/graph/edges.json", {"schemaVersion": SCHEMA_VERSION, "edges": edges})
    write_json(out / "knowledge/sources/provenance.json", {"schemaVersion": SCHEMA_VERSION, "sources": [{"id": "src:demo", "type": "SYNTHETIC_FIXTURE", "label": "Synthetic mutual fund flow for POC", "location": "seed-demo fixture", "repoId": None, "commit": None, "filePath": None, "lineStart": None, "lineEnd": None, "notes": "Not verified RBC repository behavior; no live data"}]})
    write_json(out / "knowledge/api-contracts/api-catalog.json", {"schemaVersion": SCHEMA_VERSION, "operations": [
        {"id": "api:get-account-list", "name": "getAccountList", "ownership": "SCOPED_DEMO_PROJECT"},
        {"id": "ext-api:ccp-list", "name": "CCP account list", "ownership": "UNRESOLVED_EXTERNAL"},
        {"id": "ext-api:switch-eligibility", "name": "Switch Domain eligibility", "ownership": "UNRESOLVED_EXTERNAL"},
        {"id": "ext-api:rbis-restraint", "name": "RBIS getAccountRestraint", "ownership": "UNRESOLVED_EXTERNAL"},
    ]})
    write_text(out / "knowledge/architecture/application.md", _concept("Application Architecture", """# Architecture — SYNTHETIC DEMO

`getAccountList` calls CCP to retrieve accounts. Conditional on SDS accounts existing, Mutual Fund Services calls Switch Domain eligibility. Switch Domain (not Mutual Fund Services) may call RBIS `getAccountRestraint`. This downstream call is demo-only, not source-verified.

No real application code, configuration, or contract was indexed.\n""", concept_id="architecture:application"))
    write_text(out / "knowledge/business-rules/rules.md", _concept("Business Rules", """# Business rules — SYNTHETIC DEMO

- **BR-SDS:** When SDS accounts exist, check switch eligibility. In the illustrative scenario, `ALL` and `Mutual Fund` allow SDS inclusion; other values do not. These strings have **not** been verified against any real contract.
- **BR-FALLBACK:** On eligibility error or ineligibility, return DDA-only account list.
- **No SDS:** Do not make the eligibility call; return DDA-only list.

Do not use this demonstration as a live authorization or eligibility source of truth.\n""", concept_id="domain:business-rules"))
    write_text(out / "knowledge/unresolved-questions.md", _concept("Open Questions", """# Unresolved questions

- Which Git repository and commit implement the real flow?
- Does eligibility apply per SDS account or to the entire SDS collection?
- Does Switch Domain or Mutual Fund Services interpret the response values?
- Where are timeouts and upstream errors handled?
- What approved contract proves allowed values and external app-code ownership?
""", concept_id="questions:application"))
    print(f"Seeded synthetic demo: {len(nodes)} nodes / {len(edges)} edges. No real repository was scanned.")


def _validate_test_claims(edges, sources, errors):
    source_map = {source.get("id"): source for source in sources if isinstance(source, dict)}
    execution_statuses = {"NOT_RUN", "PASSED", "FAILED", "SKIPPED"}
    for edge in edges:
        if not isinstance(edge, dict) or edge.get("type") != "VERIFIED_BY":
            continue
        edge_id = edge.get("id")
        properties = edge.get("properties", {})
        if not isinstance(properties, dict):
            continue
        status = properties.get("executionStatus")
        if status is not None and (not isinstance(status, str) or status not in execution_statuses):
            errors.append(f"invalid test executionStatus on edge {edge_id}: {status}")
            continue
        if properties.get("passed") is True and status != "PASSED":
            errors.append(f"test pass claim on edge {edge_id} needs executionStatus PASSED")
        if status != "PASSED":
            continue
        source_ids = edge.get("sourceIds")
        evidence = [
            source_map.get(source_id)
            for source_id in source_ids if isinstance(source_id, str)
        ] if isinstance(source_ids, list) else []
        valid_execution = any(
            source
            and source.get("type") == "TEST_EXECUTION"
            and isinstance(source.get("runId"), str) and source["runId"].strip()
            and isinstance(source.get("command"), str) and source["command"].strip()
            and isinstance(source.get("commit"), str) and source["commit"].strip()
            and type(source.get("testCount")) is int and source["testCount"] > 0
            and type(source.get("exitCode")) is int and source["exitCode"] == 0
            for source in evidence
        )
        if not valid_execution:
            errors.append(
                f"test pass claim on edge {edge_id} needs cited TEST_EXECUTION evidence "
                "with runId, command, commit, positive testCount, and exitCode 0"
            )


def _validate_service_identities(nodes, errors):
    identities = {}
    for node in nodes:
        if not isinstance(node, dict) or node.get("type") not in {"Service", "ExternalService"}:
            continue
        properties = node.get("properties", {})
        if not isinstance(properties, dict):
            continue
        identity = properties.get("serviceIdentity")
        if identity is None:
            continue
        if not isinstance(identity, str) or not identity.strip():
            errors.append(f"invalid serviceIdentity on node {node.get('id')}")
            continue
        key = identity.strip().casefold()
        if key in identities:
            errors.append(
                f"duplicate service identity {identity!r}: {identities[key]} and {node.get('id')}"
            )
        else:
            identities[key] = node.get("id")


def validate(args):
    out = output_root(args.output)
    ontology = read_json(out / "schema/ontology.json")
    scope, nodes, edges, sources = get_data(out)
    errors = []
    warnings = []
    coverage_state = "not_indexed"
    if scope.get("schemaVersion") != SCHEMA_VERSION:
        errors.append("scope schemaVersion not supported")
    project = scope.get("project")
    if (not scope.get("appCode") or not isinstance(project, dict) or not project.get("id")
            or ("appId" in scope and not scope["appId"])):
        errors.append("scope missing application or project identity")
    repos = scope.get("repositories")
    if not isinstance(repos, list):
        errors.append("scope missing repositories[]")
        repos = []
    repo_ids = [repo.get("id") for repo in repos]
    if len(repo_ids) != len(set(repo_ids)):
        errors.append("scope contains duplicate repository IDs")
    repo_paths = []
    for repo in repos:
        try:
            resolved_repo = repository_path(repo.get("path"), registered=True)
        except (ValueError, OSError) as exc:
            errors.append(f"registered repository {repo.get('id')} missing or invalid: {exc}")
            continue
        if relative_or_parent(out, resolved_repo):
            if not getattr(args, "allow_output_overlap", False):
                errors.append("output and registered repository must not overlap")
            elif resolved_repo == out or resolved_repo not in out.parents:
                errors.append("approved output overlap must be isolated beneath a registered repository")
        for previous in repo_paths:
            if relative_or_parent(previous, resolved_repo):
                errors.append("registered repositories must be separate, non-overlapping directory trees")
                break
        repo_paths.append(resolved_repo)
    inventory_path = out / "reports/repo-inventory.json"
    coverage_path = out / "reports/extraction-coverage.json"
    if repos:
        if not inventory_path.exists():
            errors.append("repository graph has no repository inventory; run inventory before validation")
        elif not coverage_path.exists():
            errors.append("repository graph has no extraction coverage report; run the coverage command")
        else:
            coverage = read_json(coverage_path)
            inventory = read_json(inventory_path)
            manifest_path = out / "reports/extraction-coverage-manifest.json"
            if not manifest_path.exists():
                errors.append("repository graph has no extraction coverage manifest")
            manifest = read_json(manifest_path) if manifest_path.exists() else None
            if (
                not isinstance(coverage, dict)
                or not isinstance(inventory, dict)
                or not isinstance(manifest, dict)
            ):
                errors.append("coverage report, manifest, and inventory must be JSON objects")
            else:
                source_paths = _source_paths(sources)
                current = _evaluate_coverage(
                    inventory,
                    manifest,
                    source_paths,
                    coverage.get("minimumCoverage", 1.0),
                )
                current_repos = {repo.get("id"): repo for repo in repos}
                inventory_repos = {
                    item.get("repositoryId"): item
                    for item in inventory.get("repositories", [])
                    if isinstance(item, dict)
                }
                for repo_id, repo in current_repos.items():
                    if repo_id not in inventory_repos:
                        errors.append(f"inventory is missing registered repository: {repo_id}")
                    elif inventory_repos[repo_id].get("commit") != repo_snapshot(Path(repo["path"]))["commit"]:
                        errors.append(f"registered repository changed since inventory: {repo_id}; rerun inventory and coverage")
                if not current["passed"]:
                    errors.append("extraction coverage gate did not pass: " + "; ".join(current["errors"]))
                for key in (
                    "repositoryCount", "repositoryCommits", "inventoryFileCount",
                    "accountedFileCount", "inScopeFileCount", "inspectedFileCount",
                    "excludedFileCount", "deferredFileCount", "unaccountedFileCount",
                    "notIndexedFileCount", "staleFileCount", "restrictedFileCount",
                    "inspectionCoverage", "coverageState", "coverageByCategory",
                    "minimumCoverage", "inventoryTruncated", "passed",
                ):
                    if coverage.get(key) != current.get(key):
                        errors.append("extraction coverage report is stale or inconsistent; rerun coverage")
                        break
                coverage_state = current["coverageState"]
    kinds = set(ontology["nodeTypes"])
    constraints = ontology["edgeTypes"]
    ids = set(); sourceids = set(); edgeids = set()
    for src in sources:
        s_id = src.get("id")
        if not s_id or s_id in sourceids:
            errors.append(f"duplicate/missing source ID: {s_id}")
        sourceids.add(s_id)
    source_map = {s.get("id"): s for s in sources}
    repository_map = [repo for repo in repos if isinstance(repo, dict)]
    for n in nodes:
        i = n.get("id")
        if not i or i in ids:
            errors.append(f"duplicate/missing node ID: {i}")
        ids.add(i)
        if n.get("type") not in kinds:
            errors.append(f"invalid node type: {i} -> {n.get('type')}")
        if not n.get("name") or not isinstance(n.get("properties", {}), dict):
            errors.append(f"node missing name or properties object: {i}")
        _check_evidence(n, source_map, f"node {i}", errors, repository_map)
    nmap = {n.get("id"): n for n in nodes}
    for e in edges:
        i = e.get("id")
        if not i or i in edgeids:
            errors.append(f"duplicate/missing edge ID: {i}")
        edgeids.add(i)
        a, b = e.get("from"), e.get("to")
        if a not in nmap or b not in nmap:
            errors.append(f"dangling relationship {i}: {a} -> {b}")
        relation = e.get("type")
        if relation not in constraints:
            errors.append(f"invalid edge type: {i} -> {relation}")
        elif a in nmap and b in nmap:
            rule = constraints[relation]
            if nmap[a].get("type") not in rule["from"] or nmap[b].get("type") not in rule["to"]:
                errors.append(f"illegal edge endpoints: {i} ({nmap[a].get('type')} --{relation}--> {nmap[b].get('type')})")
        if not isinstance(e.get("properties", {}), dict):
            errors.append(f"edge properties not object: {i}")
        _check_evidence(e, source_map, f"edge {i}", errors, repository_map)
    _validate_conflict_groups(nodes + edges, errors)
    _validate_test_claims(edges, sources, errors)
    _validate_service_identities(nodes, errors)
    for edge in edges:
        if not isinstance(edge, dict) or edge.get("verificationStatus") not in {"SOURCE_VERIFIED", "APPROVED"}:
            continue
        for endpoint in (edge.get("from"), edge.get("to")):
            endpoint_node = nmap.get(endpoint)
            if endpoint_node and endpoint_node.get("verificationStatus") == "UNRESOLVED":
                errors.append(
                    f"verified edge {edge.get('id')} points to unresolved node {endpoint}"
                )
    if not nodes and not edges:
        warnings.append("knowledge graph is empty; this does not confirm absence of application behavior")
    if not errors:
        try:
            index = build_identity_index(out, nodes)
            write_json(out / INDEX_PATH, index, newline="\n")
        except (ValueError, OSError) as exc:
            errors.append(f"identity index: {exc}")
    unknowns = []
    for item in nodes + edges:
        if not isinstance(item, dict) or item.get("verificationStatus") != "UNRESOLVED":
            continue
        properties = item.get("properties")
        properties = properties if isinstance(properties, dict) else {}
        source_ids = item.get("sourceIds")
        source_ids = source_ids if isinstance(source_ids, list) else []
        unknowns.append({
            "id": item.get("id"),
            "type": item.get("type"),
            "description": (
                properties.get("unknownReason")
                or properties.get("note")
                or "The recorded claim remains unresolved."
            ),
            "evidenceIds": sorted(source_id for source_id in source_ids if isinstance(source_id, str)),
        })
    unknowns.sort(key=lambda item: str(item["id"]))
    result = {
        "valid": not errors,
        "nodeCount": len(nodes),
        "edgeCount": len(edges),
        "sourceCount": len(sources),
        "coverageState": coverage_state,
        "confirmedAbsence": False,
        "unknowns": unknowns,
        "errors": errors,
        "warnings": warnings,
        "findings": _structured_findings(errors, nodes + edges, sources),
        "warningFindings": [
            {
                **finding,
                "severity": "WARNING",
                "ruleId": "KGE_COVERAGE",
                "remediation": "Inspect the declared scope and evidence; an empty graph is not proof of absence.",
            }
            for finding in _structured_findings(warnings, nodes + edges, sources)
        ],
        "checkedAt": now(),
    }
    write_json(out / "reports/validation.json", result)
    print(json.dumps(result, indent=2))
    return 0 if not errors else 1


def _canonical_graph(scope, nodes, edges, sources, ontology):
    nodes = sorted(nodes, key=lambda item: item["id"])
    edges = sorted(edges, key=lambda item: item["id"])
    nodes = [{**item, "sourceIds": sorted(item["sourceIds"])} for item in nodes]
    edges = [{**item, "sourceIds": sorted(item["sourceIds"])} for item in edges]
    stable_sources = []
    for source in sorted(sources, key=lambda item: item["id"]):
        record = {
            key: source[key]
            for key in (
                "id", "type", "label", "repoId", "commit", "filePath",
                "lineStart", "lineEnd", "notes", "approvalReference",
            )
            if key in source
        }
        location = source.get("location")
        if (
            isinstance(location, str)
            and not Path(location).is_absolute()
            and not PureWindowsPath(location).is_absolute()
            and not PureWindowsPath(location).drive
        ):
            record["location"] = location
        stable_sources.append(record)
    repositories = sorted(
        (
            {"id": item["id"], "commit": item.get("commit")}
            for item in scope.get("repositories", [])
        ),
        key=lambda item: item["id"],
    )
    canonical = {
        "schemaVersion": SCHEMA_VERSION,
        "ontologyVersion": ontology["schemaVersion"],
        "scope": {
            "appId": scope.get("appId", scope["appCode"]),
            "appCode": scope["appCode"],
            "project": scope["project"],
            "repositories": repositories,
        },
        "nodes": nodes,
        "edges": edges,
        "sources": stable_sources,
    }
    revision = hashlib.sha256(
        json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return canonical, revision


def compile_graph(args):
    out = output_root(args.output)
    validation_args = argparse.Namespace(
        output=str(out),
        allow_output_overlap=getattr(args, "allow_output_overlap", False),
    )
    if validate(validation_args) != 0:
        raise ValueError("Compilation refused because graph validation failed")
    scope, nodes, edges, sources = get_data(out)
    ontology = read_json(out / "schema/ontology.json")
    canonical, revision = _canonical_graph(scope, nodes, edges, sources, ontology)
    nodes = canonical["nodes"]
    edges = canonical["edges"]
    stable_sources = canonical["sources"]
    outgoing = {item["id"]: [] for item in nodes}
    incoming = {item["id"]: [] for item in nodes}
    source_index = {item["id"]: {"nodes": [], "edges": []} for item in stable_sources}
    for item in edges:
        outgoing[item["from"]].append(item["id"])
        incoming[item["to"]].append(item["id"])
        for source_id in item.get("sourceIds", []):
            source_index[source_id]["edges"].append(item["id"])
    for item in nodes:
        for source_id in item.get("sourceIds", []):
            source_index[source_id]["nodes"].append(item["id"])
    for adjacency in (outgoing, incoming):
        for edge_ids in adjacency.values():
            edge_ids.sort()
    for references in source_index.values():
        references["nodes"].sort()
        references["edges"].sort()
    compiled = {
        **canonical,
        "knowledgeRevision": revision,
        "adjacency": {"outgoing": outgoing, "incoming": incoming},
        "sourceIndex": source_index,
    }
    _atomic_json(out / COMPILED_PATH, compiled)
    print(f"Compiled graph: {out / COMPILED_PATH} ({len(nodes)} nodes / {len(edges)} edges)")
    return 0


def _check_evidence(item, source_map, label, errors, repositories):
    sids = item.get("sourceIds")
    if not isinstance(sids, list) or not sids:
        errors.append(f"{label}: missing sourceIds[]")
        return
    for sid in sids:
        if sid not in source_map:
            errors.append(f"{label}: unknown source {sid}")
    st = item.get("verificationStatus")
    if st not in STATUSES:
        errors.append(f"{label}: invalid verification status {st}")
    if st == "SOURCE_VERIFIED":
        ok = any(_verified_source(source_map.get(sid, {}), repositories) for sid in sids)
        if not ok:
            errors.append(f"{label}: SOURCE_VERIFIED requires pinned source-code location or approved contract evidence")
    if st == "APPROVED":
        if not any(
            isinstance(source_map.get(sid, {}).get("approvalReference"), str)
            and source_map[sid]["approvalReference"].strip()
            for sid in sids if sid in source_map
        ):
            errors.append(f"{label}: APPROVED requires an approvalReference")


def _verified_source(s, repositories):
    if s.get("type") == "APPROVED_CONTRACT" and isinstance(s.get("approvalReference"), str) and s["approvalReference"].strip():
        return True
    if s.get("type") != "SOURCE_CODE":
        return False
    repo_id = s.get("repoId")
    repo = next((item for item in repositories if item.get("id") == repo_id), None)
    relative_path = s.get("filePath")
    line_start = s.get("lineStart")
    line_end = s.get("lineEnd", line_start)
    if (
        repo is None
        or not isinstance(relative_path, str)
        or not relative_path
        or "\\" in relative_path
        or relative_path.startswith("/")
        or re.match(r"^[A-Za-z]:", relative_path)
        or any(part in ("", ".", "..") for part in relative_path.split("/"))
        or not isinstance(line_start, int)
        or isinstance(line_start, bool)
        or line_start < 1
        or not isinstance(line_end, int)
        or isinstance(line_end, bool)
        or line_end < line_start
        or not s.get("commit")
        or s["commit"] == "UNVERSIONED"
        or repo.get("commit") != s.get("commit")
        or repo.get("dirtyWorkingTree") is not False
    ):
        return False
    try:
        root = repository_path(repo.get("path"), registered=True)
        snapshot = repo_snapshot(root)
        if snapshot.get("commit") != s["commit"] or snapshot.get("dirtyWorkingTree") is not False:
            return False
        source_path = root
        for part in relative_path.split("/"):
            source_path = source_path / part
            if _is_reparse_point(source_path):
                return False
        resolved_source = source_path.resolve(strict=True)
        if root not in resolved_source.parents or not resolved_source.is_file():
            return False
        tracked = subprocess.run(
            [
                "git", "--literal-pathspecs", "-C", str(root), "ls-files",
                "--error-unmatch", "--", relative_path,
            ],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if tracked.returncode != 0:
            return False
        with resolved_source.open("rb") as handle:
            line_count = sum(1 for _ in handle)
        return line_end <= line_count
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False


def _validate_conflict_groups(records, errors):
    groups = {}
    allowed_statuses = {"REPORTED", "INFERRED", "UNRESOLVED"}
    for item in records:
        properties = item.get("properties", {})
        if not isinstance(properties, dict):
            continue
        group = properties.get("conflictGroup")
        if group is None:
            continue
        label = item.get("id", "<unknown>")
        if not isinstance(group, str) or not re.fullmatch(r"conflict:[A-Za-z0-9][A-Za-z0-9._:-]*", group):
            errors.append(f"{label}: conflictGroup must be a namespaced conflict ID")
            continue
        if item.get("verificationStatus") not in allowed_statuses:
            errors.append(f"{label}: conflicting assertions cannot be SOURCE_VERIFIED or APPROVED")
        groups.setdefault(group, []).append(item)
    for group, items in groups.items():
        sources = {
            source_id
            for item in items
            for source_id in (item.get("sourceIds") if isinstance(item.get("sourceIds"), list) else [])
            if isinstance(source_id, str)
        }
        if len(items) < 2 or len(sources) < 2:
            errors.append(f"{group}: conflict group requires at least two assertions and two evidence sources")


def get_concept(nodes, concept_id):
    nmap = {n["id"]: n for n in nodes}
    if concept_id not in nmap:
        raise ValueError(f"Unknown node {concept_id}; see knowledge/graph/nodes.json")
    return nmap[concept_id]


def find_concepts(nodes, text, node_type=None, limit=50):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Search text must be nonempty")
    if limit < 1:
        raise ValueError("Search limit must be positive")
    needle = text.casefold()
    matches = sorted(
        (
            item for item in nodes
            if (node_type is None or item.get("type") == node_type)
            and (needle in item.get("id", "").casefold() or needle in item.get("name", "").casefold())
        ),
        key=lambda item: item["id"],
    )
    return {"matches": matches[:limit], "truncated": len(matches) > limit}


def get_neighbors(nodes, edges, root, direction="out", relation=None):
    get_concept(nodes, root)
    if direction not in ("out", "in", "both"):
        raise ValueError("direction must be out, in, or both")
    node_map = {item["id"]: item for item in nodes}
    neighbors = set()
    selected_edges = []
    for item in sorted(edges, key=lambda edge: edge["id"]):
        if relation and item["type"] != relation:
            continue
        if item["from"] == root and direction in ("out", "both"):
            neighbors.add(item["to"])
            selected_edges.append(item)
        elif item["to"] == root and direction in ("in", "both"):
            neighbors.add(item["from"])
            selected_edges.append(item)
    return {
        "root": root,
        "direction": direction,
        "nodes": [node_map[item] for item in sorted(neighbors)],
        "edges": selected_edges,
    }


def _traverse(nodes, edges, root, depth, direction, relation=None):
    get_concept(nodes, root)
    if direction not in ("out", "in", "both"):
        raise ValueError("direction must be out, in, or both")
    node_map = {item["id"]: item for item in nodes}
    max_depth = max(0, min(depth, 8))
    visited_order = [root]
    visited = {root}
    queue = deque([(root, 0)])
    selected = []
    seen_edges = set()
    ordered_edges = sorted(edges, key=lambda item: item["id"])
    while queue:
        current, current_depth = queue.popleft()
        if current_depth >= max_depth:
            continue
        for item in ordered_edges:
            if relation and item["type"] != relation:
                continue
            neighbor = None
            if item["from"] == current and direction in ("out", "both"):
                neighbor = item["to"]
            elif item["to"] == current and direction in ("in", "both"):
                neighbor = item["from"]
            if neighbor is None:
                continue
            if item["id"] not in seen_edges:
                selected.append(item)
                seen_edges.add(item["id"])
            if neighbor not in visited:
                visited.add(neighbor)
                visited_order.append(neighbor)
                queue.append((neighbor, current_depth + 1))
    return [node_map[item] for item in visited_order], selected


def traverse(nodes, edges, root, depth=2, direction="out", relation=None, max_nodes=500, max_edges=2000):
    if max_nodes < 1 or max_edges < 0:
        raise ValueError("max_nodes must be positive and max_edges non-negative")
    visited, selected = _traverse(nodes, edges, root, depth, direction, relation)
    truncation_reasons = []
    if len(visited) > max_nodes:
        truncation_reasons.append("max_nodes")
    bounded_nodes = visited[:max_nodes]
    bounded_ids = {item["id"] for item in bounded_nodes}
    eligible_edges = [
        item for item in selected
        if item["from"] in bounded_ids and item["to"] in bounded_ids
    ]
    if len(eligible_edges) > max_edges or len(eligible_edges) < len(selected):
        truncation_reasons.append("max_edges")
    bounded_edges = eligible_edges[:max_edges]
    return {
        "root": root,
        "direction": direction,
        "depth": max(0, min(depth, 8)),
        "nodes": bounded_nodes,
        "edges": bounded_edges,
        "unresolved": sorted(
            item["id"] for item in bounded_nodes
            if item.get("verificationStatus") == "UNRESOLVED"
        ),
        "truncated": bool(truncation_reasons),
        "truncationReasons": sorted(set(truncation_reasons)),
    }


def find_paths(nodes, edges, start, target, max_depth=6, direction="out", relation=None, max_paths=20):
    get_concept(nodes, start)
    get_concept(nodes, target)
    if direction not in ("out", "in", "both"):
        raise ValueError("direction must be out, in, or both")
    if max_paths < 1 or max_paths > 100:
        raise ValueError("max_paths must be between 1 and 100")
    depth_limit = max(0, min(max_depth, 8))
    adjacency = {}
    for item in sorted(edges, key=lambda edge: edge["id"]):
        if relation and item["type"] != relation:
            continue
        if direction in ("out", "both"):
            adjacency.setdefault(item["from"], []).append((item["to"], item, "forward"))
        if direction in ("in", "both"):
            adjacency.setdefault(item["to"], []).append((item["from"], item, "reverse"))
    paths = []
    truncated = False
    expansions = 0

    def visit(current, path_nodes, path_edges):
        nonlocal truncated, expansions
        if current == target:
            paths.append({"nodes": list(path_nodes), "steps": list(path_edges)})
            if len(paths) > max_paths:
                truncated = True
                paths.pop()
            return
        if len(path_edges) >= depth_limit or len(paths) > max_paths:
            return
        for neighbor, item, orientation in adjacency.get(current, []):
            expansions += 1
            if expansions > 10000:
                truncated = True
                return
            if neighbor in path_nodes:
                continue
            visit(
                neighbor,
                path_nodes + [neighbor],
                path_edges + [{"edge": item, "traversedAs": orientation}],
            )
            if len(paths) > max_paths or expansions > 10000:
                return

    visit(start, [start], [])
    return {
        "start": start,
        "target": target,
        "direction": direction,
        "maxDepth": depth_limit,
        "paths": paths,
        "truncated": truncated,
    }


def query(args):
    out = output_root(args.output)
    scope, nodes, edges, sources = get_data(out)
    result = traverse(
        nodes,
        edges,
        args.node,
        args.depth,
        args.direction,
        args.relation,
        getattr(args, "max_nodes", 500),
        getattr(args, "max_edges", 2000),
    )
    used_sources = {
        sid
        for item in result["nodes"] + result["edges"]
        for sid in item.get("sourceIds", [])
    }
    result["sources"] = sorted(
        (source for source in sources if source["id"] in used_sources),
        key=lambda source: source["id"],
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))


def find(args):
    _, nodes, _, _ = get_data(output_root(args.output))
    print(json.dumps(
        {"query": args.text, **find_concepts(nodes, args.text, args.type, args.limit)},
        indent=2,
        ensure_ascii=False,
    ))


def neighbors(args):
    _, nodes, edges, _ = get_data(output_root(args.output))
    print(json.dumps(
        get_neighbors(nodes, edges, args.node, args.direction, args.relation),
        indent=2,
        ensure_ascii=False,
    ))


def paths(args):
    _, nodes, edges, _ = get_data(output_root(args.output))
    print(json.dumps(
        find_paths(
            nodes, edges, args.start, args.target, args.max_depth,
            args.direction, args.relation, args.max_paths,
        ),
        indent=2,
        ensure_ascii=False,
    ))


def _context_bundle(scope, nodes, edges, sources, args):
    if args.max_nodes < 1 or args.max_edges < 0 or args.max_chars < 256:
        raise ValueError("--max-nodes must be positive, --max-edges non-negative, and --max-chars at least 256")
    traversed_nodes, traversed_edges = _traverse(
        nodes, edges, args.node, args.depth, args.direction, args.relation
    )
    truncated_reasons = []
    if len(traversed_nodes) > args.max_nodes:
        truncated_reasons.append("max_nodes")
    selected_nodes = traversed_nodes[:args.max_nodes]
    selected_ids = {item["id"] for item in selected_nodes}
    eligible_edges = [
        item for item in traversed_edges
        if item["from"] in selected_ids and item["to"] in selected_ids
    ]
    if len(eligible_edges) > args.max_edges or len(eligible_edges) < len(traversed_edges):
        truncated_reasons.append("max_edges_or_node_cap")
    selected_edges = eligible_edges[:args.max_edges]
    source_map = {item["id"]: item for item in sources}

    def make_bundle():
        used_source_ids = {
            sid
            for item in selected_nodes + selected_edges
            for sid in item.get("sourceIds", [])
        }
        missing = used_source_ids - source_map.keys()
        if missing:
            raise ValueError(f"Context has missing provenance sources: {', '.join(sorted(missing))}")
        return {
            "contractVersion": "1.0",
            "scope": {
                "appCode": scope["appCode"],
                "project": scope["project"],
                "repositories": [
                    {
                        "id": repo["id"],
                        "purpose": repo.get("purpose", "Purpose not documented"),
                        "commit": repo.get("commit"),
                    }
                    for repo in scope.get("repositories", [])
                ],
            },
            "root": args.node,
            "traversal": {
                "direction": args.direction,
                "depth": max(0, min(args.depth, 8)),
                "relation": args.relation,
            },
            "nodes": selected_nodes,
            "edges": selected_edges,
            "sources": [source_map[sid] for sid in sorted(used_source_ids)],
            "truncated": bool(truncated_reasons),
            "truncationReasons": sorted(set(truncated_reasons)),
        }

    while True:
        result = make_bundle()
        result["budget"] = {
            "maxChars": args.max_chars,
            "serializedChars": 0,
            "maxNodes": args.max_nodes,
            "maxEdges": args.max_edges,
        }
        encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
        if len(encoded) > args.max_chars:
            if len(selected_nodes) == 1:
                raise ValueError(
                    "Root node and its provenance exceed --max-chars; increase the limit rather than dropping evidence"
                )
            removed = selected_nodes.pop()
            selected_ids.remove(removed["id"])
            selected_edges = [
                item for item in selected_edges
                if item["from"] in selected_ids and item["to"] in selected_ids
            ]
            truncated_reasons.append("max_chars")
            continue
        result["truncated"] = bool(truncated_reasons)
        result["truncationReasons"] = sorted(set(truncated_reasons))
        serialized_chars = len(encoded)
        while True:
            result["budget"]["serializedChars"] = serialized_chars
            encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
            if len(encoded) == serialized_chars and len(encoded) <= args.max_chars:
                return result, len(encoded)
            if len(encoded) > args.max_chars:
                break
            serialized_chars = len(encoded)
        if len(selected_nodes) == 1:
            raise ValueError("Context metadata exceeds --max-chars; increase the limit")
        removed = selected_nodes.pop()
        selected_ids.remove(removed["id"])
        selected_edges = [
            item for item in selected_edges
            if item["from"] in selected_ids and item["to"] in selected_ids
        ]
        truncated_reasons.append("max_chars")


def context(args):
    out = output_root(args.output)
    scope, nodes, edges, sources = get_data(out)
    bundle, char_count = _context_bundle(scope, nodes, edges, sources, args)
    bundle["budget"] = {
        "maxChars": args.max_chars,
        "serializedChars": char_count,
        "maxNodes": args.max_nodes,
        "maxEdges": args.max_edges,
    }
    encoded = json.dumps(bundle, ensure_ascii=False, separators=(",", ":"))
    if len(encoded) > args.max_chars:
        raise ValueError("Context metadata exceeds --max-chars; increase the limit")
    print(encoded)


def _repository_commits(inventory):
    repositories = inventory.get("repositories")
    if isinstance(repositories, list):
        return {
            item.get("repositoryId"): item.get("commit")
            for item in repositories
            if isinstance(item, dict) and item.get("repositoryId")
        }
    repository_id = inventory.get("repositoryId")
    if repository_id:
        return {repository_id: inventory.get("repositoryCommit")}
    return {}


def _coverage_key(item, default_repo_id):
    if isinstance(item, dict):
        return item.get("repositoryId"), item.get("path")
    if isinstance(item, str) and default_repo_id:
        return default_repo_id, item
    return None, None


def _coverage_category(path):
    normalized = path.casefold().replace("\\", "/")
    parts = normalized.split("/")
    name = parts[-1]
    if any(part in ("test", "tests", "__tests__") for part in parts) or name.startswith("test_") or name.endswith(("_test.py", "test.java", "spec.ts", "spec.js")):
        return "tests"
    suffix = Path(name).suffix
    if suffix in {".java", ".ts", ".tsx", ".js", ".jsx", ".py", ".cs", ".go", ".rs", ".kt", ".scala"}:
        return "code"
    if suffix in {".xml", ".json", ".yml", ".yaml", ".properties", ".toml", ".ini", ".gradle"}:
        return "configuration"
    if suffix in {".md", ".rst", ".adoc", ".txt"}:
        return "documentation"
    return "other"


def _structured_findings(messages, entities=(), sources=()):
    findings = []
    for index, message in enumerate(messages, 1):
        matched_records = [
            item for item in entities
            if isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"] in message
        ]
        matched_entities = sorted(
            item["id"] for item in matched_records
        )
        evidence_ids = {
            source_id
            for item in matched_records
            for source_id in (item.get("sourceIds") if isinstance(item.get("sourceIds"), list) else [])
            if isinstance(source_id, str)
        }
        evidence_ids.update(
            item["id"] for item in sources
            if isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"] in message
        )
        findings.append({
            "id": f"finding:{index:04d}",
            "severity": "ERROR",
            "ruleId": "KGE_VALIDATION",
            "message": message,
            "entityIds": matched_entities,
            "evidenceIds": sorted(evidence_ids),
            "remediation": "Resolve the reported validation issue and rerun the gate.",
        })
    return findings


def _evaluate_coverage(inventory, manifest, source_paths, minimum_coverage):
    errors = []
    if not 0 <= minimum_coverage <= 1:
        raise ValueError("--minimum-coverage must be between 0 and 1")
    inventory_paths = inventory.get("filePaths", [])
    entries = manifest.get("files", [])
    if not isinstance(inventory_paths, list):
        raise ValueError("repository inventory filePaths must be an array")
    if not isinstance(entries, list):
        raise ValueError("coverage manifest files must be an array")
    repository_commits = _repository_commits(inventory)
    default_repo_id = next(iter(repository_commits)) if len(repository_commits) == 1 else None
    expected = set()
    categories = {}
    for item in inventory_paths:
        repo_id, path = _coverage_key(item, default_repo_id)
        if not isinstance(repo_id, str) or not isinstance(path, str):
            errors.append("inventory file paths must include repositoryId and relative path")
            continue
        normalized_path = path.replace("\\", "/").removeprefix("./")
        key = (repo_id, normalized_path)
        expected.add(key)
        categories[key] = _coverage_category(normalized_path)
    seen = set()
    status_by_path = {}
    category_by_path = dict(categories)
    allowed_statuses = {
        "inspected", "inspected_no_findings", "excluded", "deferred",
        "not_indexed", "stale", "restricted",
    }
    valid_categories = {"code", "tests", "configuration", "documentation", "other"}
    stale_repository_map = manifest.get("repositoryCommits") != repository_commits
    if stale_repository_map:
        errors.append("coverage manifest repository commits do not match repository inventory")
    for entry in entries:
        if not isinstance(entry, dict):
            errors.append("coverage manifest entries must be objects")
            continue
        repo_id, path = _coverage_key(entry, default_repo_id)
        key = (repo_id, path.replace("\\", "/").removeprefix("./")) if isinstance(path, str) else (repo_id, path)
        status = entry.get("status")
        if key not in expected:
            errors.append(f"coverage manifest contains unknown inventory path: {repo_id}::{path}")
            continue
        if key in seen:
            errors.append(f"coverage manifest repeats path: {repo_id}::{path}")
            continue
        seen.add(key)
        if not isinstance(status, str) or status not in allowed_statuses:
            errors.append(f"coverage manifest has invalid status for {repo_id}::{path}: {status}")
            continue
        status_by_path[key] = status
        category = entry.get("category", categories[key])
        if not isinstance(category, str) or category not in valid_categories:
            errors.append(f"invalid coverage category for {repo_id}::{path}: {category}")
            category = categories[key]
        category_by_path[key] = category
        if status in {"excluded", "deferred", "not_indexed", "stale", "restricted"}:
            if not isinstance(entry.get("reason"), str) or not entry["reason"].strip():
                errors.append(f"{status} path needs a reason: {repo_id}::{path}")
            if status != "excluded":
                errors.append(f"coverage includes {status} path: {repo_id}::{path}")
            continue
        if status == "inspected":
            cited_source_ids = entry.get("sourceIds")
            if not isinstance(cited_source_ids, list) or not cited_source_ids:
                errors.append(f"inspected path needs sourceIds or use inspected_no_findings: {repo_id}::{path}")
                cited_source_ids = []
            for source_id in cited_source_ids:
                if not isinstance(source_id, str) or source_id not in source_paths:
                    errors.append(f"unknown sourceId {source_id} for {repo_id}::{path}")
                elif key != source_paths[source_id]:
                    errors.append(f"sourceId {source_id} does not cite {repo_id}::{path}")
        elif status == "inspected_no_findings":
            if not isinstance(entry.get("reason"), str) or not entry["reason"].strip():
                errors.append(f"inspected_no_findings needs a short review note: {repo_id}::{path}")
    missing = expected - seen
    if missing:
        errors.append(f"coverage manifest omits {len(missing)} inventoried file(s)")
    for key in missing:
        status_by_path[key] = None
    category_counts = {}
    for key in sorted(expected):
        category = category_by_path[key]
        summary = category_counts.setdefault(category, {
            "inventoryFileCount": 0,
            "inScopeFileCount": 0,
            "inspectedFileCount": 0,
            "excludedFileCount": 0,
            "notIndexedFileCount": 0,
            "staleFileCount": 0,
            "restrictedFileCount": 0,
            "deferredFileCount": 0,
        })
        summary["inventoryFileCount"] += 1
        status = status_by_path.get(key)
        if status == "excluded":
            summary["excludedFileCount"] += 1
            continue
        summary["inScopeFileCount"] += 1
        if status in {"inspected", "inspected_no_findings"}:
            summary["inspectedFileCount"] += 1
        elif status == "not_indexed":
            summary["notIndexedFileCount"] += 1
        elif status == "stale":
            summary["staleFileCount"] += 1
        elif status == "restricted":
            summary["restrictedFileCount"] += 1
        elif status == "deferred":
            summary["deferredFileCount"] += 1
    for summary in category_counts.values():
        scope_count = summary["inScopeFileCount"]
        summary["inspectionCoverage"] = round(
            summary["inspectedFileCount"] / scope_count if scope_count else 0.0, 4
        )
        summary["completeForScope"] = (
            scope_count > 0 and summary["inspectionCoverage"] >= minimum_coverage
            and not any(summary[key] for key in (
                "notIndexedFileCount", "staleFileCount", "restrictedFileCount", "deferredFileCount",
            ))
        )
        if summary["staleFileCount"]:
            summary["coverageState"] = "stale"
        elif summary["restrictedFileCount"]:
            summary["coverageState"] = "restricted"
        elif not scope_count:
            summary["coverageState"] = "partial"
        elif not summary["inspectedFileCount"]:
            summary["coverageState"] = "not_indexed"
        elif summary["completeForScope"]:
            summary["coverageState"] = "complete_for_scope"
        else:
            summary["coverageState"] = "partial"
    in_scope_total = sum(item["inScopeFileCount"] for item in category_counts.values())
    inspected = sum(item["inspectedFileCount"] for item in category_counts.values())
    excluded = sum(item["excludedFileCount"] for item in category_counts.values())
    not_indexed = sum(item["notIndexedFileCount"] for item in category_counts.values())
    stale = sum(item["staleFileCount"] for item in category_counts.values())
    restricted = sum(item["restrictedFileCount"] for item in category_counts.values())
    deferred = sum(item["deferredFileCount"] for item in category_counts.values())
    ratio = inspected / in_scope_total if in_scope_total else 0.0
    if deferred:
        errors.append(f"coverage includes {deferred} deferred file(s)")
    truncated_inventory = inventory.get("truncated")
    if not isinstance(truncated_inventory, bool):
        errors.append("inventory must include an explicit boolean truncated field; rerun inventory")
        truncated_inventory = True
    elif truncated_inventory:
        errors.append("repository inventory is truncated")
    if in_scope_total == 0:
        errors.append("coverage has no in-scope files")
    elif ratio < minimum_coverage:
        errors.append(
            f"inspection coverage {ratio:.4f} is below the required {minimum_coverage:.4f}"
        )
    passed = (
        not errors
        and not missing
        and not deferred
        and not truncated_inventory
        and in_scope_total > 0
        and ratio >= minimum_coverage
    )
    if stale or stale_repository_map:
        coverage_state = "stale"
    elif restricted:
        coverage_state = "restricted"
    elif not inspected and in_scope_total:
        coverage_state = "not_indexed"
    elif not in_scope_total:
        coverage_state = "partial"
    elif passed:
        coverage_state = "complete_for_scope"
    else:
        coverage_state = "partial"
    return {
        "schemaVersion": SCHEMA_VERSION,
        "repositoryCount": len(repository_commits),
        "repositoryCommits": repository_commits,
        "inventoryFileCount": len(expected),
        "accountedFileCount": len(seen & expected),
        "inScopeFileCount": in_scope_total,
        "inspectedFileCount": inspected,
        "excludedFileCount": excluded,
        "deferredFileCount": deferred,
        "notIndexedFileCount": not_indexed,
        "staleFileCount": stale,
        "restrictedFileCount": restricted,
        "unaccountedFileCount": len(missing),
        "inspectionCoverage": round(ratio, 4),
        "coverageState": coverage_state,
        "coverageByCategory": category_counts,
        "minimumCoverage": minimum_coverage,
        "inventoryTruncated": truncated_inventory,
        "passed": passed,
        "errors": errors,
        "findings": _structured_findings(
            errors,
            entities=[{"id": f"{repo_id}::{path}"} for repo_id, path in expected],
            sources=[{"id": source_id} for source_id in source_paths],
        ),
        "confirmedAbsence": False,
        "checkedAt": now(),
    }


def _source_paths(sources):
    source_paths = {}
    for item in sources:
        source_path = item.get("filePath")
        repo_id = item.get("repoId")
        if source_path and repo_id:
            normalized = Path(source_path.replace("\\", "/")).as_posix().removeprefix("./")
            source_paths[item.get("id")] = (repo_id, normalized)
    return source_paths


def coverage(args):
    out = output_root(args.output)
    inventory = read_json(out / "reports/repo-inventory.json")
    manifest = read_json(out / "reports/extraction-coverage-manifest.json")
    _, _, _, sources = get_data(out)
    if not isinstance(inventory, dict) or not isinstance(manifest, dict):
        raise ValueError("repository inventory and coverage manifest must be JSON objects")
    result = _evaluate_coverage(
        inventory, manifest, _source_paths(sources), args.minimum_coverage
    )
    write_json(out / "reports/extraction-coverage.json", result)
    print(json.dumps(result, indent=2))
    return 0 if result["passed"] else 1


def mermaid_escape(s):
    return str(s).replace('"', "'").replace("<", "&lt;").replace(">", "&gt;").replace("\n", " ")[:100]


def diagram(args):
    out = output_root(args.output)
    _, nodes, edges, _ = get_data(out)
    max_nodes = max(1, min(args.max_nodes, 250))
    used = {n["id"] for n in nodes[:max_nodes]}
    idmap = {n["id"]: f"n{i}" for i, n in enumerate(nodes[:max_nodes])}
    lines = ["flowchart LR", "    %% Generated offline; graph may include synthetic and unresolved assertions"]
    for n in nodes[:max_nodes]:
        lines.append(f'    {idmap[n["id"]]}["{mermaid_escape(n["name"])} ({n["type"]})"]')
    for e in edges:
        if e["from"] in used and e["to"] in used:
            lines.append(f'    {idmap[e["from"]]} -->|"{mermaid_escape(e["type"])}"| {idmap[e["to"]]}')
    dest = out / "diagrams/graph.mmd"
    write_text(dest, "\n".join(lines) + "\n")
    print(f"Wrote Mermaid diagram: {dest} ({len(used)} nodes)")


def inventory(args):
    if args.max_files < 1:
        raise ValueError("--max-files must be positive")
    out = output_root(args.output)
    scope = read_json(out / "config/scope.json")
    repos = scope.get("repositories", [])
    if not repos:
        raise ValueError("No repositories registered; use init --repo or register-repo before inventory")
    roots = []
    for info in repos:
        repo = repository_path(info["path"], registered=True)
        if relative_or_parent(out, repo):
            if not getattr(args, "allow_output_overlap", False):
                raise ValueError(f"Output overlaps repository; refused: {repo}")
            if repo == out or repo not in out.parents:
                raise ValueError("Explicit output overlap is allowed only when output is isolated beneath a source repository")
        if any(relative_or_parent(previous, repo) for previous in roots):
            raise ValueError("Registered repositories must be separate, non-overlapping directory trees")
        roots.append(repo)
    file_paths = []
    repository_results = []
    all_extensions = Counter()
    truncated = False
    snapshots_changed = False
    for info, repo in zip(repos, roots):
        snap = repo_snapshot(repo)
        if any(info.get(key) != value for key, value in snap.items()):
            snapshots_changed = True
        files = []
        extensions = Counter()
        repo_truncated = False
        for root, dirs, fs in os.walk(repo, followlinks=False):
            root_path = Path(root)
            dirs[:] = [
                d for d in sorted(dirs)
                if d not in IGNORE_DIRS
                and not d.startswith(".")
                and not any(term in d.lower() for term in SENSITIVE_TERMS)
                and not _is_reparse_point(root_path / d)
                and not (getattr(args, "allow_output_overlap", False) and (root_path / d).resolve() == out)
            ]
            for fn in sorted(fs):
                file = root_path / fn
                low = fn.lower()
                if _is_reparse_point(file) or low.startswith(".env") or low.endswith(tuple(SENSITIVE_SUFFIXES)) or any(term in low for term in SENSITIVE_TERMS):
                    continue
                if file.suffix.lower() not in SCAN_EXT:
                    continue
                if len(files) >= args.max_files:
                    repo_truncated = True
                    break
                rel = file.relative_to(repo).as_posix()
                files.append(rel)
                extensions[file.suffix.lower()] += 1
            if repo_truncated:
                break
        info.update(snap)
        file_paths.extend({"repositoryId": info["id"], "path": item} for item in files)
        all_extensions.update(extensions)
        truncated = truncated or repo_truncated
        repository_results.append({
            "repositoryId": info["id"],
            "path": str(repo),
            "purpose": info.get("purpose", "Purpose not documented"),
            **snap,
            "listedFileCount": len(files),
            "maxFiles": args.max_files,
            "truncated": repo_truncated,
            "extensionCounts": dict(extensions),
        })
    write_json(out / "config/scope.json", scope)
    if not _update_manifest_repositories(out, scope):
        print("WARNING: manifest.yaml has no generated repository section; repository commit pins are authoritative in config/scope.json.")
    if snapshots_changed:
        _record_change(out, "Refreshed repository snapshots: " + ", ".join(
            f"{item['repositoryId']}@{item['commit']}" for item in repository_results
        ) + ".")
    repository_commits = {item["repositoryId"]: item["commit"] for item in repository_results}
    result = {
        "generatedAt": now(),
        "scope": {"appCode": scope["appCode"], "project": scope["project"]["id"]},
        "repositories": repository_results,
        "repositoryCommits": repository_commits,
        "listedFileCount": len(file_paths),
        "maxFilesPerRepository": args.max_files,
        "truncated": truncated,
        "extensionCounts": dict(all_extensions),
        "filePaths": file_paths,
        "limitations": "Inventory only; no file contents read and no API dependencies verified.",
    }
    if len(repository_results) == 1:
        result["repositoryId"] = repository_results[0]["repositoryId"]
        result["repositoryCommit"] = repository_results[0]["commit"]
    dest = out / "reports/repo-inventory.json"
    write_json(dest, result)
    print(f"Wrote inventory: {dest}; {len(file_paths)} permitted filenames across {len(repository_results)} repositories. No source files modified.")


def refresh_command(args):
    from kg_refresh import refresh

    report = refresh(args.output)
    print(json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Offline file-based app knowledge graph POC")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("init", help="Create a scoped file-based graph (no overwrite)")
    p.add_argument("--output", required=True)
    p.add_argument("--app-code", required=True)
    p.add_argument("--app-id", help="Stable application ID; defaults to the app code for new bundles")
    p.add_argument("--project", required=True)
    p.add_argument("--repo", action="append", help="Approved local repository path; repeat for each repository")
    p.add_argument("--repo-id", action="append", help="Unique ID suffix for the matching --repo; repeat in the same order")
    p.add_argument("--repo-purpose", action="append", help="Purpose for the matching --repo; repeat in the same order")
    p.add_argument("--allow-output-overlap", action="store_true", help="Proceed only when the user explicitly approves an isolated output under the repository")
    p.set_defaults(func=init)
    p = sub.add_parser("register-repo", help="Register another approved local repo after init")
    p.add_argument("--output", required=True)
    p.add_argument("--repo", required=True)
    p.add_argument("--repo-id", help="Stable unique repository ID suffix (without repo: prefix)")
    p.add_argument("--repo-purpose", help="What this repository contributes to the application")
    p.add_argument("--allow-output-overlap", action="store_true", help="Proceed only with explicit approval for output overlap")
    p.set_defaults(func=register_repo)
    p = sub.add_parser("seed-demo", help="Seed synthetic example only on empty graph")
    p.add_argument("--output", required=True)
    p.set_defaults(func=seed_demo)
    p = sub.add_parser("validate", help="Validate graph and provenance")
    p.add_argument("--output", required=True)
    p.add_argument("--allow-output-overlap", action="store_true", help="Proceed only with explicit approval for output overlap")
    p.set_defaults(func=validate)
    p = sub.add_parser("compile", help="Validate and atomically compile deterministic graph indexes")
    p.add_argument("--output", required=True)
    p.add_argument("--allow-output-overlap", action="store_true", help="Proceed only with explicit approval for output overlap")
    p.set_defaults(func=compile_graph)
    p = sub.add_parser("query", help="Traverse graph by node ID")
    p.add_argument("--output", required=True)
    p.add_argument("--node", required=True)
    p.add_argument("--depth", type=int, default=2)
    p.add_argument("--direction", choices=["out", "in", "both"], default="out")
    p.add_argument("--relation")
    p.add_argument("--max-nodes", type=int, default=500)
    p.add_argument("--max-edges", type=int, default=2000)
    p.set_defaults(func=query)
    p = sub.add_parser("find", help="Find concepts by case-insensitive ID or name text")
    p.add_argument("--output", required=True)
    p.add_argument("--text", required=True)
    p.add_argument("--type")
    p.add_argument("--limit", type=int, default=50)
    p.set_defaults(func=find)
    p = sub.add_parser("neighbors", help="Get one-hop neighbors without reversing stored edges")
    p.add_argument("--output", required=True)
    p.add_argument("--node", required=True)
    p.add_argument("--direction", choices=["out", "in", "both"], default="out")
    p.add_argument("--relation")
    p.set_defaults(func=neighbors)
    p = sub.add_parser("paths", help="Find bounded simple paths between two concepts")
    p.add_argument("--output", required=True)
    p.add_argument("--start", required=True)
    p.add_argument("--target", required=True)
    p.add_argument("--max-depth", type=int, default=6)
    p.add_argument("--direction", choices=["out", "in", "both"], default="out")
    p.add_argument("--relation")
    p.add_argument("--max-paths", type=int, default=20)
    p.set_defaults(func=paths)
    p = sub.add_parser("context", help="Emit a bounded, provenance-bearing JSON context bundle")
    p.add_argument("--output", required=True)
    p.add_argument("--node", required=True)
    p.add_argument("--depth", type=int, default=3)
    p.add_argument("--direction", choices=["out", "in", "both"], default="both")
    p.add_argument("--relation")
    p.add_argument("--max-nodes", type=int, default=80)
    p.add_argument("--max-edges", type=int, default=160)
    p.add_argument("--max-chars", type=int, default=20000)
    p.set_defaults(func=context)
    p = sub.add_parser("coverage", help="Check extraction dispositions against the full repository inventory")
    p.add_argument("--output", required=True)
    p.add_argument("--minimum-coverage", type=float, default=1.0)
    p.set_defaults(func=coverage)
    p = sub.add_parser("diagram", help="Produce local Mermaid graph diagram")
    p.add_argument("--output", required=True)
    p.add_argument("--max-nodes", type=int, default=150)
    p.set_defaults(func=diagram)
    p = sub.add_parser("inventory", help="Inventory all registered repos without reading source content")
    p.add_argument("--output", required=True)
    p.add_argument("--max-files", type=int, default=600)
    p.add_argument("--allow-output-overlap", action="store_true", help="Proceed only with explicit approval for output overlap")
    p.set_defaults(func=inventory)
    p = sub.add_parser("refresh", help="Stage a review-only proposal for changed repository evidence")
    p.add_argument("--output", required=True)
    p.set_defaults(func=refresh_command)
    args = parser.parse_args(argv)
    try:
        if args.command in {
            "register-repo", "seed-demo", "validate", "compile",
            "coverage", "diagram", "inventory",
        }:
            with _bundle_write_lock(output_root(args.output)):
                res = args.func(args)
        else:
            res = args.func(args)
        return res if isinstance(res, int) else 0
    except (ValueError, OSError, KeyError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
