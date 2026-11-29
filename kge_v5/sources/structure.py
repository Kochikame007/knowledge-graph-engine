"""Bounded, source-backed technical structure discovery for the existing registry."""

from pathlib import PurePosixPath
import re
from urllib.parse import urlsplit

from kge_v5.sources.evidence import EvidenceRegistry, Locator, SnapshotReader
from kge_v5.sources.registry import RegistryError, _digest, repository_ownership
from kge_v5.yaml_subset import documents


VERSION = "1"
MAX_FILES = 180
_SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
_IMAGE = re.compile(r"[a-z0-9][a-z0-9._:/-]{0,255}")
_MANIFEST_ONLY = {"cargo", "dotnet", "go", "gradle", "python-requirements"}


def repository_name(source):
    location = source["location"]
    path = urlsplit(location).path if source["kind"] == "GIT_URL" else location.replace("\\", "/")
    name = PurePosixPath(path).name
    if source["kind"] == "GIT_URL":
        name = name.removesuffix(".git")
    return name if _SLUG.fullmatch(name) else "Repository " + source["repositoryId"].split(":", 1)[1][:12]


def _child(parent, relative):
    if not isinstance(relative, str):
        return None
    normalized = PurePosixPath(parent) / relative
    if normalized.is_absolute() or ".." in normalized.parts or "\\" in relative:
        return None
    try:
        return Locator(normalized.as_posix()).path
    except RegistryError:
        return None


def _overlap(first, second):
    return PurePosixPath(first).is_relative_to(second) or PurePosixPath(second).is_relative_to(first)


def _declarations(text, *, track_plain=False):
    for block in re.split(r"(?m)^---[ \t]*(?:#.*)?$", text):
        try:
            yield from documents(block, track_plain=track_plain)
        except (ValueError, RecursionError):
            yield None


def _builds(document, path):
    if document.get("kind") != "Config" or not str(document.get("apiVersion", "")).startswith("skaffold/"):
        return
    build = document.get("build")
    for artifact in build.get("artifacts", ()) if isinstance(build, dict) and isinstance(build.get("artifacts"), list) else ():
        if not isinstance(artifact, dict) or artifact.keys() - {"image", "context", "docker"}:
            continue
        image, context = artifact.get("image"), artifact.get("context")
        if not isinstance(image, str) or not _IMAGE.fullmatch(image) or not isinstance(context, str):
            continue
        scope = PurePosixPath(path).parent.as_posix() if context == "." else _child(PurePosixPath(path).parent, context)
        docker = artifact.get("docker", {})
        if scope is not None and isinstance(docker, dict) and not docker.keys() - {"dockerfile"}:
            definition = _child(scope, docker.get("dockerfile", "Dockerfile"))
            if definition:
                yield image, scope, definition


def _deployment(document):
    if document.get("kind") != "Deployment" or document.get("apiVersion") != "apps/v1":
        return None
    metadata, spec = document.get("metadata"), document.get("spec")
    if not isinstance(metadata, dict) or not isinstance(spec, dict):
        return None
    template = spec.get("template")
    pod = template.get("spec") if isinstance(template, dict) else None
    containers = pod.get("containers") if isinstance(pod, dict) else None
    if not isinstance(containers, list):
        return None
    name = metadata.get("name")
    if not isinstance(name, str) or not _SLUG.fullmatch(name):
        return None
    images = {row["image"] for row in containers if isinstance(row, dict) and isinstance(row.get("image"), str)
              and _IMAGE.fullmatch(row["image"])}
    return name, images


def discover(reader, registry):
    """Return candidate data from tracked inventory and bounded approved blob reads."""
    repo = reader.inventory["repositoryId"]
    groups = {}
    for module in reader.inventory["moduleCandidates"]:
        groups[module["path"]] = {entry["path"]: entry["technology"] for entry in module["manifests"]}
    files = {entry["path"] for entry in reader.inventory["files"]}
    configured = sorted(path for path in files if PurePosixPath(path).name in {"skaffold.yaml", "skaffold.yml"})
    yaml = sorted(path for path in files if PurePosixPath(path).suffix in {".yaml", ".yml"} and path not in configured)
    for path in sorted(files):
        filename = PurePosixPath(path).name
        technology = ("dotnet" if filename.endswith(".csproj") else "python-requirements"
                      if filename == "requirements.txt" else "docker" if filename == "Dockerfile" else None)
        if technology:
            groups.setdefault(PurePosixPath(path).parent.as_posix(), {})[path] = technology

    evidence, reads, gaps = {}, {}, set()
    records = EvidenceRegistry()

    def read(path):
        if path not in reads:
            if len(reads) == MAX_FILES:
                gaps.add("STRUCTURAL_FILE_BUDGET")
                return None
            locator = Locator(path)
            try:
                text = reader.read(locator)
            except RegistryError as error:
                if error.code != "UNSUPPORTED_FORMAT":
                    raise
                gaps.add("UNSUPPORTED_STRUCTURAL_FORMAT")
                text = None
            reads[path] = text
        return reads[path]

    def witness(path):
        if read(path) is None:
            return None
        if path not in evidence:
            evidence[path] = records.record(reader, Locator(path))
        return evidence[path]["id"]

    builds, deployments = {}, {}
    for path in configured:
        for document in _declarations(read(path) or ""):
            if document is None:
                gaps.add("UNSUPPORTED_BUILD_DECLARATION")
            else:
                for image, scope, definition in _builds(document, path):
                    if definition in files:
                        builds.setdefault(image, set()).add((scope, definition, path))
                        groups.setdefault(scope, {})[definition] = "docker"
    # Read deployment candidates only if there is a source-backed build to join.
    if builds:
        for path in yaml:
            text = read(path)
            if not text or not re.search(r"(?m)^kind:[ \t]*Deployment\b", text):
                continue
            for document in _declarations(text):
                if document is None:
                    gaps.add("UNSUPPORTED_DEPLOYMENT_DECLARATION")
                    continue
                if item := _deployment(document):
                    name, images = item
                    for image in images & builds.keys():
                        deployments.setdefault(image, set()).add((name, path))

    supported = {}
    for image, declarations in sorted(builds.items()):
        for scope, definition, build_path in sorted(declarations):
            docker = read(definition)
            if docker and re.search(r"(?im)^\s*FROM\s+[^\s#]+", docker):
                for name, deploy_path in sorted(deployments.get(image, ())):
                    supported.setdefault(scope, set()).add((name, definition, build_path, deploy_path,
                                                            len({entry[0] for entry in declarations})))

    approved = registry.get("structuralProvenance", {})
    apps = {row["id"]: row for row in registry["applications"]}
    _, legacy_apps, known_paths = repository_ownership(registry, repo)
    known = {row["sourcePath"]: row for row in registry["modules"]
             if row["repositoryId"] == repo and "sourcePath" in row}
    registered = next(row for row in registry["repositories"] if row["id"] == repo)
    candidates = []
    for path, manifests in sorted(groups.items()):
        key = "structure-candidate:" + _digest((repo, path))
        observed = sorted(supported.get(path, ()))
        name = observed[0][0] if observed else PurePosixPath(path).name or "Repository module"
        witnesses = set(manifests)
        witnesses.update(file for _, definition, build_path, deploy_path, _ in observed
                         for file in (definition, build_path, deploy_path))
        refs = sorted({citation for file in sorted(witnesses) if (citation := witness(file))})
        fingerprint = _digest(sorted((file, evidence[file]["contentDigest"]) for file in witnesses if file in evidence))
        existing = known.get(path)
        duplicate = len(observed) > 1 or bool(observed and observed[0][-1] != 1)
        deployable = bool(observed and not duplicate and all(file in evidence for file in observed[0][1:4]))
        independent = bool(existing and existing.get("ownershipMode") == "independent" or
                           not existing and registered.get("moduleDiscovery") == "independent" and not deployable)
        independent_proof = independent and any(file in evidence and kind != "docker"
                                                for file, kind in manifests.items())
        conflict = bool(existing and "applicationId" in existing
                        and apps[existing["applicationId"]].get("repositoryId") not in (None, repo))
        overlaps = any(path != other and _overlap(path, other) for other in known)
        renamed = any(item["repositoryId"] == repo and item["name"] == name and item["path"] not in groups
                      for item in approved.values())
        rules = {
            "classification": "POTENTIAL_APPLICATION" if deployable else "POTENTIAL_MODULE",
            "resolution": "INSUFFICIENT_EVIDENCE", "diagnostics": [],
        }
        if duplicate:
            rules.update(classification="AMBIGUOUS_COMPONENT", resolution="AMBIGUOUS_IDENTITY")
        elif conflict or (not existing and (overlaps or legacy_apps and not known_paths)):
            rules.update(resolution="CONFLICTING_OWNERSHIP")
        elif existing:
            rules.update(classification="EXISTING_APPROVED", resolution="EXISTING_MATCH")
        elif renamed:
            rules.update(resolution="AMBIGUOUS_IDENTITY", diagnostics=["POSSIBLE_PATH_RENAME"])
        elif deployable:
            rules.update(resolution="NEW_PROPOSED")
        elif independent_proof:
            rules.update(classification="POTENTIAL_INDEPENDENT_MODULE", resolution="NEW_PROPOSED")
        elif not refs or set(manifests.values()) <= _MANIFEST_ONLY | {"docker"}:
            rules.update(classification="UNSUPPORTED_COMPONENT", resolution="UNSUPPORTED_CLASSIFICATION")
        else:
            rules["diagnostics"].append("DEPLOYMENT_OR_PARENT_NOT_ESTABLISHED")
        if _MANIFEST_ONLY.intersection(manifests.values()):
            gaps.add("PARTIAL_ECOSYSTEM_INTERPRETATION")
        canon = ({"moduleId": existing["id"], **({"applicationId": existing["applicationId"]}
                                                if "applicationId" in existing else {})} if existing else
                 {"applicationId": "app:" + _digest((repo, path)), "moduleId": "module:" + _digest((repo, path))}
                 if deployable else {"moduleId": "module:" + _digest((repo, path))} if independent_proof else {})
        previous = approved.get(key)
        candidates.append({"id": key, "repositoryId": repo, "path": path,
                           "name": name if _SLUG.fullmatch(name) else "Repository module", **rules,
                           "ownership": {"repositoryId": repo, **canon}, "evidenceIds": refs,
                           "fingerprint": fingerprint, "deployableDeclaration": deployable,
                           **({"independentDeclaration": independent_proof} if independent else {}),
                           "evidenceStatus": ("CURRENT" if previous["fingerprint"] == fingerprint else "CHANGED")
                           if previous else "UNREVIEWED"})
    for key, record in sorted(approved.items()):
        if record["repositoryId"] == repo and record["path"] not in groups:
            candidates.append({"id": key, "repositoryId": repo, "path": record["path"], "name": record["name"],
                               "classification": "EXISTING_APPROVED", "resolution": "INSUFFICIENT_EVIDENCE",
                               "ownership": record["ownership"], "evidenceIds": [], "evidenceStatus": "MISSING",
                               "diagnostics": ["APPROVED_PATH_NOT_OBSERVED"]})
    if reader.inventory["truncated"]:
        gaps.add("INVENTORY_TRUNCATED")
    status = "PARTIAL" if candidates or gaps else "NO_STRUCTURE_OBSERVED"
    return {"snapshotId": reader.snapshot_id, "mechanism": {"id": "static-structure", "version": VERSION},
            "status": status, "completeTopology": False,
            "candidates": candidates, "coverageGaps": sorted(gaps),
            "evidence": {record["id"]: record for record in evidence.values()}}


def preview(runtime, approval, *, actor, policy):
    scope, binding = runtime.onboarding.resume(approval, actor=actor, policy=policy)
    reader = SnapshotReader(runtime.onboarding.workspace, scope, binding, actor=actor, policy=policy,
                            protected_values=runtime.protected_values)
    return scope, binding, reader


def selection(report, decisions):
    candidates = {item["id"]: item for item in report["candidates"]}
    changes = {"applications": [], "modules": []}
    accepted, new_scopes = {}, []
    for key, decision in sorted(decisions.items()):
        if key not in candidates or decision not in {"ACCEPT", "REJECT", "DEFER"}:
            raise RegistryError("INVALID_STRUCTURE_DECISION")
        if decision != "ACCEPT":
            continue
        item = candidates[key]
        independent = item.get("independentDeclaration")
        if (item["resolution"] not in {"NEW_PROPOSED", "EXISTING_MATCH"}
                or item["resolution"] == "EXISTING_MATCH" and item["evidenceStatus"] == "UNREVIEWED" and not independent
                or not (item["deployableDeclaration"] or independent) or not item["evidenceIds"]):
            raise RegistryError("STRUCTURE_NOT_APPROVABLE")
        ownership = item["ownership"]
        accepted[key] = {field: item[field] for field in ("repositoryId", "path", "name", "fingerprint", "ownership")}
        if item["resolution"] == "NEW_PROPOSED":
            if any(_overlap(item["path"], scope) for scope in new_scopes):
                raise RegistryError("CONFLICTING_OWNERSHIP")
            new_scopes.append(item["path"])
            if "applicationId" in ownership:
                changes["applications"].append({"id": ownership["applicationId"], "name": item["name"],
                                                "repositoryId": item["repositoryId"]})
            changes["modules"].append({"id": ownership["moduleId"], "name": item["name"],
                                       **({"applicationId": ownership["applicationId"]} if "applicationId" in ownership
                                          else {"ownershipMode": "independent"}),
                                       "repositoryId": item["repositoryId"],
                                       "sourcePath": item["path"]})
    return changes, accepted


def contribution_evidence(reader, registry):
    approved = {key: item for key, item in registry.get("structuralProvenance", {}).items()
                if item["repositoryId"] == reader.inventory["repositoryId"]}
    if not approved:
        return {}, {}, []
    report = discover(reader, registry)
    found = {item["id"]: item for item in report["candidates"]}
    by_entity, evidence, diagnostics = {}, {}, set()
    for key, record in approved.items():
        item = found.get(key, {})
        current = (item.get("evidenceStatus") == "CURRENT" and item.get("resolution") == "EXISTING_MATCH"
                   and (item.get("deployableDeclaration") or item.get("independentDeclaration")))
        citations = item["evidenceIds"] if current else []
        if not current:
            diagnostics.add("STRUCTURAL_EVIDENCE_REVIEW_REQUIRED")
        for field in record["ownership"].keys() & {"applicationId", "moduleId"}:
            by_entity[record["ownership"][field]] = citations
        evidence.update({citation: report["evidence"][citation] for citation in citations})
    return by_entity, evidence, sorted(diagnostics)
