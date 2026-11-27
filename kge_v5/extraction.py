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
from kge_v5.yaml_subset import documents


@dataclass(frozen=True)
class Adapter:
    id: str
    version: str
    matches: Callable
    parse: Callable
    categories: tuple[str, ...] = ("extension",)


class PartialInspection(ValueError):
    def __init__(self, facts, reason, unresolved=1):
        super().__init__(reason)
        self.facts = facts
        self.reason = reason
        self.unresolved = unresolved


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
    fields = xml_fields(root, ("groupId", "artifactId", "version", "packaging"))
    if fields["artifactId"]:
        facts.append({"kind": "build.maven-project", **fields, "packaging": fields["packaging"] or "jar",
                      "packagingDeclared": fields["packaging"] is not None, "modules": [
            item.text.strip() for item in root.findall("modules/module") if item.text and item.text.strip()
        ]})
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
    if not fields["artifactId"]:
        raise PartialInspection(facts, "MAVEN_ARTIFACT_ID_UNAVAILABLE")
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
    unresolved = 0
    if path.name == "package.json":
        if isinstance(name := data.get("name"), str):
            facts.append({"kind": "build.npm-package", "name": name,
                          "declaredVersion": data.get("version") if isinstance(data.get("version"), str) else None})
        for field, kind in (("scripts", "build.npm-script"), ("engines", "build.npm-engine")):
            values = data.get(field, {})
            if not isinstance(values, dict):
                unresolved += 1
                continue
            for name, value in values.items():
                if isinstance(value, str):
                    facts.append({"kind": kind, "name": name, "value": _safe_definition(value)})
                else:
                    unresolved += 1
        for scope in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
            items = data.get(scope, {})
            if not isinstance(items, dict):
                unresolved += 1
                continue
            unresolved += sum(not isinstance(version, str) for version in items.values())
            facts.extend(
                {"kind": "dependency.npm.declared", "name": name, "range": version, "scope": scope}
                for name, version in items.items() if isinstance(version, str)
            )
    else:
        targets = data.get("targets", {})
        if not isinstance(targets, dict):
            raise ValueError("invalid project targets")
        for name, target in targets.items():
            if not isinstance(target, dict):
                unresolved += 1
                continue
            depends = target.get("dependsOn", [])
            configs = target.get("configurations", {})
            if not isinstance(depends, list) or any(not isinstance(value, str) for value in depends):
                depends, unresolved = [], unresolved + 1
            if not isinstance(configs, dict):
                configs, unresolved = {}, unresolved + 1
            facts.append({"kind": "build.project-target", "name": name,
                          "executor": target.get("executor") if isinstance(target.get("executor"), str) else None,
                          "dependsOn": depends, "configurations": sorted(configs),
                          "defaultConfiguration": target.get("defaultConfiguration")
                          if isinstance(target.get("defaultConfiguration"), str) else None})
    if unresolved:
        raise PartialInspection(facts, "UNSUPPORTED_NODE_METADATA", unresolved)
    return facts


_SENSITIVE_NAME = re.compile(r"password|passwd|secret|token|api[-_.]?key|credential", re.IGNORECASE)
_SECRET_REFERENCE = re.compile(r"\$\{\{\s*secrets\.[^}]+\}\}")


def _safe_definition(value):
    return _SECRET_REFERENCE.sub("[SECRET_REFERENCE]", value)


def _config_fact(name, value, profile):
    if _SENSITIVE_NAME.search(name):
        value = "[SECRET_REFERENCE]" if isinstance(value, str) and value.startswith("${") else "[REDACTED]"
    return {"kind": "config.declared", "name": name, "default": value, "profile": profile}


def _properties(path, text):
    profile = re.fullmatch(r"application(?:-([\w.-]+))?\.properties", path.name)
    facts = []
    unresolved = 0
    continued = False
    for line in text.splitlines():
        continuation = (len(line) - len(line.rstrip("\\"))) % 2
        if continued or continuation:
            unresolved += not continued
            continued = bool(continuation)
            continue
        if not line.strip() or line.lstrip().startswith(("#", "!")):
            continue
        declaration = re.fullmatch(r"\s*([\w.-]+)\s*[:=]\s*(.*?)\s*", line)
        if not declaration:
            unresolved += 1
            continue
        name, value = declaration.groups()
        facts.append(_config_fact(name, value, profile[1] if profile else None))
    if unresolved:
        raise PartialInspection(facts, "UNSUPPORTED_PROPERTY_DECLARATION", unresolved)
    return facts


def _spring_yaml(path, text):
    profile = re.fullmatch(r"application(?:-([\w.-]+))?\.ya?ml", path.name)
    facts = []
    unresolved = 0

    def flatten(mapping, prefix, active):
        nonlocal unresolved
        for key, value in mapping.items():
            name = ".".join((prefix, key)) if prefix else key
            if isinstance(value, dict):
                flatten(value, name, active)
            elif isinstance(value, str):
                if name not in {"spring.config.activate.on-profile", "spring.profiles"}:
                    facts.append(_config_fact(name, value, active))
            else:
                unresolved += 1

    try:
        for document in documents(text):
            active = profile[1] if profile else None
            spring = document.get("spring")
            if isinstance(spring, dict):
                config = spring.get("config")
                activation = config.get("activate") if isinstance(config, dict) else None
                selector = activation.get("on-profile") if isinstance(activation, dict) else spring.get("profiles")
                if selector:
                    if not isinstance(selector, str) or not re.fullmatch(r"[\w.-]+", selector):
                        unresolved += 1
                        continue
                    active = selector
            flatten(document, "", active)
    except ValueError:
        unresolved += 1
    if unresolved:
        raise PartialInspection(facts, "UNSUPPORTED_SPRING_YAML", unresolved)
    return facts


def _workflow(path, text):
    facts = []
    unresolved = 0
    job_id = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")
    try:
        records = list(documents(text))
    except ValueError:
        raise PartialInspection([], "UNSUPPORTED_WORKFLOW_YAML") from None
    if len(records) != 1 or not isinstance(jobs := records[0].get("jobs"), dict):
        raise PartialInspection([], "UNSUPPORTED_WORKFLOW_JOBS")
    workflow = records[0]
    trigger = workflow.get("on", [])
    triggers = list(trigger) if isinstance(trigger, (dict, list)) else [trigger]
    if any(not isinstance(event, str) or not job_id.fullmatch(event) for event in triggers):
        triggers, unresolved = [], unresolved + 1
    name = workflow.get("name") if isinstance(workflow.get("name"), str) else path.stem
    facts.append({"kind": "pipeline.workflow.declared", "name": name, "triggers": sorted(triggers)})
    for job, data in jobs.items():
        if not job_id.fullmatch(job) or not isinstance(data, dict):
            unresolved += 1
            continue
        needs = data.get("needs", [])
        needs = [needs] if isinstance(needs, str) else needs
        if not isinstance(needs, list) or any(not isinstance(dep, str) or not job_id.fullmatch(dep) for dep in needs):
            needs, unresolved = [], unresolved + 1
        fact = {"kind": "pipeline.job.declared", "name": job, "needs": needs}
        runner = data.get("runs-on")
        if isinstance(runner, str) and re.fullmatch(r"[\w.-]+", runner):
            fact["declaredRunner"] = [runner]
        elif isinstance(runner, list) and all(isinstance(label, str) and re.fullmatch(r"[\w.-]+", label)
                                             for label in runner):
            fact["declaredRunner"] = runner
        elif runner is not None:
            unresolved += 1
        if target := data.get("uses"):
            if isinstance(target, str) and re.fullmatch(r"[\w./@-]+", target):
                fact["reusableWorkflow"] = target
            else:
                unresolved += 1
        facts.append(fact)
        steps = data.get("steps", [])
        if not isinstance(steps, list):
            unresolved += 1
            continue
        for index, step in enumerate(steps):
            if not isinstance(step, dict):
                unresolved += 1
                continue
            label = step.get("name") if isinstance(step.get("name"), str) else str(index + 1)
            if isinstance(command := step.get("run"), str):
                facts.append({"kind": "pipeline.command.declared", "name": label, "job": job,
                              "step": index, "command": _safe_definition(command)})
            uses = step.get("uses")
            if isinstance(uses, str) and re.fullmatch(r"actions/upload-artifact@[\w.-]+", uses):
                options = step.get("with")
                artifact = options.get("name", "artifact") if isinstance(options, dict) else "artifact"
                location = options.get("path") if isinstance(options, dict) else None
                if (isinstance(artifact, str) and isinstance(location, str) and location
                        and "$" not in artifact and "$" not in location):
                    facts.append({"kind": "pipeline.artifact.declared", "name": artifact,
                                  "job": job, "step": index, "location": location})
                else:
                    unresolved += 1
    if unresolved:
        raise PartialInspection(facts, "UNSUPPORTED_WORKFLOW_DECLARATION", unresolved)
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
    declarations = list(re.finditer(
        r"(?m)^[ \t]*(?:public\s+)?(?:final\s+)?(?:class|interface)\s+(\w+)", text))
    class_start = declarations[0] if declarations else None
    header = text[:class_start.start()] if class_start else ""
    controller = re.search(r"(?m)^\s*@(RestController|Controller)\b", header)
    prefix = ""
    if "@RequestMapping" in header:
        class_mapping = _CLASS_MAPPING.search(header)
        if class_mapping is None:
            raise ValueError("unsupported class route mapping")
        prefix = class_mapping[1].rstrip("/")
    tail = text[:declarations[1].start()] if len(declarations) > 1 else text
    package = re.search(r"(?m)^\s*package\s+([\w.]+)\s*;", header)
    controller_name = class_start[1] if class_start else None
    qualified = package[1] + "." + controller_name if package and controller_name else controller_name
    routes = [(match[1].upper(), match[2], match[3]) for match in _ROUTE.finditer(tail)]
    routes.extend((match[2], match[1], match[3]) for match in _REQUEST_MAPPING.finditer(tail))
    for method, route, symbol in routes:
        route = prefix + route
        if service:
            facts.append({"kind": "api.reference", "method": method, "path": route,
                          "symbol": symbol, "serviceKey": service[1]})
        elif controller:
            facts.append({"kind": "api.operation", "method": method, "path": route, "handler": symbol,
                          "routeOwner": qualified, "routeOwnerName": controller_name,
                          "routeOwnerKind": "controller"})
    for declaration in re.finditer(r"(?m)^\s*@(Value|FeignClient)\(([^\r\n]*)", text):
        binding = declaration[1]
        pattern = (r'\s*@Value\(\s*"[^"]+"\s*\)\s+(?:(?:private|protected|public|final)\s+)*'
                   r'\w[\w.<>\[\]]*\s+(\w+)\s*(?:[;=])' if binding == "Value" else
                   r'\s*@FeignClient\([^\n]+\)\s+(?:public\s+)?interface\s+(\w+)')
        symbol = re.match(pattern, text[declaration.start():])
        facts.extend({"kind": "config.binding", "name": key, "binding": binding,
                      **({"symbol": symbol[1]} if symbol else {})}
                     for key in _CONFIG_BINDING.findall(declaration[2]))
    if controller or service:
        declarations = re.findall(r"(?m)^\s*@(?:Request|Get|Post|Put|Patch|Delete|Head|Options|Trace)Mapping\b", text)
        class_mapping_count = int("@RequestMapping" in header)
        if len(declarations) > len(routes) + class_mapping_count:
            raise PartialInspection(facts, "UNSUPPORTED_ROUTE_DECLARATION")
    return facts


def _typescript(path, text):
    tokens = re.compile(r"""(?s)//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`""")
    def mask(match):
        return re.sub(r"[^\n]", " ", match[0])

    code = tokens.sub(mask, text)
    text = tokens.sub(lambda match: mask(match) if match[0].startswith("/") else match[0], text)
    routers = re.findall(r"(?m)^\s*const\s+(\w+)\s*=\s*(?:express\.)?Router\(\s*\)\s*;?\s*$", code)
    declarations = re.finditer(r"""(?m)^const\s+(\w+)\s*=\s*(['"])(/[^'"\\\r\n]*)\2[ \t]*;?[ \t]*$""", text)
    constants = {match[1]: (match[3], match.end()) for match in declarations
                 if len(re.findall(rf"\b(?:const|let|var)\s+{re.escape(match[1])}\b", code)) == 1}
    facts = []
    unresolved = 0
    for name in sorted(set(routers)):
        methods = "get|post|put|patch|delete|head|options|all|use|route"
        for call in re.finditer(rf"(?<![\w.$]){re.escape(name)}\.(\b(?:{methods})\b)\s*\(", code):
            argument = re.match(r"""\s*(?:(['"])(/[^'"\\\r\n]*)\1|(\w+))\s*,\s*(\w+(?=\s*\))|\()""",
                                text[call.end():])
            route = None
            if argument:
                route, declared_before = constants.get(argument[3], (None, call.start()))
                route = argument[2] or (route if declared_before < call.start() else None)
            method = call[1]
            if not route or method in {"all", "use", "route"} or routers.count(name) != 1:
                unresolved += 1
                continue
            handler = argument[4]
            facts.append({"kind": "api.operation", "method": method.upper(), "path": route, "routeOwner": name,
                          "routeOwnerKind": "router",
                          "handler": handler if handler != "(" else f"inline:{name}.{method}:{route}"})
    facts, ambiguous = _unambiguous_routes(facts)
    unresolved += ambiguous
    unsupported = len(re.findall(r"\b(?:express\.)?Router\s*\(", code)) - len(routers)
    if not routers and re.search(r"""(?:from\s+|require\(\s*)['"]express['"]""", text):
        unsupported = max(1, unsupported)
    if unresolved or unsupported > 0:
        raise PartialInspection(facts, "UNSUPPORTED_EXPRESS_ROUTE_OR_ROUTER", unresolved + max(0, unsupported))
    return facts


def _unambiguous_routes(facts):
    groups = {}
    for fact in facts:
        group = groups.setdefault((fact["method"], fact["path"]), {})
        group[_digest(fact)] = fact
    return ([next(iter(group.values())) for group in groups.values() if len(group) == 1],
            sum(len(group) > 1 for group in groups.values()))


def _python_source(path, text):
    tree = ast.parse(text)
    methods = {"get", "post", "put", "patch", "delete", "head", "options", "trace"}
    constructors = {"FastAPI", "APIRouter"}
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "fastapi":
            constructors.update(alias.asname or alias.name for alias in node.names
                                if alias.name in {"FastAPI", "APIRouter"})
    aliases = {alias.asname or alias.name: alias.name for node in tree.body
               if isinstance(node, ast.ImportFrom) and node.module == "fastapi" for alias in node.names}
    declarations = {
        node.targets[0].id: node.value for node in tree.body
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
        and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name)
        and node.value.func.id in constructors
    }
    roots = {name for name, call in declarations.items()
             if aliases.get(call.func.id, call.func.id) == "FastAPI"}
    routers = declarations.keys() - roots
    route_prefixes = {name: [(None, "")] for name in roots}
    unresolved = 0

    def literal(node):
        return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None

    def prefix(call):
        if any(keyword.arg is None for keyword in call.keywords):
            return None
        node = next((keyword.value for keyword in call.keywords if keyword.arg == "prefix"), None)
        value = literal(node) if node is not None else ""
        return value if value == "" or value and value.startswith("/") and not value.endswith("/") else None

    direct_calls = {node.value for node in tree.body if isinstance(node, ast.Expr)}
    for call in ast.walk(tree):
        if (not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute)
                or call.func.attr != "include_router"):
            continue
        target = call.args[0] if call.args else None
        receiver = call.func.value
        if (call in direct_calls and isinstance(receiver, ast.Name) and receiver.id in roots
                and isinstance(target, ast.Name) and target.id in routers
                and (outer := prefix(call)) is not None and (inner := prefix(declarations[target.id])) is not None):
            route_prefixes.setdefault(target.id, []).append((call.lineno, outer + inner))
        else:
            unresolved += 1
    facts = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            function = decorator.func if isinstance(decorator, ast.Call) else decorator
            if (not isinstance(function, ast.Attribute)
                    or function.attr not in methods | {"api_route", "route", "websocket"}):
                continue
            owner = function.value.id if isinstance(function.value, ast.Name) else None
            if owner not in declarations and not declarations and "APIRouter" not in text and "FastAPI" not in text:
                continue
            route = literal(decorator.args[0]) if isinstance(decorator, ast.Call) and decorator.args else None
            prefixes = {base for line, base in route_prefixes.get(owner, ())
                        if line is None or line > node.end_lineno}
            if (node not in tree.body or function.attr not in methods or route is None or not route.startswith("/")
                    or not prefixes):
                unresolved += 1
                continue
            facts.extend({"kind": "api.operation", "method": function.attr.upper(), "path": base + route,
                          "routeOwner": owner, "routeOwnerKind": "router" if owner in routers else "application",
                          "handler": node.name} for base in sorted(prefixes))
    facts, ambiguous = _unambiguous_routes(facts)
    unresolved += ambiguous
    if unresolved:
        raise PartialInspection(facts, "UNRESOLVED_FASTAPI_DECLARATION_OR_MOUNT", unresolved)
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
    Adapter("maven", "2", lambda path: path.name == "pom.xml", _maven, ("build",)),
    Adapter("node", "2", lambda path: path.name in {"package.json", "project.json"}, _node_metadata, ("build",)),
    Adapter("spring-properties", "2", lambda path: path.name.startswith("application") and path.suffix == ".properties", _properties, ("configuration",)),
    Adapter("spring-yaml", "1", lambda path: bool(re.fullmatch(r"application(?:-[\w.-]+)?\.ya?ml", path.name)),
            _spring_yaml, ("configuration",)),
    Adapter("github-actions", "2", lambda path: path.parts[:2] == (".github", "workflows") and path.suffix in {".yml", ".yaml"}, _workflow, ("delivery",)),
    Adapter("java-spring", "3", lambda path: path.suffix == ".java", _java, ("api", "configuration")),
    Adapter("typescript-express", "3", lambda path: path.suffix == ".ts", _typescript, ("api",)),
    Adapter("python-source", "3", lambda path: path.suffix == ".py", _python_source, ("api",)),
    Adapter("python-project", "1", lambda path: path.name == "pyproject.toml", _python_project, ("build",)),
)


def _category(fact, adapter):
    prefix = fact["kind"].split(".", 1)[0]
    return {"api": "api", "build": "build", "dependency": "build",
            "config": "configuration", "pipeline": "delivery"}.get(prefix, adapter.categories[0])


def _fact_identity(fact):
    if fact["kind"] in {"api.operation", "api.reference"}:
        fields = ("method", "path", "version", "serviceKey")
    elif "name" in fact:
        fields = ("name", "profile", "scope")
    else:
        return _digest(fact)
    return _digest([fact["kind"], *(fact.get(field) for field in fields)])


def _coverage_item(path, state, *, adapter=None, reason=None, unresolved=0, facts=()):
    counts = {}
    for fact in facts:
        key = _category(fact, adapter)
        counts[key] = counts.get(key, 0) + 1
    return {"path": path, "state": state, "categories": sorted(set(adapter.categories) | counts.keys())
            if adapter else ["unclassified"], "recognized": counts, "unresolved": unresolved,
            **({"adapter": adapter.id} if adapter else {}), **({"reason": reason} if reason else {})}


def _coverage_totals(rows, *, exact):
    paths = {row["path"] for row in rows}
    inspected = {row["path"] for row in rows if row["state"] in {"INSPECTED", "PARTIAL"}}
    reasons = sorted({row["reason"] for row in rows if "reason" in row})
    return {
        "state": "partial" if reasons else "inspected" if inspected else "unknown",
        "eligibleUnits": len(paths) if exact and rows and all("adapter" in row for row in rows) else None,
        "knownUnits": len(paths),
        "inspectedUnits": len(inspected),
        "omittedUnits": len({row["path"] for row in rows if row["state"] == "OMITTED"}),
        "unresolvedUnits": len({row["path"] for row in rows if row["state"] in {"PARTIAL", "UNSUPPORTED", "FAILED"}}),
        "knownUnresolvedConstructs": sum(row["unresolved"] for row in rows),
        "recognizedConstructs": sum(sum(row["recognized"].values()) for row in rows),
        "reasons": reasons,
    }


def _coverage_report(inventory, rows, selected, missing, adapters, max_files, module_paths):
    exact = not inventory["truncated"]
    categories = sorted({category for adapter in adapters for category in adapter.categories}
                        | {category for row in rows for category in row["categories"]})

    def summarize(items):
        result = {}
        for category in categories:
            matching = [{**row, "recognized": {category: row["recognized"].get(category, 0)}}
                        for row in items if category in row["categories"]]
            stats = _coverage_totals(matching, exact=exact)
            if any(row["categories"] == ["unclassified"] for row in items):
                stats["eligibleUnits"] = None
            if not exact:
                stats["state"] = "partial"
                stats["reasons"] = sorted({*stats["reasons"], "INVENTORY_TRUNCATED"})
            result[category] = stats
        return result

    module_roots = {".", *module_paths, *(item["path"] for item in inventory.get("moduleCandidates", []))}
    module_rows = {root: [] for root in sorted(module_roots)}
    by_depth = sorted(module_rows, key=lambda root: (-len(PurePosixPath(root).parts), root))
    for row in rows:
        path = PurePosixPath(row["path"])
        root = next(root for root in by_depth if root == "." or PurePosixPath(root) in path.parents)
        module_rows[root].append(row)
    reasons = {row["reason"] for row in rows if "reason" in row}
    if not exact:
        reasons.add("INVENTORY_TRUNCATED")
    if selected is not None:
        reasons.add("SELECTIVE_INSPECTION")
    if missing:
        reasons.add("REQUESTED_PATH_UNAVAILABLE")
    if not rows:
        reasons.add("NO_INSPECTION_UNITS")
    return {
        "schemaVersion": 1,
        "adapterVersions": {adapter.id: adapter.version for adapter in adapters},
        "unsupportedCapabilities": [] if any(adapter.id == "helios" for adapter in adapters) else ["helios"],
        "inventory": {"state": "enumerated" if exact else "truncated",
                      "selection": "all" if selected is None else "selective",
                      "knownUnits": len(inventory["files"]), "excludedUnits": inventory.get("excludedCount", 0),
                      "unavailableRequestedUnits": len(missing), "maxFiles": max_files},
        "state": "partial" if reasons else "inspected", "reasons": sorted(reasons),
        "totals": _coverage_totals(rows, exact=exact),
        "categories": summarize(rows),
        "modules": {root: {"totals": _coverage_totals(items, exact=exact),
                           "categories": summarize(items)} for root, items in module_rows.items()},
    }


def extract_snapshot(reader, *, adapters=BUILTINS, max_files=500, paths=None, module_paths=(), ledger=None):
    """Run explicitly registered, trusted adapters and return candidate facts and coverage."""
    if type(max_files) is not int or not 1 <= max_files <= 10000:
        raise RegistryError("INVALID_BUDGET")
    adapters = sorted(adapters, key=lambda adapter: adapter.id)
    adapter_ids = [adapter.id for adapter in adapters]
    if len(adapter_ids) != len(set(adapter_ids)):
        raise RegistryError("DUPLICATE_ADAPTER")
    registry = EvidenceRegistry()
    evidence = {}
    candidates = []
    coverage = []
    files = reader.inventory["files"]
    selected = None if paths is None else {Locator(path).path for path in paths}
    module_paths = {"." if path == "." else Locator(path).path for path in module_paths}
    missing = set() if selected is None else selected - {item["path"] for item in files}
    attempted = 0
    for item in files:
        locator = Locator(item["path"])
        path = PurePosixPath(locator.path)
        matching = [adapter for adapter in adapters if adapter.matches(path)]
        omitted = ("OUTSIDE_SELECTION" if selected is not None and locator.path not in selected else
                   "FILE_BUDGET" if attempted >= max_files else None)
        if omitted:
            coverage.extend(_coverage_item(locator.path, "OMITTED", adapter=adapter, reason=omitted)
                            for adapter in (matching or [None]))
            continue
        attempted += 1
        if not matching:
            coverage.append(_coverage_item(locator.path, "UNSUPPORTED", reason="NO_ADAPTER"))
            continue
        try:
            text = reader.read(locator)
        except RegistryError as error:
            if error.code != "UNSUPPORTED_FORMAT":
                raise
            coverage.extend(_coverage_item(locator.path, "UNSUPPORTED", adapter=adapter,
                                           reason="UNSUPPORTED_SOURCE_FORMAT") for adapter in matching)
            continue
        file_facts = {}
        rows = []
        for adapter in matching:
            try:
                facts = list(adapter.parse(path, text))
            except PartialInspection as error:
                facts = list(error.facts)
                row = _coverage_item(locator.path, "PARTIAL", adapter=adapter,
                                     reason=error.reason, unresolved=error.unresolved)
            except (ValueError, SyntaxError, ET.ParseError):
                rows.append(_coverage_item(locator.path, "FAILED", adapter=adapter, reason="PARSER_REJECTED_INPUT"))
                continue
            else:
                row = _coverage_item(locator.path, "INSPECTED", adapter=adapter)
            rows.append(row)
            for fact in facts:
                candidate = file_facts.setdefault(_digest(fact), {**fact, "adapters": []})
                if adapter.id not in candidate["adapters"]:
                    candidate["adapters"].append(adapter.id)
        meanings = {}
        for key, candidate in file_facts.items():
            fact = {name: value for name, value in candidate.items() if name != "adapters"}
            meanings.setdefault(_fact_identity(fact), []).append(key)
        conflicts = [group for group in meanings.values() if len(group) > 1
                     and len({adapter for key in group for adapter in file_facts[key]["adapters"]}) > 1]
        conflicted = {key for group in conflicts for key in group}
        by_id = {row["adapter"]: row for row in rows}
        for key, candidate in file_facts.items():
            primary = candidate["adapters"][0]
            if key in conflicted:
                for adapter in candidate["adapters"]:
                    row = by_id[adapter]
                    row.update(state="PARTIAL", conflict="ADAPTER_DISAGREEMENT")
                continue
            row = by_id[primary]
            category = _category(candidate, next(adapter for adapter in matching if adapter.id == primary))
            row["categories"] = sorted({*row["categories"], category})
            row["recognized"][category] = row["recognized"].get(category, 0) + 1
        if conflicted:
            coverage.append({"path": locator.path, "state": "PARTIAL", "recognized": {},
                             "categories": sorted({category for row in rows if row.get("conflict")
                                                   for category in row["categories"]}),
                             "reason": "ADAPTER_DISAGREEMENT", "unresolved": len(conflicts)})
        coverage.extend(rows)
        for key in conflicted:
            del file_facts[key]
        if file_facts:
            record = registry.record(reader, locator)
            evidence[record["id"]] = record
            for candidate in file_facts.values():
                contributors = sorted(candidate["adapters"])
                candidates.append({**candidate, "adapter": contributors[0], "adapters": contributors,
                                   "evidenceIds": [record["id"]]})
    result = {
        "snapshotId": reader.snapshot_id, "candidates": candidates, "evidence": evidence,
        "engineeringSchemaVersion": 1,
        "entryGroupingVersion": 1,
        "coverage": coverage,
        "truncated": selected is not None or reader.inventory["truncated"] or len(files) > max_files,
        "coverageReport": _coverage_report(reader.inventory, coverage, selected, missing, adapters, max_files,
                                           module_paths),
        "adapterVersions": {adapter.id: adapter.version for adapter in adapters},
        "unsupportedCapabilities": ["helios"] if "helios" not in adapter_ids else [],
    }
    if ledger is not None:
        if ledger.enterprise != reader._scope.enterprise:
            raise RegistryError("INVALID_SCOPE")
        result["receiptId"] = ledger._attest_extraction(result, reader._scope)
    return result
