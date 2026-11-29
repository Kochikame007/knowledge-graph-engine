"""Read declared HTTP contracts and join supported generated-interface evidence."""

import re
from pathlib import PurePosixPath


METHODS = frozenset({"get", "put", "post", "delete", "options", "head", "patch", "trace"})
_PATH = re.compile(r"/(?:[A-Za-z0-9~_.\-!$&'()*+,;=:@/%]|\{[A-Za-z0-9_.-]+\})*")
_IDENTIFIER = r"[A-Za-z][A-Za-z0-9]*"


def matches(path):
    return path.stem.casefold() in {"openapi", "swagger"} and path.suffix.casefold() in {".yaml", ".yml", ".json"}


def operations(document):
    """Extract paths and methods from the explicit top-level Paths Object."""
    if not isinstance(document, dict) or not re.fullmatch(r"3\.[0-2]\.\d+", str(document.get("openapi", ""))):
        raise ValueError("unsupported OpenAPI version")
    paths = document.get("paths")
    if not isinstance(paths, dict):
        raise ValueError("unsupported OpenAPI paths")
    facts, unsupported = [], 0
    for path, item in paths.items():
        if path.startswith("x-"):
            continue
        if (not _PATH.fullmatch(path) or path.startswith("//") or not isinstance(item, dict)
                or "$ref" in item or "<<" in item):
            unsupported += 1
            continue
        for method in METHODS & item.keys():
            definition = item[method]
            if (not isinstance(definition, dict) or "$ref" in definition or "<<" in definition
                    or not isinstance(definition.get("responses"), dict) or not definition["responses"]):
                unsupported += 1
                continue
            fact = {"kind": "api.contract-operation", "method": method.upper(), "path": path}
            operation_id, tags = definition.get("operationId"), definition.get("tags")
            if (isinstance(operation_id, str) and re.fullmatch(_IDENTIFIER, operation_id)
                    and isinstance(tags, list) and len(tags) == 1 and isinstance(tags[0], str)
                    and re.fullmatch(rf"{_IDENTIFIER}(?:-[A-Za-z0-9]+)*", tags[0])):
                tag_name = "".join(part[0].upper() + part[1:] for part in tags[0].split("-"))
                fact.update(operationId=operation_id, interface=tag_name + "Api")
            facts.append(fact)
    return sorted(facts, key=lambda fact: (fact["path"], fact["method"])), unsupported


def join_contracts(candidates, evidence):
    """Bind declarations only when spec, generator, and controller agree uniquely."""
    specifications = {}
    implementations = {}
    projects = {}
    for fact in candidates:
        if fact["kind"] not in {"api.contract-operation", "api.interface-implementation", "build.openapi-generator"}:
            continue
        path = PurePosixPath(evidence[fact["evidenceIds"][0]]["path"])
        if fact["kind"] == "api.contract-operation":
            specifications.setdefault(path, []).append(fact)
        elif fact["kind"] == "api.interface-implementation":
            implementations.setdefault(fact["interface"], []).append((path, fact))
        elif fact["kind"] == "build.openapi-generator":
            projects.setdefault(path.parent / fact["specification"], []).append((path.parent, fact))

    operations = []
    for spec, declarations in specifications.items():
        generators = projects.get(spec, [])
        operation_counts = {}
        for declaration in declarations:
            name = declaration.get("operationId")
            operation_counts[name] = operation_counts.get(name, 0) + 1
        for declaration in declarations:
            route = {**declaration, "kind": "api.operation", "declaredContract": True}
            name = declaration.get("operationId")
            if len(generators) == 1 and name and operation_counts[name] == 1:
                module, generator = generators[0]
                interface = generator["package"] + "." + declaration["interface"]
                matches = [item for path, item in implementations.get(interface, [])
                           if path.is_relative_to(module) and item["methods"].count(name) == 1]
                if len(matches) == 1:
                    controller = matches[0]
                    route.update(handler=name, routeOwner=controller["controller"],
                                 routeOwnerName=controller["controllerName"], routeOwnerKind="controller",
                                 controllerEvidenceIds=controller["evidenceIds"], routePrefix=controller["prefix"],
                                 evidenceIds=sorted(set(declaration["evidenceIds"] + generator["evidenceIds"]
                                                        + controller["evidenceIds"])))
            operations.append(route)
    return operations
