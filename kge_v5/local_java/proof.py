"""Bounded Maven and Spring witnesses from an already pinned local inventory."""

from pathlib import PurePosixPath
import re
from xml.etree.ElementTree import ParseError

from kge_v5.acquisition.build_delivery import _maven
from kge_v5.acquisition.java_spring import (
    _CLASS_MAPPING, _COMMENTS_OR_LITERALS, _DECLARED_TYPES, _JAVA_IMPORT, _JAVA_PACKAGE,
    _REQUEST_MAPPING, _ROUTE, _SPRING_METHODS, _TYPE_DECLARATION, _java,
)
from kge_v5.acquisition.mechanisms import PartialInspection
from kge_v5.graph.reconcile import _declared_module_inventory, _module_endpoint_scopes
from kge_v5.sources.registry import RegistryError
from kge_v5.sources.source import _portable_parts


_SPRING = "org.springframework.web.bind.annotation."
_CONTROLLER = re.compile(r"(?m)^[ \t]*@(RestController|Controller)\b")
_QUALIFIER = r"(?:[\w$]+\s*\.\s*)*"
_CONTROLLER_SITE = re.compile(rf"@\s*({_QUALIFIER}(?:RestController|Controller))\b")
_MAPPING = re.compile(rf"@\s*({_QUALIFIER}(?:Request|Get|Post|Put|Patch|Delete|Head|Options|Trace)Mapping)\b")
_INVENTORY_TYPE = re.compile(r"\b(?:class|interface|enum|record)\s+[\w$]+")
_PROTECTED = {"Controller", "RestController", "RequestMethod", "RequestMapping", "GetMapping",
              "PostMapping", "PutMapping", "PatchMapping", "DeleteMapping", "HeadMapping",
              "OptionsMapping", "TraceMapping"}
_LITERAL_PATH = re.compile(r'"([^"\\\s*?#$]*)"')
_METHOD_ARGUMENT = re.compile(rf"({_QUALIFIER}RequestMethod)\s*\.\s*([A-Z]+)")
_ARGUMENT = re.compile(r"([A-Za-z_]\w*)\s*=(.*)", re.DOTALL)
_MAX_ATTRIBUTES = 1024
MAX_MAPPINGS = 256
MAX_FACTS = 10_000


def _blank(match):
    return re.sub(r"[^\r\n]", " ", match[0])


def _package(code):
    match = _JAVA_PACKAGE.match(code)
    return re.sub(r"\s+", "", match[1]) if match else None


def _attributes(text, code, offset):
    """Read only this annotation's outer arguments, keeping value expressions opaque."""
    opening = re.match(r"\s*\(", code[offset:offset + _MAX_ATTRIBUTES])
    if not opening:
        return {} if code[offset:offset + _MAX_ATTRIBUTES].strip() else None
    start = offset + opening.end()
    stack = [")"]
    pairs = {"(": ")", "{": "}", "[": "]"}
    attributes = {}
    for position in range(start, min(offset + _MAX_ATTRIBUTES, len(code))):
        token = code[position]
        if token in pairs:
            stack.append(pairs[token])
        if token in ")}]":
            if stack.pop() != token:
                return None
        if not stack or len(stack) == 1 and token == ",":
            value = text[start:position].strip()
            if value:
                named = _ARGUMENT.fullmatch(value)
                key, expression = named.groups() if named else ("value", value)
                if key in attributes or not named and (attributes or stack):
                    return None
                attributes[key] = expression.strip()
            elif attributes or stack:
                return None
            if not stack:
                return attributes
            start = position + 1
    return None


def _choices(expression, parse):
    if not expression.startswith("{") or not expression.endswith("}"):
        value = parse(expression)
        return None if value is None else (value,)
    values = expression[1:-1]
    masked = _COMMENTS_OR_LITERALS.sub(_blank, values)
    positions = [-1, *(match.start() for match in re.finditer(",", masked)), len(values)]
    pieces = [values[left + 1:right].strip() for left, right in zip(positions, positions[1:])]
    if pieces[-1] == "":
        pieces.pop()
    parsed = tuple(parse(piece) for piece in pieces)
    return None if None in parsed else tuple(dict.fromkeys(parsed))


def _paths(attributes):
    if attributes is None or {"value", "path"} <= attributes.keys():
        return (None,)

    def literal(expression):
        match = _LITERAL_PATH.fullmatch(expression)
        if not match:
            return None
        return "/" + match[1].lstrip("/") if match[1] else ""

    choices = _choices(attributes.get("path", attributes.get("value", '""')), literal)
    return (None,) if choices is None else choices or ("",)


def _verbs(attributes, name, trusted):
    if name != "RequestMapping":
        return (name.removesuffix("Mapping").upper(),)
    if attributes is None:
        return (None,)
    if "method" not in attributes:
        return ()

    def literal(expression):
        match = _METHOD_ARGUMENT.fullmatch(expression)
        if match and match[2] in _SPRING_METHODS and trusted(match[1]):
            return match[2]
        return None

    choices = _choices(attributes["method"], literal)
    return (None,) if choices is None else choices


def _competition(text, code, sites, header, body, controller_sites, trusted):
    """Inventory possible overlaps without admitting another positive route grammar."""
    prefixes, class_verbs = ("",), ()
    header_sites = [site for site in sites if header <= site.start() < body and trusted(site[1])]
    if len(header_sites) == 1 and header_sites[0][1].split(".")[-1].strip() == "RequestMapping":
        attributes = _attributes(text, code, header_sites[0].end())
        prefixes = tuple(path.rstrip("/") if path is not None else None for path in _paths(attributes))
        class_verbs = _verbs(attributes, "RequestMapping", trusted)
    elif header_sites:
        prefixes, class_verbs = (None,), (None,)
    other_controllers = any(site.start() >= body for site in controller_sites)
    candidates, braces, depth, cursor = [], re.compile(r"[{}]"), 0, body
    closed = False
    for site in sites:
        if site.start() <= body:
            continue
        for brace in braces.finditer(code, cursor, site.start()):
            depth += 1 if brace[0] == "{" else -1
            closed |= depth == 0
        cursor = site.start()
        # The first controller's own members carry its known prefix. A later
        # or nested controller can compete even when its prefix is unproved.
        direct = depth == 1 and not closed
        if not trusted(site[1]) or not direct and not other_controllers:
            continue
        attributes = _attributes(text, code, site.end())
        name = re.sub(r"\s+", "", site[1]).rpartition(".")[2]
        verbs = _verbs(attributes, name, trusted)
        if direct:
            verbs = tuple(dict.fromkeys(verbs + class_verbs))
        candidates.append((verbs or (None,), prefixes if direct else (None,), _paths(attributes), site.start()))
    return candidates


def _spring_witnesses(path, source, shadowed):
    """Locate simple, direct class methods behind the existing literal recognizer."""
    text = _COMMENTS_OR_LITERALS.sub(lambda match: match[0] if match[0][0] in "\"'"
                                    and not match[0].startswith('"""') else _blank(match), source)
    code = _COMMENTS_OR_LITERALS.sub(_blank, source)
    mappings = list(_MAPPING.finditer(code))
    if len(mappings) > MAX_MAPPINGS:
        return [], [], [], "route_inventory_budget"
    package = _JAVA_PACKAGE.match(code)
    if re.search(r"\\u+[0-9a-fA-F]{4}", source):
        return [], [], [], "route_inventory_unresolved"
    position = package.end() if package else 0
    imports = set()
    ambiguous_static = set()
    while match := _JAVA_IMPORT.match(code, position):
        position = match.end()
        name = re.sub(r"\s+", "", match[2])
        if match[1] and name.rpartition(".")[2] in _PROTECTED | {"*"}:
            ambiguous_static.add(name.rpartition(".")[2])
        if not match[1]:
            imports.add(name)
    def trusted(spelling):
        qualifier, _, name = re.sub(r"\s+", "", spelling).rpartition(".")
        expected = "org.springframework.stereotype.Controller" if name == "Controller" else _SPRING + name
        if qualifier:
            return qualifier + "." + name == expected
        explicit = {item for item in imports if item.rpartition(".")[2] == name}
        if explicit:
            return explicit == {expected} and name not in ambiguous_static
        return (not ("*" in ambiguous_static or name in ambiguous_static) and name != "Controller"
                and {item for item in imports if item.endswith(".*")} == {_SPRING + "*"})

    declaration = _TYPE_DECLARATION.search(code, position)
    inventory_type = _INVENTORY_TYPE.search(code, position)
    controller_sites = [site for site in _CONTROLLER_SITE.finditer(code, position) if trusted(site[1])]
    inventory_body = code.find("{", inventory_type.end()) if inventory_type else -1
    if controller_sites and inventory_body >= 0:
        first = any(site.start() < inventory_type.start() for site in controller_sites)
        candidates = _competition(text, code, mappings, position, inventory_body, controller_sites, trusted)
        if not first:
            candidates = [(verbs, (None,), paths, offset) for verbs, _, paths, offset in candidates]
    elif controller_sites and mappings:
        return [], [], [], "route_inventory_unresolved"
    else:
        candidates = []
    if not declaration or not (controller := _CONTROLLER.search(code, position, declaration.start())):
        unsupported = bool(_CONTROLLER_SITE.search(code))
        return [], [], candidates, "unsupported_controller" if unsupported else "no_supported_route"
    if (not package or not re.search(r"\bclass\s", declaration[0]) or shadowed or ambiguous_static
            or not trusted(controller[1])):
        return [], [], candidates, "unsupported_java_authority"
    try:
        found, partial = _java(path, source), False
    except PartialInspection as error:
        found, partial = error.facts, True
    except ValueError:
        return [], [], candidates, "unsupported_route"
    facts = [fact for fact in found if fact["kind"] == "api.operation" and fact.get("handler")]
    header = text[position:declaration.start()]
    class_mapping = _CLASS_MAPPING.search(header)
    header_mappings = list(_MAPPING.finditer(code, position, declaration.start()))
    if header_mappings and (len(header_mappings) != 1 or not class_mapping or not trusted("RequestMapping")
                            or header_mappings[0].start() != position + class_mapping.start()):
        return [], [], candidates, "unsupported_route"
    prefix = class_mapping[1].rstrip("/") if class_mapping else ""
    if class_mapping and any(character in prefix for character in ("$", "\\", "*")):
        return [], [], candidates, "unsupported_route"
    witnesses = {}
    partial = partial or len(facts) + len(header_mappings) != len(mappings)
    start_body = code.find("{", declaration.end())
    if start_body < 0:
        return [], [], candidates, "unsupported_controller"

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
    controller_anchor = controller.start()
    if class_mapping:
        controller_anchor = min(controller_anchor, position + class_mapping.start())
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


def _overlap_key(prefix, suffix):
    if prefix is None:
        return ("suffix", suffix) if suffix else ("any", "")
    if suffix is None:
        return "prefix", prefix
    return "exact", prefix + suffix or "/"


def _route_keys(route):
    yield "any", ""
    yield "exact", route
    yield "prefix", route
    for delimiter in re.finditer("/", route):
        position = delimiter.start()
        yield "prefix", route[:position]
        yield "suffix", route[position:]


def extract(texts, coverage, cite, *, reactor_root=PurePosixPath(".")):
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

    boundaries, parents = _declared_module_inventory(facts, evidence, root=reactor_root)
    # A nearest tracked but unreadable or unproved POM is still a boundary.
    for path, details in coverage.items():
        if details["category"] == "maven" and PurePosixPath(path).parent != reactor_root:
            boundaries.setdefault(PurePosixPath(path).parent, None)
    scopes, unresolved, conflicts, _, _ = _module_endpoint_scopes(facts, evidence, boundaries)
    def owner(path):
        return next((parent for parent in PurePosixPath(path).parents if parent in boundaries), None)

    incomplete = set()
    for path, details in coverage.items():
        if (details["eligible"] and details["category"] == "java"
                and (path not in texts or details["outcome"] in {"route_inventory_budget",
                                                                "route_inventory_unresolved"})):
            incomplete.add(owner(path))
    competitors = {}
    candidate_count = 0
    for path, candidates in inventories.items():
        scope = owner(path)
        for verbs, prefixes, suffixes, offset in candidates:
            candidate_count += len(verbs) * len(prefixes) * len(suffixes)
            if candidate_count > MAX_FACTS:
                raise RegistryError("JAVA_GRAPH_BUDGET_EXCEEDED")
            for verb in verbs:
                for prefix in prefixes:
                    for suffix in suffixes:
                        kind, value = _overlap_key(prefix, suffix)
                        competitors.setdefault((scope, verb, kind, value), set()).add((path, offset))
    endpoints = {}
    for index, (path, offset) in verified.items():
        fact = facts[index]
        scope = scopes.get(index)
        key = scope, fact["method"], fact["path"], fact.get("version", "")
        rival = any(candidate != (path, offset)
                    for kind, value in _route_keys(fact["path"])
                    for verb in (fact["method"], None)
                    for candidate in competitors.get((scope, verb, kind, value), ()))
        if index in unresolved or scope is None:
            coverage[path]["outcome"] = "unresolved_owner"
        elif scope in incomplete:
            coverage[path]["outcome"] = "incomplete_module_inventory"
        elif key in conflicts or rival:
            coverage[path]["outcome"] = "ambiguous_handler"
            conflicts.add(key)
        else:
            endpoints[key] = index
    return facts, evidence, projects, boundaries, parents, endpoints, conflicts
