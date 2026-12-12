"""Bounded Maven and Spring witnesses from an already pinned local inventory."""

from pathlib import PurePosixPath
import re
from xml.etree.ElementTree import ParseError

from kge_v5.acquisition.build_delivery import _maven
from kge_v5.acquisition.java_spring import (
    _CLASS_MAPPING, _COMMENTS_OR_LITERALS, _DECLARED_TYPES, _JAVA_IMPORT, _JAVA_PACKAGE,
    _REQUEST_MAPPING, _ROUTE, _TYPE_DECLARATION, _java,
)
from kge_v5.acquisition.mechanisms import PartialInspection
from kge_v5.graph.reconcile import _declared_module_inventory, _module_endpoint_scopes
from kge_v5.sources.registry import RegistryError
from kge_v5.sources.source import _portable_parts


_SPRING = "org.springframework.web.bind.annotation."
_CONTROLLER = re.compile(r"(?m)^[ \t]*@(RestController|Controller)\b")
_MAPPING = re.compile(r"@\s*((?:[\w.]+\.)?(?:Request|Get|Post|Put|Patch|Delete|Head|Options|Trace)Mapping)\b")
_PROTECTED = {"Controller", "RestController", "RequestMethod", "RequestMapping", "GetMapping",
              "PostMapping", "PutMapping", "PatchMapping", "DeleteMapping", "HeadMapping",
              "OptionsMapping", "TraceMapping"}
_LITERAL_PATH = re.compile(r'\(\s*(?:(?:path|value)\s*=\s*)?"(/[^"\\\r\n]*)"\s*(?=[,)])')
_METHOD_ARGUMENT = re.compile(r'\bmethod\s*=\s*RequestMethod\.(GET|POST|PUT|PATCH|DELETE)\s*(?=[,)])')
MAX_MAPPINGS = 256
MAX_FACTS = 10_000


def _blank(match):
    return re.sub(r"[^\r\n]", " ", match[0])


def _package(code):
    match = _JAVA_PACKAGE.match(code)
    return re.sub(r"\s+", "", match[1]) if match else None


def _spring_witnesses(path, source, shadowed):
    """Locate simple, direct class methods behind the existing literal recognizer."""
    text = _COMMENTS_OR_LITERALS.sub(lambda match: match[0] if match[0][0] in "\"'"
                                    and not match[0].startswith('"""') else _blank(match), source)
    code = _COMMENTS_OR_LITERALS.sub(_blank, source)
    mappings = list(_MAPPING.finditer(code))
    if len(mappings) > MAX_MAPPINGS:
        return [], [], [], "route_inventory_budget"
    package = _JAVA_PACKAGE.match(code)
    if not package or "\\u" in source:
        return [], [], [], "unsupported_java_authority" if mappings else "no_supported_route"
    position = package.end()
    imports = set()
    while match := _JAVA_IMPORT.match(code, position):
        position = match.end()
        name = re.sub(r"\s+", "", match[2])
        if match[1] and name.rpartition(".")[2] in _PROTECTED | {"*"}:
            return [], [], [], "unsupported_java_authority"
        if not match[1]:
            imports.add(name)
    declaration = _TYPE_DECLARATION.search(code, position)
    if not declaration or not (controller := _CONTROLLER.search(code, position, declaration.start())):
        unsupported = bool(re.search(r"@\s*(?:[\w.]+\.)?(?:RestController|Controller)\b", code))
        return [], [], [], "unsupported_controller" if unsupported else "no_supported_route"
    if not re.search(r"\bclass\s", declaration[0]) or shadowed:
        return [], [], [], "unsupported_java_authority"

    def trusted(name):
        expected = "org.springframework.stereotype.Controller" if name == "Controller" else _SPRING + name
        explicit = {item for item in imports if item.rpartition(".")[2] == name}
        return (explicit == {expected} if explicit else
                name != "Controller" and {item for item in imports if item.endswith(".*")} == {_SPRING + "*"})

    if not trusted(controller[1]):
        return [], [], [], "unsupported_java_authority"
    try:
        found, partial = _java(path, source), False
    except PartialInspection as error:
        found, partial = error.facts, True
    except ValueError:
        return [], [], [], "unsupported_route"
    facts = [fact for fact in found if fact["kind"] == "api.operation" and fact.get("handler")]
    header = text[position:declaration.start()]
    class_mapping = _CLASS_MAPPING.search(header)
    header_mappings = list(_MAPPING.finditer(code, position, declaration.start()))
    if header_mappings and (len(header_mappings) != 1 or not class_mapping or not trusted("RequestMapping")
                            or header_mappings[0].start() != position + class_mapping.start()):
        return [], [], [], "unsupported_route"
    prefix = class_mapping[1].rstrip("/") if class_mapping else ""
    if class_mapping and any(character in prefix for character in ("$", "\\", "*")):
        return [], [], [], "unsupported_route"
    witnesses = {}
    partial = partial or len(facts) + len(header_mappings) != len(mappings)
    start_body = code.find("{", declaration.end())
    if start_body < 0:
        return [], [], [], "unsupported_controller"
    # A recognizable literal declaration may compete even if its handler
    # syntax cannot qualify for output, or another annotation shares its line.
    candidates = []
    for annotation in mappings:
        if annotation.start() <= start_body:
            continue
        name = annotation[1].rpartition(".")[2]
        if "Mapping" not in name or not trusted(name) and annotation[1] != _SPRING + name:
            continue
        attributes = text[annotation.end():annotation.end() + 1024]
        match = _LITERAL_PATH.match(attributes)
        if not match:
            continue
        verb = name.removesuffix("Mapping").upper()
        if name == "RequestMapping":
            args = attributes.partition(")")[0] + ")"
            method = _METHOD_ARGUMENT.search(args, match.end())
            verb = method[1] if method else None
        candidates.append((verb, prefix + match[1], annotation.start()))

    for pattern in (_ROUTE, _REQUEST_MAPPING):
        for match in pattern.finditer(text, start_body + 1):
            annotation = text.index("@", match.start(), match.end())
            if code[annotation] != "@":
                continue
            before = code[start_body:annotation]
            if before.count("{") - before.count("}") != 1:
                continue
            if pattern is _ROUTE:
                verb, literal, symbol = match.groups()
                if not trusted(verb + "Mapping"):
                    continue
            else:
                literal, verb, symbol = match.groups()
                if not trusted("RequestMapping") or not trusted("RequestMethod"):
                    continue
            if literal and any(character in literal for character in ("$", "\\", "*")):
                continue
            route = (prefix + ("/" + literal.lstrip("/") if literal else "")) or "/"
            remainder = re.match(r"[^(){};]*\)\s*(?:throws\s+[\w., ]+)?\{", code[match.end():])
            if not remainder:
                continue
            key = verb.upper(), route, symbol
            witnesses.setdefault(key, []).append((annotation, match.end() + remainder.end()))
    accepted = []
    controller_anchor = ((position + class_mapping.start()) if class_mapping else controller.start())
    for fact in facts:
        matches = witnesses.get((fact["method"], fact["path"], fact["handler"]), ())
        if len(matches) != 1 or fact.get("competingHandlerDeclaration"):
            partial = True
            continue
        accepted.append((fact, [(controller_anchor, declaration.end()), matches[0]]))
    return facts, accepted, candidates, "unsupported_route" if partial else "inspected"


def _literal_module(value):
    if "$" in value:
        return False
    try:
        _portable_parts(value.encode(), {})
    except RegistryError:
        return False
    return True


def extract(texts, coverage, cite):
    facts, verified, projects, evidence, shadows, inventories = [], {}, {}, {}, set(), {}
    for path, source in texts.items():
        if coverage[path]["category"] == "java":
            code = _COMMENTS_OR_LITERALS.sub(_blank, source)
            if _PROTECTED.intersection(_DECLARED_TYPES.findall(code)):
                shadows.add(_package(code))

    def record(path, fact, spans, adapter):
        if len(facts) >= MAX_FACTS:
            raise RegistryError("JAVA_GRAPH_BUDGET_EXCEEDED")
        ids = []
        for span in spans:
            loc = cite(path, span)
            evidence[loc["id"]] = loc
            ids.append(loc["id"])
        facts.append({**fact, "adapter": adapter, "evidenceIds": sorted(set(ids))})
        return len(facts) - 1

    for path, source in texts.items():
        if coverage[path]["category"] == "maven":
            try:
                project = next((fact for fact in _maven(path, source, literal_modules=True)
                                if fact["kind"] == "build.maven-project"), None)
            except (ValueError, ParseError):
                project = None
            if project is None:
                coverage[path]["outcome"] = "unsupported_manifest"
                continue
            literal = [value for value in project["modules"] if _literal_module(value)]
            if len(literal) != len(project["modules"]):
                coverage[path]["outcome"] = "unsupported_module_declaration"
            project["modules"] = literal
            projects[PurePosixPath(path).parent] = record(path, project, [None], "maven")
        else:
            code = _COMMENTS_OR_LITERALS.sub(_blank, source)
            java_facts, witnesses, candidates, outcome = _spring_witnesses(path, source, _package(code) in shadows)
            coverage[path]["outcome"] = outcome
            inventories[path] = candidates
            for fact in java_facts:
                spans = next((spans for candidate, spans in witnesses if candidate is fact), None)
                index = record(path, fact, spans or [None], "java-spring")
                if spans:
                    verified[index] = path, spans[-1][0]

    boundaries, parents = _declared_module_inventory(facts, evidence)
    # A nearest tracked but unreadable or unproved POM is still a boundary.
    for path, details in coverage.items():
        if details["category"] == "maven" and path != "pom.xml":
            boundaries.setdefault(PurePosixPath(path).parent, None)
    scopes, unresolved, conflicts, _, _ = _module_endpoint_scopes(facts, evidence, boundaries)
    def owner(path):
        return next((parent for parent in PurePosixPath(path).parents if parent in boundaries), None)

    incomplete = set()
    for path, details in coverage.items():
        if (details["eligible"] and details["category"] == "java"
                and (path not in texts or details["outcome"] == "route_inventory_budget")):
            incomplete.add(owner(path))
    competitors = {}
    for path, candidates in inventories.items():
        scope = owner(path)
        for verb, route, offset in candidates:
            competitors.setdefault((scope, verb, route), set()).add((path, offset))
    endpoints = {}
    for index, (path, offset) in verified.items():
        fact = facts[index]
        scope = scopes.get(index)
        key = scope, fact["method"], fact["path"], fact.get("version", "")
        rival = (competitors.get(key[:3], set()) | competitors.get((scope, None, fact["path"]), set()))
        if index in unresolved or scope is None:
            coverage[path]["outcome"] = "unresolved_owner"
        elif scope in incomplete:
            coverage[path]["outcome"] = "incomplete_module_inventory"
        elif key in conflicts or rival - {(path, offset)}:
            coverage[path]["outcome"] = "ambiguous_handler"
            conflicts.add(key)
        else:
            endpoints[key] = index
    return facts, evidence, projects, boundaries, parents, endpoints, conflicts
