"""Trusted declaration-only proof for one approved Kubernetes manifest directory."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import PurePosixPath
import re

from kge_v5.proof.deployment_manifest import ManifestSet, _deployment, _name, _port, _resource, declared_documents, selected_service_port
from kge_v5.sources.evidence import EvidenceRegistry, Locator
from kge_v5.sources.registry import RegistryError, _authorize, _digest
from kge_v5.sources.source import _checked_commit, _checkout_root, _git, _tree


@dataclass(frozen=True)
class DeploymentDeclarationProfile:
    enterprise: str
    repository: str
    commit: str
    directory: str
    tree: str
    readme: str
    readme_digest: str
    members: tuple[tuple[str, str], ...]
    namespace: str
    service: str
    workload: str
    port: int

    def __post_init__(self):
        if (not all(isinstance(value, str) and value for value in (self.enterprise, self.repository))
                or not all(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", value)
                           for value in (self.commit, self.tree))
                or not all(_name(value) for value in (self.namespace, self.service, self.workload))
                or type(self.port) is not int or not 1 <= self.port <= 65535
                or not isinstance(self.members, tuple) or not 1 <= len(self.members) <= 64):
            raise RegistryError("INVALID_DEPLOYMENT_DECLARATION_PROFILE")
        directory = PurePosixPath(Locator(self.directory).path)
        if Locator(self.readme).path != self.readme or PurePosixPath(self.readme).parent != directory.parent:
            raise RegistryError("INVALID_DEPLOYMENT_DECLARATION_PROFILE")
        if (not isinstance(self.readme_digest, str) or not re.fullmatch(r"[0-9a-f]{64}", self.readme_digest)
                or any(not isinstance(row, tuple) or len(row) != 2 or not isinstance(row[1], str)
                       or not re.fullmatch(r"[0-9a-f]{64}", row[1])
                       or PurePosixPath(Locator(row[0]).path).parent != directory
                       or PurePosixPath(row[0]).suffix not in {".yaml", ".yml"} for row in self.members)):
            raise RegistryError("INVALID_DEPLOYMENT_DECLARATION_PROFILE")
        paths = [path for path, _ in self.members]
        if paths != sorted(set(paths)):
            raise RegistryError("INVALID_DEPLOYMENT_DECLARATION_PROFILE")

    @property
    def digest(self):
        return _digest(("deployment-declaration/1", self.enterprise, self.repository, self.commit,
                        self.directory, self.tree, self.readme, self.readme_digest, self.members,
                        self.namespace, self.service, self.workload, self.port))

    def authorize(self, scope, actor, policy):
        identity = (scope.enterprise, scope.repository_id, scope.commit)
        if identity != (self.enterprise, self.repository, self.commit):
            raise RegistryError("DEPLOYMENT_DECLARATION_SCOPE_MISMATCH")
        _authorize(actor, policy, "qualify_deployment_declaration", (*identity, self.digest))


def _approved_members(reader, profile):
    root = _checkout_root(reader._binding)
    _checked_commit(root, profile.commit, reader._binding.expected_origin)
    if _git(root, "rev-parse", f"{profile.commit}:{profile.directory}").strip().decode() != profile.tree:
        return False
    entries, truncated = _tree(root, profile.commit, 4 * 1024 * 1024)
    if truncated:
        return False
    prefix = (profile.directory + "/").encode()
    manifest = {path.encode() for path, _ in profile.members}
    tracked, readme = set(), False
    for entry in entries:
        meta, path = entry.split(b"\t", 1)
        if path.startswith(prefix) or path == profile.readme.encode():
            if meta.split()[:2] not in ([b"100644", b"blob"], [b"100755", b"blob"]):
                return False
            if path == profile.readme.encode():
                readme = True
            else:
                tracked.add(path)
    return readme and tracked == manifest


def _active_manifest_link(text, directory):
    """Accept a literal inline directory link in a supported top-level prose paragraph."""
    link = re.compile(rf"(?m)^[^\[\]\\\n()]*?(?<![!])\[[^\[\]\\\n]+\]\({re.escape(directory)}/\)")
    prose = []
    fence = None
    in_comment = False

    def matches():
        paragraph = "\n".join(prose)
        return "`" not in paragraph and "<" not in paragraph and bool(link.search(paragraph))

    for line in [*text.splitlines(), ""]:
        mark = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if fence:
            if mark and mark[1][0] == fence[0] and len(mark[1]) >= len(fence) and not mark[2].strip():
                fence = None
            continue
        if in_comment or "<!--" in line and not mark:
            plain = []
            while line:
                if in_comment:
                    _, end, line = line.partition("-->")
                    in_comment = not end
                else:
                    prefix, start, line = line.partition("<!--")
                    plain.append(prefix)
                    in_comment = bool(start)
            if in_comment or plain:
                prose.append("<")  # A paragraph containing HTML comments is outside the supported subset.
            continue
        if mark or not line.strip():
            if matches():
                return True
            prose.clear()
            if mark:
                fence = mark[1]
            continue
        indentation = line[:len(line) - len(line.lstrip(" \t"))]
        if len(indentation.expandtabs(4)) >= 4 or re.match(r"^ {0,3}(?:[>#]|[-+*] |\d+[.)] )", line):
            # Unsupported block containers, including their lazy continuation, cannot witness a link.
            prose.append("<")
            continue
        if re.match(r"^ {0,3}<[/!?A-Za-z]", line) and "`" not in line:
            return matches()
        prose.append(line)
    return False


def prove_declaration(reader, profile, actor, policy):
    """Check the complete directory before claiming a unique declaration target."""
    profile.authorize(reader._scope, actor, policy)
    result = {"builds": [], "targets": [], "gaps": [], "declarations": []}

    def unsupported(code):
        result["gaps"].append(code)
        return result, {}

    reader.authorize()
    if reader.inventory["truncated"] or not _approved_members(reader, profile):
        return unsupported("DEPLOYMENT_DECLARATION_MEMBERSHIP_UNPROVED")
    entries = ((profile.readme, profile.readme_digest), *profile.members)
    by_path = {row["path"]: row["bytes"] for row in reader.inventory["files"]}
    if any(path not in by_path for path, _ in entries) or sum(by_path[path] for path, _ in entries) > 64 * 1024:
        return unsupported("DEPLOYMENT_DECLARATION_MEMBERSHIP_UNPROVED")
    source, citations = {}, {}
    for path, digest in entries:
        locator = Locator(path)
        text = reader.read(locator)
        if "[REDACTED]" in text or sha256(text.encode()).hexdigest() != digest:
            return unsupported("DEPLOYMENT_DECLARATION_EVIDENCE_CHANGED")
        source[path] = text
        citations[path] = EvidenceRegistry._record_text(reader, locator, text)
    if not _active_manifest_link(source[profile.readme], PurePosixPath(profile.directory).name):
        return unsupported("DEPLOYMENT_DECLARATION_MEMBERSHIP_UNPROVED")

    deployments, services, identities, namespaces = [], [], set(), []
    kinds = {"Deployment": "apps/v1", "Service": "v1", "Namespace": "v1"}
    for path, _ in profile.members:
        documents = declared_documents(source[path])
        if len(documents) != 1 or not (document := documents[0]):
            return unsupported("DEPLOYMENT_DECLARATION_UNSUPPORTED")
        kind = document.get("kind")
        if not isinstance(kind, str) or kind not in kinds or document.get("apiVersion") != kinds[kind]:
            return unsupported("DEPLOYMENT_DECLARATION_UNSUPPORTED")
        if kind == "Namespace":
            metadata = document.get("metadata")
            if not isinstance(metadata, dict) or "namespace" in metadata or not (name := _name(metadata.get("name"))):
                return unsupported("DEPLOYMENT_DECLARATION_UNSUPPORTED")
            if name in namespaces:
                return unsupported("DEPLOYMENT_DECLARATION_AMBIGUOUS")
            namespaces.append(name)
            continue
        item = _resource(document, path)
        if item is None or (kind == "Deployment" and _deployment(item) is None):
            return unsupported("DEPLOYMENT_DECLARATION_UNSUPPORTED")
        identity = (kind, item.namespace, item.name)
        if identity in identities:
            return unsupported("DEPLOYMENT_DECLARATION_AMBIGUOUS")
        identities.add(identity)
        (services if kind == "Service" else deployments).append(item)
    if profile.namespace not in namespaces:
        return unsupported("DEPLOYMENT_DECLARATION_NAMESPACE_UNPROVED")
    manifest_id = "manifest-set:" + _digest((profile.repository, profile.directory, profile.tree))
    selection = {"proofVersion": 1, "profileDigest": profile.digest}

    def local(items, name, field):
        matches = [item for item in items if (item.namespace, item.name) == (profile.namespace, name)]
        if not matches:
            return None
        item, = matches
        selection[field] = {"resourceName": item.name, "namespace": item.namespace, "manifestSet": manifest_id,
                            "resourceEvidenceIds": [citations[item.path]["id"]]}
        return item

    service = local(services, profile.service, "service")
    workload = local(deployments, profile.workload, "workload")
    if service and workload:
        ports = service.spec.get("ports")
        overlays = [item for item in services if item.name == service.name and item.namespace is None]
        valid_type = (service.spec.get("type", "ClusterIP") == "ClusterIP" and "externalName" not in service.spec
                      and service.spec.get("clusterIP") != "None")
        if (not overlays and valid_type and isinstance(ports, list) and all(isinstance(row, dict) for row in ports)
                and sum(row.get("protocol", "TCP") == "TCP" and _port(row.get("port")) == profile.port
                        for row in ports) == 1):
            manifests = ManifestSet(profile.readme, tuple(source), tuple(deployments), tuple(services))
            for container in _deployment(workload)[1]:
                target = selected_service_port(manifests, service, profile.port, workload, container)
                if target is not None:
                    selection.update(endpoint={"port": profile.port, "protocol": "TCP", "targetPort": target,
                                               "container": str(container["name"])},
                                     evidenceIds=sorted(record["id"] for record in citations.values()))
                    break
    if "endpoint" not in selection:
        result["gaps"].append("DEPLOYMENT_DECLARATION_SELECTION_UNPROVED")
    if service or workload:
        result["declarations"].append(selection)
    profile.authorize(reader._scope, actor, policy)
    reader.authorize()
    return result, {record["id"]: record for record in citations.values()}
