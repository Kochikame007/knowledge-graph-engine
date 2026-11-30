"""Offline admission of the bounded direct GET into the verified conditional graph."""

from copy import deepcopy
from pathlib import PurePosixPath
import re

from kge_v5.acquisition.java_spring import (
    _CLASS_MAPPING, _COMMENTS_OR_LITERALS, _DECLARED_TYPES, _JAVA_ANNOTATION_TOKENS, _JAVA_IMPORT, _JAVA_NAME, _JAVA_PACKAGE,
    _REQUEST_MAPPING, _ROUTE, _SPRING_ANNOTATIONS, _TYPE_DECLARATION, _java,
)
from kge_v5.acquisition.mechanisms import PartialInspection
from kge_v5.graph.conditional_http import split_literal_get
from kge_v5.proof.direct_angular_http import prove_direct_get
from kge_v5.sources.evidence import EvidenceRegistry, Locator
from kge_v5.sources.registry import RegistryError


_ANNOTATIONS = {"GetMapping", "RequestMapping", "RestController", "PathVariable"}
_SLOT_NAMES = _ANNOTATIONS | {"String"}
_TYPE_NAME = rf"{_JAVA_NAME}(?: \. {_JAVA_NAME})*"
_MODIFIERS = {"abstract", "default", "final", "native", "private", "protected", "public", "static",
              "strictfp", "synchronized", "transient", "volatile"}
_DETAIL = re.compile(
    rf'@ GetMapping \( "(/\{{[A-Za-z_][A-Za-z0-9_-]*\}})" \) '
    rf'public (?P<result>{_TYPE_NAME}(?: < {_TYPE_NAME}(?: , {_TYPE_NAME})* >)?) '
    rf'(?P<handler>{_JAVA_NAME}) \( @ PathVariable \( "(?P<variable>[A-Za-z_][A-Za-z0-9_-]*)" \) '
    rf'String {_JAVA_NAME} \) \{{'
)


def _blank(match):
    return re.sub(r"[^\n]", " ", match[0])


def _java_code(source):
    return _COMMENTS_OR_LITERALS.sub(_blank, source)


def _ordinary_get_declarations(source, code, start):
    """Read each active GetMapping declaration through its method body opener."""
    tokens = []
    for token in _JAVA_ANNOTATION_TOKENS.finditer(source, start):
        if token.lastgroup == "unsupported":
            return
        if token.lastgroup != "trivia":
            tokens.append(token)
    for index, marker in enumerate(tokens[:-1]):
        if (marker[0] != "@" or tokens[index + 1][0] != "GetMapping"
                or index == 0 or tokens[index - 1][0] not in {"{", "}", ";"}):
            continue
        prefix = code[start:marker.start()]
        if prefix.count("{") - prefix.count("}") != 1:
            continue
        declaration = []
        for cursor in range(index, len(tokens)):
            value = tokens[cursor][0]
            declaration.append(value)
            if value in {"{", "}", ";"}:
                break
        match = _DETAIL.fullmatch(" ".join(declaration))
        if match and _MODIFIERS.isdisjoint(match["result"].split()):
            yield match


def _get_inventory_count(source):
    """Count supported executable GET sites, or withhold on an unmatched annotation."""
    if "\\u" in source or "[REDACTED]" in source:
        return None
    tokens = []
    for token in _JAVA_ANNOTATION_TOKENS.finditer(source):
        if token.lastgroup == "unsupported":
            return None
        if token.lastgroup != "trivia":
            tokens.append(token)
    active = set()
    for index, marker in enumerate(tokens[:-1]):
        if marker[0] != "@":
            continue
        tail = index + 1
        while tail + 2 < len(tokens) and tokens[tail + 1][0] == ".":
            tail += 2
        name = tokens[tail][0]
        if name == "interface":
            return None  # Composed source annotations may define additional GETs.
        if name in {"GetMapping", "RequestMapping"}:
            active.add(marker.start())
    if not active:
        return 0

    text = _COMMENTS_OR_LITERALS.sub(
        lambda match: _blank(match) if match[0].startswith(("/", '"""')) else match[0], source)
    declarations = list(_TYPE_DECLARATION.finditer(text))
    if not declarations:
        return None
    header_end = declarations[0].start()
    routes_end = declarations[1].start() if len(declarations) > 1 else len(text)
    recognized = {match.start() for match in _CLASS_MAPPING.finditer(text, 0, header_end)}
    if len(recognized) > 1:
        return None
    shortcuts = [match for match in _ROUTE.finditer(text, 0, routes_end) if match[1] == "Get"]
    requests = list(_REQUEST_MAPPING.finditer(text, 0, routes_end))
    recognized.update(text.index("@", match.start(), match.end()) for match in (*shortcuts, *requests))
    if recognized == active:
        return len(shortcuts) + sum(match[2] == "GET" for match in requests)


def _spring_get_declaration(source, fact):
    """Return the package of a fully visible, supported Spring GET declaration."""
    if (fact.get("kind") != "api.operation" or fact.get("method") != "GET"
            or fact.get("routeOwnerKind") != "controller" or fact.get("version", "")
            or not (route := split_literal_get(fact.get("path"), "provider"))):
        return None
    text = _COMMENTS_OR_LITERALS.sub(lambda match: _blank(match) if match[0].startswith("/") else match[0], source)
    code = _java_code(source)
    package = _JAVA_PACKAGE.match(code)
    owner = _TYPE_DECLARATION.search(code)
    if not package or not owner or len(_DECLARED_TYPES.findall(code)) != 1 or "\\u" in source:
        return None
    name = re.sub(r"\s+", "", package[1])
    if f"{name}.{owner[1]}" != fact.get("routeOwner"):
        return None
    # Inherited member types and controller type parameters can shadow String.
    if not re.match(r"\s*\{", code[owner.end():]):
        return None
    imports = []
    position = package.end()
    while match := _JAVA_IMPORT.match(code, position):
        imports.append((bool(match[1]), re.sub(r"\s+", "", match[2])))
        position = match.end()
    for simple in _ANNOTATIONS:
        if [(static, imported) for static, imported in imports if imported.rpartition(".")[2] == simple] != [
                (False, _SPRING_ANNOTATIONS + simple)]:
            return None
    string_imports = [item for item in imports if item[1].rpartition(".")[2] == "String"]
    if (string_imports not in ([], [(False, "java.lang.String")])
            or any(imported.endswith(".*") and (static or imported != "java.lang.*")
                   for static, imported in imports)
            or re.search(r"\bimport\b", code[position:owner.start()])):
        return None
    prefix = "/" + "/".join(route[0])
    class_routes = [match for match in re.compile(r'(?m)^[ \t]*@RequestMapping\(\s*"([^"\n]+)"\s*\)[ \t]*$')
                    .finditer(text, position, owner.start())
                    if code[match.start():match.end()].lstrip().startswith("@RequestMapping")]
    header = code[position:owner.start()]
    if ("[REDACTED]" in text[:owner.end()]
            or len(re.findall(r"(?m)^\s*@RestController\s*$", header)) != 1
            or len(re.findall(r"@\s*RequestMapping\b", header)) != 1
            or len(class_routes) != 1 or class_routes[0][1] != prefix):
        return None
    matches = [match for match in _ordinary_get_declarations(source, code, owner.end())
               if match["handler"] == fact["handler"] and match[1] == "/{" + route[1] + "}"
               and match["variable"] == route[1]]
    return name if len(matches) == 1 else None


def spring_get_slot(source, fact, package_sources):
    """Narrow eligibility check over an existing Spring operation fact."""
    if "[REDACTED]" in source or not (name := _spring_get_declaration(source, fact)):
        return False
    owner_present = False
    for other in package_sources:
        owner_present |= other == source
        if "\\u" in other or "[REDACTED]" in other:
            return False
        other_code = _java_code(other)
        other_package = _JAVA_PACKAGE.match(other_code)
        if other_package and re.sub(r"\s+", "", other_package[1]) == name and _SLOT_NAMES.intersection(
                _DECLARED_TYPES.findall(other_code)):
            return False
    return owner_present


def _spring_get_observations(sources):
    """Account for every active GET before graph deduplication."""
    observed = {}
    for path, source in sources.items():
        expected = _get_inventory_count(source)
        if expected is None:
            return None
        try:
            facts = _java(PurePosixPath(path), source)
        except (PartialInspection, ValueError):
            return None
        gets = [fact for fact in facts if fact.get("kind") == "api.operation" and fact.get("method") == "GET"]
        if len(gets) != expected:
            return None
        for fact in gets:
            key = fact["path"], fact.get("version", "")
            observed.setdefault(key, []).append(path)
    return observed


def _verified_extraction(reader, extraction, ledger):
    scope = reader._scope
    receipt = ledger.check_extraction(extraction, scope.repository_id)
    if (receipt["snapshotId"], receipt["commit"], receipt["registryRevision"]) != (
            reader.snapshot_id, scope.commit, scope.registry_revision):
        raise RegistryError("VERIFICATION_MISMATCH")
    reader.authorize()


def _seal(reader, extraction, ledger):
    extraction["receiptId"] = ledger._attest_extraction({key: value for key, value in extraction.items()
                                                          if key != "receiptId"}, reader._scope)
    return extraction


def admit_direct_angular_get(reader, extraction, ledger, path):
    """Admit one source-approved complete TypeScript service for offline proof."""
    _verified_extraction(reader, extraction, ledger)
    if not isinstance(path, str) or not path.endswith(".ts"):
        raise RegistryError("INVALID_LOCATOR")
    registry = EvidenceRegistry()
    source = reader.read(Locator(path))
    proof = prove_direct_get(source)
    if not proof:
        return extraction
    marker = proof.fact(path)
    if any(fact.get("callSite") == marker["callSite"] for fact in extraction["candidates"]):
        raise RegistryError("VERIFICATION_MISMATCH")
    result = deepcopy(extraction)
    records = [registry.record(reader, Locator(path)), registry.record(reader, Locator(path, proof.call_line, proof.call_line))]
    result["evidence"].update({record["id"]: record for record in records})
    result["candidates"].append({**marker, "evidenceIds": sorted(record["id"] for record in records)})
    return _seal(reader, result, ledger)


def admit_spring_get_slots(reader, extraction, ledger):
    """Keep only existing Spring facts with complete bounded Java authority."""
    _verified_extraction(reader, extraction, ledger)
    files = [item for item in reader.inventory["files"] if item["path"].endswith(".java")]
    if (reader.inventory["truncated"]
            or reader.inventory.get("excludedCount", 0) and not reader.has_reviewed_java_inventory()
            or len(files) > 128 or sum(item["bytes"] for item in files) > 2 * 1024 * 1024):
        return extraction
    inspected = {row["path"] for row in extraction["coverage"] if row["state"] == "INSPECTED"}
    if any(item["path"] not in inspected for item in files):
        return extraction
    result = deepcopy(extraction)
    candidates = [fact for fact in result["candidates"] if fact.get("kind") == "api.operation" and fact.get("method") == "GET"]
    if reader.has_reviewed_java_inventory():
        requests = []
        for fact in candidates:
            evidence = [extraction["evidence"][key] for key in fact["evidenceIds"]]
            whole = {row["path"] for row in evidence if row["startLine"] is None and row["endLine"] is None}
            path = next(iter(whole)) if len(whole) == 1 and whole == {row["path"] for row in evidence} else None
            requests.append((path, fact))
        verdicts = reader.reviewed_spring_get_slots(requests)
        proven = ((fact, path) for (path, fact), supported in zip(requests, verdicts, strict=True) if supported)
    else:
        sources = {item["path"]: reader.read(Locator(item["path"])) for item in files}
        observed = _spring_get_observations(sources)
        if observed is None:
            return extraction
        proven = ((fact, paths[0]) for fact in candidates
                  if len(paths := observed.get((fact["path"], fact.get("version", "")), ())) == 1
                  and spring_get_slot(sources[paths[0]], fact, sources.values()))
    registry = EvidenceRegistry()
    found = False
    for fact, path in proven:
        for key in fact["evidenceIds"]:
            evidence = extraction["evidence"][key]
            if evidence["path"] != path:
                raise RegistryError("VERIFICATION_MISMATCH")
            registry.read_verified(reader, evidence)
        fact["springGetSlot"] = True
        found = True
    return _seal(reader, result, ledger) if found else extraction
