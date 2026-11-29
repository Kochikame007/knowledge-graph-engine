"""Prove literal Skaffold and Kubernetes declarations without rendering or execution."""

from collections import Counter
from dataclasses import dataclass
from pathlib import PurePosixPath
import re

from kge_v5.sources.structure import _builds, _child, _declarations
from kge_v5.yaml_subset import PlainScalar


_NAME = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_LABEL = re.compile(r"(?:[A-Za-z0-9][A-Za-z0-9_.-]{0,61})?[A-Za-z0-9]|")
_ADDRESS = re.compile(r"([a-z0-9-]{1,63}):([1-9][0-9]{0,4})")
_DECIMAL = re.compile(r"[1-9][0-9]{0,4}")
_YAML_WORDS = frozenset({"y", "n", "yes", "no", "on", "off", "true", "false", "null"})
_MAX_DOCUMENT_BYTES = 64 * 1024
_MAX_RESOURCES = 64


@dataclass(frozen=True)
class BuildUnit:
    image: str
    context: str
    definition: str


@dataclass(frozen=True)
class Resource:
    namespace: str | None
    name: str
    path: str
    spec: dict


@dataclass(frozen=True)
class ManifestSet:
    index: str
    paths: tuple
    deployments: tuple
    services: tuple


def declared_documents(text):
    """Keep quoting information for fields that distinguish strings and integers."""
    if not text or len(text.encode("utf-8")) > _MAX_DOCUMENT_BYTES:
        return ()
    return tuple(_declarations(text, track_plain=True))


def build_units(document, path, module_paths, read):
    """Require an exact registered build context and its distinct Dockerfile."""
    builds = tuple(_builds(document, path))
    if not builds:
        return ()
    artifacts = document["build"]["artifacts"]
    images = Counter(row["image"] for row in artifacts if isinstance(row, dict) and isinstance(row.get("image"), str))
    contexts = Counter(context for _, context, _ in builds)
    return tuple(
        BuildUnit(str(image), context, definition)
        for image, context, definition in builds
        if images[image] == contexts[context] == 1 and context in module_paths
        and (dockerfile := read(definition)) and re.search(r"(?im)^\s*FROM\s+[^\s#]+", dockerfile)
    )


def _name(value):
    if (isinstance(value, str) and _NAME.fullmatch(value)
            and (type(value) is str or value[0].isalpha() and value.lower() not in _YAML_WORDS)):
        return str(value)
    return None


def _labels(value):
    if not isinstance(value, dict) or any(
        not key or not isinstance(label, str) or not _LABEL.fullmatch(label)
        or type(label) is PlainScalar and (not label or not label[0].isalpha() or label.lower() in _YAML_WORDS)
        for key, label in value.items()
    ):
        return None
    return value


def _deployment(resource):
    template = resource.spec.get("template")
    if not isinstance(template, dict) or not isinstance(template.get("metadata"), dict):
        return None
    labels = _labels(template["metadata"].get("labels"))
    selector = resource.spec.get("selector")
    match_labels = _labels(selector.get("matchLabels")) if isinstance(selector, dict) and (
        selector.keys() == {"matchLabels"}) else None
    pod = template.get("spec")
    containers = pod.get("containers") if isinstance(pod, dict) else None
    if (labels is None or not match_labels or any(labels.get(key) != value for key, value in match_labels.items())
            or not isinstance(containers, list) or not containers or not all(isinstance(row, dict) for row in containers)
            or not all(_name(row.get("name")) and isinstance(row.get("image"), str) for row in containers)
            or len({row["name"] for row in containers}) != len(containers)):
        return None
    return labels, containers


def _resource(document, path):
    metadata, spec = document.get("metadata"), document.get("spec")
    if not isinstance(metadata, dict) or not isinstance(spec, dict) or not (name := _name(metadata.get("name"))):
        return None
    namespace = _name(metadata["namespace"]) if "namespace" in metadata else None
    if namespace is None and "namespace" in metadata:
        return None
    return Resource(namespace, name, path, spec)


def _base_resources(document, path, tracked, read):
    manifests = document.get("manifests")
    if "requires" in document or not isinstance(manifests, dict) or manifests.keys() != {"kustomize"}:
        return None
    kustomize = manifests["kustomize"]
    if not isinstance(kustomize, dict) or kustomize.keys() != {"paths"}:
        return None
    paths = kustomize["paths"]
    if not isinstance(paths, list) or len(paths) != 1 or not isinstance(paths[0], str):
        return None
    parent = PurePosixPath(path).parent
    directory = parent if paths[0] == "." else _child(parent, paths[0])
    if directory is None:
        return None
    indexes = [item for name in ("kustomization.yaml", "kustomization.yml", "Kustomization")
               if (item := (PurePosixPath(directory) / name).as_posix()) in tracked]
    if len(indexes) != 1:
        return None
    index, = indexes
    declarations = declared_documents(read(index))
    if len(declarations) != 1 or not (config := declarations[0]) or config.keys() != {
        "apiVersion", "kind", "resources",
    } or config["apiVersion"] != "kustomize.config.k8s.io/v1beta1" or config["kind"] != "Kustomization":
        return None
    resources = config["resources"]
    if not isinstance(resources, list) or not 0 < len(resources) <= _MAX_RESOURCES:
        return None
    files = tuple(_child(PurePosixPath(index).parent, item) for item in resources)
    if (any(file not in tracked or PurePosixPath(file).suffix not in {".yaml", ".yml"} for file in files)
            or len(set(files)) != len(files)):
        return None
    return index, tuple(sorted(files))


def manifest_set(document, path, tracked, read):
    """Return only a complete, untransformed local manifest set of supported kinds."""
    selection = _base_resources(document, path, tracked, read)
    if selection is None:
        return None
    index, files = selection
    resources = {"Deployment": [], "Service": []}
    identities = set()
    for file in files:
        declarations = declared_documents(read(file))
        if not declarations:
            return None
        for declaration in declarations:
            if declaration is None:
                return None
            kind = declaration.get("kind")
            api = declaration.get("apiVersion")
            if kind == "ServiceAccount" and api == "v1":
                metadata = declaration.get("metadata")
                if not isinstance(metadata, dict) or not (name := _name(metadata.get("name"))):
                    return None
                namespace = _name(metadata["namespace"]) if "namespace" in metadata else None
                identity = kind, namespace, name
                if identity in identities or namespace is None and "namespace" in metadata:
                    return None
                identities.add(identity)
                continue
            if not (kind == "Deployment" and api == "apps/v1" or kind == "Service" and api == "v1"):
                return None
            item = _resource(declaration, file)
            if item is None or kind == "Deployment" and _deployment(item) is None:
                return None
            identity = kind, item.namespace, item.name
            if identity in identities:
                return None
            identities.add(identity)
            resources[kind].append(item)
    return ManifestSet(index, files, tuple(resources["Deployment"]), tuple(resources["Service"]))


def image_workload(manifests, image):
    """Bind a literal image only when one Deployment container declares it."""
    matches = [(workload, container) for workload in manifests.deployments
               for container in _deployment(workload)[1] if container["image"] == image]
    return matches[0] if len(matches) == 1 else None


def _port(value):
    if type(value) is PlainScalar and _DECIMAL.fullmatch(value) and int(value) <= 65535:
        return int(value)
    return None


def _namespaces_may_overlap(first, second):
    # An omitted namespace uses the ambient namespace of this base deployment.
    # It can overlap an explicit declaration without establishing colocation.
    return first is None or second is None or first == second


def configured_service(manifests, caller, container, key):
    """Resolve the literal caller address to one same-namespace TCP Service port."""
    if container.keys() & {"command", "args"}:
        return None
    entries = container.get("env")
    if not isinstance(entries, list) or not all(isinstance(item, dict) for item in entries):
        return None
    values = [item for item in entries if item.get("name") == key]
    if len(values) != 1 or values[0].keys() != {"name", "value"} or not isinstance(values[0]["value"], str):
        return None
    address = values[0]["value"]
    match = _ADDRESS.fullmatch(address)
    if not match or not _NAME.fullmatch(match[1]) or int(match[2]) > 65535:
        return None
    services = [item for item in manifests.services if item.name == match[1]
                and _namespaces_may_overlap(item.namespace, caller.namespace)]
    if len(services) != 1:
        return None
    service, = services
    if service.namespace != caller.namespace:
        return None
    port = int(match[2])
    ports = service.spec.get("ports")
    if (service.spec.get("type", "ClusterIP") != "ClusterIP" or "externalName" in service.spec
            or service.spec.get("clusterIP") == "None"
            or not isinstance(ports, list) or not all(isinstance(row, dict) for row in ports)):
        return None
    matches = [row for row in ports if row.get("protocol", "TCP") == "TCP" and _port(row.get("port")) == port]
    return (service, str(address), port) if len(matches) == 1 else None


def selected_service_port(manifests, service, port, workload, container):
    """Verify a unique selected pod template and a literal target container port."""
    selector = _labels(service.spec.get("selector"))
    if not selector or workload.namespace != service.namespace:
        return None
    selected = [item for item in manifests.deployments if _namespaces_may_overlap(item.namespace, service.namespace)
                and all(_deployment(item)[0].get(key) == value for key, value in selector.items())]
    if selected != [workload]:
        return None
    ports = service.spec["ports"]
    row, = [item for item in ports if item.get("protocol", "TCP") == "TCP" and _port(item.get("port")) == port]
    target = _port(row.get("targetPort"))
    if target is None:
        return None
    matches = []
    for candidate in _deployment(workload)[1]:
        declared = candidate.get("ports", [])
        if not isinstance(declared, list) or not all(isinstance(item, dict) for item in declared):
            return None
        matches.extend(candidate for item in declared if item.get("protocol", "TCP") == "TCP"
                       and _port(item.get("containerPort")) == target)
    return target if matches == [container] else None
