"""Static Node, Express and Angular declarations."""

import json
import re

from kge_v5.acquisition import angular
from kge_v5.acquisition.declaration_support import _json_object, _safe_definition, _unambiguous_routes
from kge_v5.sources.evidence import Locator
from kge_v5.acquisition.mechanisms import PartialInspection
from kge_v5.sources.registry import RegistryError


def _angular_config(path, text):
    try:
        workspace = json.loads(text, object_pairs_hook=_json_object)
    except RecursionError:
        raise ValueError("unsupported Angular configuration nesting") from None
    if not isinstance(workspace, dict) or not isinstance(workspace.get("projects"), dict):
        raise ValueError("expected an Angular workspace")
    facts = [{"kind": "build.angular-workspace"}]
    for project in workspace["projects"].values():
        if not isinstance(project, dict):
            raise ValueError("invalid Angular project")
        targets = project.get("architect", project.get("targets", {}))
        if not isinstance(targets, dict):
            raise ValueError("invalid Angular targets")
        build = targets.get("build", {})
        if not isinstance(build, dict) or not isinstance(build.get("configurations", {}), dict):
            raise ValueError("invalid Angular build configuration")
        for settings in [build.get("options", {}), *build.get("configurations", {}).values()]:
            if not isinstance(settings, dict) or not isinstance(settings.get("fileReplacements", []), list):
                raise ValueError("invalid Angular file replacements")
            for replacement in settings.get("fileReplacements", []):
                if not isinstance(replacement, dict):
                    raise ValueError("invalid Angular file replacement")
                try:
                    original = Locator(replacement.get("replace")).path
                    alternate = Locator(replacement.get("with")).path
                except RegistryError:
                    raise ValueError("invalid Angular replacement path") from None
                facts.append({"kind": "build.angular-replacement", "original": original, "alternate": alternate})
    return facts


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


def typescript_source_views(text):
    tokens = re.compile(r"""(?s)//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`""")
    def mask(match):
        return re.sub(r"[^\n]", " ", match[0])

    return (tokens.sub(lambda match: mask(match) if match[0].startswith("/") else match[0], text),
            tokens.sub(mask, text))


def _typescript(path, text):
    text, code = typescript_source_views(text)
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
    client_facts, client_unresolved = angular.parse(path, text, code)
    facts.extend(client_facts)
    unresolved += ambiguous
    unsupported = len(re.findall(r"\b(?:express\.)?Router\s*\(", code)) - len(routers)
    if not routers and re.search(r"""(?:from\s+|require\(\s*)['"]express['"]""", text):
        unsupported = max(1, unsupported)
    if unresolved or unsupported > 0:
        raise PartialInspection(facts, "UNSUPPORTED_EXPRESS_ROUTE_OR_ROUTER", unresolved + max(0, unsupported))
    if client_unresolved:
        raise PartialInspection(facts, "UNSUPPORTED_ANGULAR_HTTP_EXPRESSION", client_unresolved)
    return facts
