"""Deterministic extraction of declared engineering facts from redacted snapshots."""

import ast
from dataclasses import dataclass
import json
from pathlib import PurePosixPath
import re
from typing import Callable
import xml.etree.ElementTree as ET

try:
    import tomllib
except ImportError:  # Python 3.10 retains all other built-in adapters.
    tomllib = None

from kge_v5.evidence import EvidenceRegistry, Locator
from kge_v5.registry import RegistryError, _digest


@dataclass(frozen=True)
class Adapter:
    id: str
    version: str
    matches: Callable
    parse: Callable


class PartialInspection(ValueError):
    def __init__(self, facts, reason):
        super().__init__(reason)
        self.facts = facts
        self.reason = reason


def _maven(path, text):
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)", text, re.IGNORECASE):
        raise ValueError("unsupported XML declaration")
    root = ET.fromstring(text)
    for element in root.iter():
        element.tag = element.tag.rsplit("}", 1)[-1]
    if root.tag != "project":
        raise ValueError("not a Maven project")

    def xml_fields(element, names):
        return {name: element.findtext(name) for name in names}

    facts = []
    parent = root.find("parent")
    if parent is not None:
        facts.append({"kind": "build.parent", **xml_fields(parent, ("groupId", "artifactId", "version"))})
    for profile in [root, *root.findall("profiles/profile")]:
        scope = {"profile": profile.findtext("id") if profile is not root else None}
        for item in profile.findall("properties/*"):
            facts.append({"kind": "build.property", "name": item.tag, "value": item.text, **scope})
        for dependency in profile.findall("dependencies/dependency"):
            fields = xml_fields(dependency, ("groupId", "artifactId", "version", "scope"))
            fields["declaredVersion"] = fields.pop("version")
            facts.append({"kind": "dependency.maven.declared", **fields, **scope})
        for dependency in profile.findall("dependencyManagement/dependencies/dependency"):
            facts.append({"kind": "build.dependency-management", **scope,
                          **xml_fields(dependency, ("groupId", "artifactId", "version", "type", "scope"))})
        for plugin in profile.findall("build/plugins/plugin"):
            facts.append({"kind": "build.plugin", **scope, **xml_fields(plugin, ("groupId", "artifactId", "version"))})
    return facts


def _json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _node_metadata(path, text):
    data = json.loads(text, object_pairs_hook=_json_object)
    if not isinstance(data, dict):
        raise ValueError("expected object")
    facts = []
    if path.name == "package.json":
        for scope in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
            items = data.get(scope, {})
            if not isinstance(items, dict):
                raise ValueError("invalid dependencies")
            facts.extend(
                {"kind": "dependency.npm.declared", "name": name, "range": version, "scope": scope}
                for name, version in items.items() if isinstance(version, str)
            )
    else:
        targets = data.get("targets", {})
        if not isinstance(targets, dict):
            raise ValueError("invalid project targets")
        facts.extend(
            {"kind": "build.project-target", "name": name, "executor": target.get("executor")}
            for name, target in targets.items() if isinstance(target, dict)
        )
    return facts


def _properties(path, text):
    profile = re.fullmatch(r"application(?:-([\w.-]+))?\.properties", path.name)
    facts = []
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith(("#", "!")):
            continue
        declaration = re.fullmatch(r"\s*([\w.-]+)\s*[:=]\s*(.*?)\s*", line)
        if not declaration:
            raise ValueError("unsupported property declaration")
        name, value = declaration.groups()
        facts.append({"kind": "config.declared", "name": name, "default": value,
                      "profile": profile[1] if profile else None})
    return facts


def _workflow(path, text):
    # Supported YAML subset. Reject unsupported job shapes instead of guessing.
    lines = text.splitlines()
    start = next((index for index, line in enumerate(lines) if re.fullmatch(r"jobs:\s*(?:#.*)?", line)), None)
    if start is None:
        raise ValueError("unsupported jobs declaration")
    facts = []
    jobs = {}
    job = None
    property_indent = None
    needs_indent = None
    job_indent = None
    job_id = r"[A-Za-z_][A-Za-z0-9_-]*"
    for line in lines[start + 1:]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if not indent:
            break
        if job_indent is None:
            job_indent = indent
        body = line.strip()
        if indent == job_indent:
            if not (match := re.fullmatch(rf"({job_id}):\s*(?:#.*)?", body)):
                raise ValueError("unsupported job declaration")
            job = match[1]
            if job in jobs:
                raise ValueError("duplicate job")
            jobs[job] = {"kind": "pipeline.job.declared", "name": job, "needs": []}
            property_indent = None
            needs_indent = None
        elif indent > job_indent:
            if needs_indent is not None and indent > needs_indent:
                match = re.fullmatch(rf"-\s*({job_id})", body)
                if not match:
                    raise ValueError("unsupported needs list")
                jobs[job]["needs"].append(match[1])
                continue
            needs_indent = None
            if property_indent is None:
                property_indent = indent
            if indent != property_indent:
                continue
            if body.startswith("needs:"):
                value = body.removeprefix("needs:").strip()
                if not value:
                    needs_indent = indent
                    continue
                values = value[1:-1].split(",") if value.startswith("[") and value.endswith("]") else [value]
                names = [name.strip() for name in values]
                if any(not re.fullmatch(job_id, name) for name in names):
                    raise ValueError("unsupported needs expression")
                jobs[job]["needs"].extend(names)
            elif body.startswith("uses:"):
                target = body.removeprefix("uses:").strip()
                if not re.fullmatch(r"[\w./@-]+", target):
                    raise ValueError("unsupported workflow reference")
                jobs[job]["reusableWorkflow"] = target
        else:
            raise ValueError("unsupported indentation")
    facts.extend(jobs.values())
    return facts


_HANDLER = r"\s*(?:public\s+)?[\w<>.?\[\]]+\s+(\w+)\s*\("
_ROUTE = re.compile(r'(?m)^\s*@(Get|Post|Put|Patch|Delete)Mapping\(\s*"(/[^"\r\n]*)"\s*\)' + _HANDLER)
_REQUEST_MAPPING = re.compile(
    r'(?m)^\s*@RequestMapping\(\s*(?:path|value)\s*=\s*"(/[^"\r\n]*)"\s*,\s*'
    r'method\s*=\s*RequestMethod\.(GET|POST|PUT|PATCH|DELETE)\s*\)' + _HANDLER,
)
_CLASS_MAPPING = re.compile(r'@RequestMapping\(\s*(?:(?:path|value)\s*=\s*)?"(/[^"\r\n]*)"\s*\)')
_FEIGN = re.compile(r'@FeignClient\(\s*name\s*=\s*"([\w.-]+)"')
_CONFIG_BINDING = re.compile(r'\$\{([\w.-]+)(?::[^}"\r\n]*)?\}')


def _java(path, text):
    facts = []
    # Strip ordinary comments without treating quoted URL text as a comment.
    comments_or_literals = re.compile(r'''"""[\s\S]*?"""|/(?:/[^\n]*|\*[\s\S]*?\*/)|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*' ''',
                                      re.VERBOSE)
    text = comments_or_literals.sub(
        lambda match: match[0] if match[0][0] in "\"'" and not match[0].startswith('"""')
        else "\n" * match[0].count("\n"), text,
    )
    service = _FEIGN.search(text)
    class_start = re.search(r"(?m)^\s*(?:public\s+)?(?:final\s+)?(?:class|interface)\s+\w+", text)
    header = text[:class_start.start()] if class_start else ""
    controller = re.search(r"(?m)^\s*@(RestController|Controller)\b", header)
    prefix = ""
    if "@RequestMapping" in header:
        class_mapping = _CLASS_MAPPING.search(header)
        if class_mapping is None:
            raise ValueError("unsupported class route mapping")
        prefix = class_mapping[1].rstrip("/")
    routes = [(match[1].upper(), match[2], match[3]) for match in _ROUTE.finditer(text)]
    routes.extend((match[2], match[1], match[3]) for match in _REQUEST_MAPPING.finditer(text))
    for method, route, symbol in routes:
        route = prefix + route
        if service:
            facts.append({"kind": "api.reference", "method": method, "path": route,
                          "symbol": symbol, "serviceKey": service[1]})
        elif controller:
            facts.append({"kind": "api.operation", "method": method, "path": route, "handler": symbol})
    for declaration in re.finditer(r"(?m)^\s*@(Value|FeignClient)\([^\r\n]*", text):
        facts.extend({"kind": "config.binding", "name": key, "binding": declaration[1]}
                     for key in _CONFIG_BINDING.findall(declaration[0]))
    if controller or service:
        declarations = re.findall(r"(?m)^\s*@(?:Request|Get|Post|Put|Patch|Delete|Head|Options|Trace)Mapping\b", text)
        class_mapping_count = int("@RequestMapping" in header)
        if len(declarations) > len(routes) + class_mapping_count:
            raise PartialInspection(facts, "UNSUPPORTED_ROUTE_DECLARATION")
    return facts


def _typescript(path, text):
    routers = re.findall(r"(?m)^\s*const\s+(\w+)\s*=\s*express\.Router\(\);", text)
    facts = []
    for name in routers:
        declarations = re.finditer(
            rf"""(?m)^\s*{name}\.(get|post|put|patch|delete)\(\s*['"](/[^'"\r\n]*)['"]\s*,\s*(\w+|\()""",
            text,
        )
        facts.extend({"kind": "api.operation", "method": match[1].upper(), "path": match[2],
                      "handler": match[3] if match[3] != "(" else f"inline:{name}.{match[1]}:{match[2]}"}
                     for match in declarations)
    return facts


def _python_source(path, text):
    tree = ast.parse(text)
    fastapi_names = {
        node.targets[0].id for node in tree.body
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
        and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name)
        and node.value.func.id == "FastAPI"
    }
    facts = []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if (isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute)
                    and isinstance(decorator.func.value, ast.Name) and decorator.func.value.id in fastapi_names
                    and decorator.func.attr in {"get", "post", "put", "patch", "delete"}
                    and decorator.args and isinstance(decorator.args[0], ast.Constant)
                    and isinstance(route := decorator.args[0].value, str) and route.startswith("/")):
                facts.append({"kind": "api.operation", "method": decorator.func.attr.upper(), "path": route,
                              "handler": node.name})
    return facts


def _python_project(path, text):
    if tomllib is None:
        raise ValueError("TOML parser unavailable")
    project = tomllib.loads(text).get("project", {})
    if not isinstance(project, dict) or not isinstance(project.get("dependencies", []), list):
        raise ValueError("invalid project metadata")
    return [{"kind": "dependency.python.declared", "requirement": dependency}
            for dependency in project.get("dependencies", []) if isinstance(dependency, str)]


BUILTINS = (
    Adapter("maven", "1", lambda path: path.name == "pom.xml", _maven),
    Adapter("node", "1", lambda path: path.name in {"package.json", "project.json"}, _node_metadata),
    Adapter("spring-properties", "1", lambda path: path.name.startswith("application") and path.suffix == ".properties", _properties),
    Adapter("github-actions", "1", lambda path: path.parts[:2] == (".github", "workflows") and path.suffix in {".yml", ".yaml"}, _workflow),
    Adapter("java-spring", "1", lambda path: path.suffix == ".java", _java),
    Adapter("typescript-express", "1", lambda path: path.suffix == ".ts", _typescript),
    Adapter("python-source", "1", lambda path: path.suffix == ".py", _python_source),
    Adapter("python-project", "1", lambda path: path.name == "pyproject.toml", _python_project),
)


def extract_snapshot(reader, *, adapters=BUILTINS, max_files=500, paths=None):
    """Run explicitly registered, trusted adapters and return candidate facts and coverage."""
    if type(max_files) is not int or not 1 <= max_files <= 10000:
        raise RegistryError("INVALID_BUDGET")
    adapter_ids = [adapter.id for adapter in adapters]
    if len(adapter_ids) != len(set(adapter_ids)):
        raise RegistryError("DUPLICATE_ADAPTER")
    registry = EvidenceRegistry()
    evidence = {}
    candidates = []
    coverage = []
    files = reader.inventory["files"]
    if paths is not None:
        selected = set(paths)
        files = [item for item in files if item["path"] in selected]
    for item in files[:max_files]:
        locator = Locator(item["path"])
        path = PurePosixPath(locator.path)
        matching = [adapter for adapter in adapters if adapter.matches(path)]
        if not matching:
            coverage.append({"path": locator.path, "state": "UNSUPPORTED"})
            continue
        try:
            text = reader.read(locator)
        except RegistryError as error:
            if error.code != "UNSUPPORTED_FORMAT":
                raise
            coverage.append({"path": locator.path, "state": "UNSUPPORTED"})
            continue
        file_facts = {}
        for adapter in matching:
            try:
                facts = adapter.parse(path, text)
            except PartialInspection as error:
                facts = error.facts
                coverage.append({"path": locator.path, "state": "PARTIAL",
                                 "adapter": adapter.id, "reason": error.reason})
            except (ValueError, SyntaxError, ET.ParseError):
                coverage.append({"path": locator.path, "state": "UNSUPPORTED", "adapter": adapter.id})
                continue
            else:
                coverage.append({"path": locator.path, "state": "INSPECTED", "adapter": adapter.id})
            for fact in facts:
                candidate = file_facts.setdefault(_digest(fact), {**fact, "adapters": []})
                if adapter.id not in candidate["adapters"]:
                    candidate["adapters"].append(adapter.id)
        if file_facts:
            record = registry.record(reader, locator)
            evidence[record["id"]] = record
            for candidate in file_facts.values():
                contributors = sorted(candidate["adapters"])
                candidates.append({**candidate, "adapter": contributors[0], "adapters": contributors,
                                   "evidenceIds": [record["id"]]})
    return {
        "snapshotId": reader.snapshot_id, "candidates": candidates, "evidence": evidence,
        "coverage": coverage, "truncated": paths is not None or reader.inventory["truncated"] or len(files) > max_files,
        "adapterVersions": {adapter.id: adapter.version for adapter in adapters},
        "unsupportedCapabilities": ["helios"] if "helios" not in adapter_ids else [],
    }
