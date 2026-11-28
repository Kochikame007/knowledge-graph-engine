"""Identity and relationship validation for the V5 canonical model."""

from copy import deepcopy
import re


VERSION = "1.0"
ENTRY_POINTS = frozenset({"EntryPoint", "APIOperation"})
IMPLEMENTATION = frozenset({"Module", "EntryPointGroup", "CodeSymbol"}) | ENTRY_POINTS
OWNERS = frozenset({"AppCode", "Application", "Repository"}) | IMPLEMENTATION
KINDS = OWNERS | {
    "Enterprise", "Journey", "Discovery", "Invocation", "BusinessRule", "Policy", "Test",
    "ExternalReference", "DependencyPackage", "BuildDefinition", "ConfigurationKey", "Pipeline",
    "PipelineJob", "Artifact", "Environment",
}

# Each tuple contains allowed source and target kinds. None denotes any known kind.
RELATIONSHIPS = {
    "PARTICIPATES": (
        ({"Journey"}, {"Discovery"}),
        ({"Discovery"}, {"AppCode"}),
    ),
    "USES": (({"Journey"}, {"AppCode"}),),
    "RELEVANT_TO": (({"Application"}, {"Discovery"}),),
    "CONTAINS": (
        ({"Enterprise"}, {"Journey"}),
        ({"AppCode"}, {"AppCode", "Application", "Repository"}),
        ({"Repository"}, {"Application"}),
        ({"Repository", "Application"}, {"Module"}),
        ({"Repository", "Application", "Module"}, {"EntryPointGroup", "CodeSymbol"}),
    ),
    "EXPOSES": (({"Repository", "Application", "Module", "EntryPointGroup"}, ENTRY_POINTS),),
    "HANDLED_BY": ((ENTRY_POINTS, {"CodeSymbol"}),),
    "CALLS": (({"CodeSymbol"}, {"CodeSymbol"}),),
    "HAS_INVOCATION": (({"CodeSymbol"}, {"Invocation"}),),
    "INVOKES": (({"CodeSymbol", "Invocation"}, {"APIOperation", "ExternalReference"}),),
    "GOVERNED_BY": ((None, {"BusinessRule", "Policy"}),),
    "IMPLEMENTS": (({"CodeSymbol"}, {"BusinessRule", "Policy"}),),
    "COVERED_BY_TEST": ((ENTRY_POINTS | {"CodeSymbol", "BusinessRule"}, {"Test"}),),
    "CONFIGURED_BY": ((None, {"ConfigurationKey"}),),
    "DEPENDS_ON_LIBRARY": (({"Repository", "Application", "Module"}, {"DependencyPackage"}),),
    "BUILD_DEFINED_BY": (({"Repository", "Application", "Module"}, {"BuildDefinition"}),),
    "DELIVERED_BY": (({"Repository", "Application", "Module", "Artifact"}, {"Pipeline", "PipelineJob"}),),
    "PRODUCES": (({"BuildDefinition", "PipelineJob"}, {"Artifact"}),),
    "NEEDS": (({"PipelineJob"}, {"PipelineJob"}),),
    "READS_FROM": ((IMPLEMENTATION, {"ExternalReference", "ConfigurationKey", "Artifact"}),),
    "WRITES_TO": ((IMPLEMENTATION, {"ExternalReference", "Artifact"}),),
    "HAS_FALLBACK": ((IMPLEMENTATION | {"Invocation"}, {"CodeSymbol", "BusinessRule", "ExternalReference"}),),
}


class ModelError(ValueError):
    def __init__(self, code, item_id=None):
        super().__init__(code)
        self.code = code
        self.item_id = item_id


def _identifier(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9-]*:[A-Za-z0-9][A-Za-z0-9._:-]*", value)


def _indexed(items):
    result = {}
    spellings = set()
    for item in items:
        if not isinstance(item, dict) or not _identifier(item.get("id")):
            raise ModelError("INVALID_ID")
        item_id = item["id"]
        if item_id.casefold() in spellings:
            raise ModelError("DUPLICATE_ID", item_id)
        spellings.add(item_id.casefold())
        result[item_id] = deepcopy(item)
    return result


def _operation_key(item):
    attributes = item.get("properties", {})
    method, path = attributes.get("method"), attributes.get("path")
    version = attributes.get("version", "")
    if (not isinstance(method, str) or not re.fullmatch(r"[A-Z]+", method)
            or not isinstance(path, str) or not path.startswith("/") or path.startswith("//")
            or any(character.isspace() or character in "?#" for character in path)
            or not isinstance(version, str)):
        raise ModelError("INVALID_OPERATION", item["id"])
    return method, path, version


def _provider_identity(item):
    attributes = item.get("properties", {})
    host = attributes.get("providerHost")
    provider_id = attributes.get("providerId")
    if host is None and provider_id is None:
        return None
    if (not isinstance(host, str) or not re.fullmatch(r"[A-Za-z0-9.-]+", host)
            or not isinstance(provider_id, str) or not provider_id.strip()):
        raise ModelError("INVALID_PROVIDER_ID", item["id"])
    return host.casefold(), provider_id


def _check_concepts(concepts):
    semantic_ids = set()
    parents = {}
    for item_id, item in concepts.items():
        kind, owner_id = item.get("kind"), item.get("ownerId")
        if not isinstance(kind, str) or kind not in KINDS or not isinstance(item.get("properties", {}), dict):
            raise ModelError("INVALID_CONCEPT", item_id)
        if owner_id is not None:
            owner_kind = concepts.get(owner_id, {}).get("kind") if _identifier(owner_id) else None
            if not isinstance(owner_kind, str) or owner_kind not in OWNERS:
                raise ModelError("UNKNOWN_OWNER", item_id)
            parents.setdefault(owner_id, []).append(item_id)
        contribution_id = item.get("contributionId")
        if contribution_id is not None and (
            not _identifier(contribution_id) or concepts.get(contribution_id, {}).get("kind") != "Repository"
        ):
            raise ModelError("UNKNOWN_CONTRIBUTION", item_id)
        signature = None
        if kind == "APIOperation":
            provider_id = item.get("properties", {}).get("providerId", owner_id)
            provider_kind = concepts.get(provider_id, {}).get("kind") if _identifier(provider_id) else None
            if provider_kind not in ("Repository", "Application", "Module"):
                raise ModelError("UNKNOWN_PROVIDER", item_id)
            signature = (kind, provider_id, *_operation_key(item))
        elif kind == "Repository":
            if identity := _provider_identity(item):
                signature = (kind, *identity)
        if signature is not None:
            if signature in semantic_ids:
                raise ModelError("DUPLICATE_SEMANTIC_ID", item_id)
            semantic_ids.add(signature)
    return parents


def _check_owner_cycles(adjacency):
    # Kahn's algorithm keeps deeply nested valid graphs independent of recursion depth.
    indegree = {item_id: 0 for item_id in adjacency}
    for targets in adjacency.values():
        for target in targets:
            indegree[target] = indegree.get(target, 0) + 1
    ready = [item_id for item_id, count in indegree.items() if count == 0]
    for item_id in ready:
        for target in adjacency.get(item_id, []):
            indegree[target] -= 1
            if indegree[target] == 0:
                ready.append(target)
    if len(ready) != len(indegree):
        raise ModelError("CONTAINMENT_CYCLE")


def _check_assertions(concepts, assertions, containment):
    semantic_ids = set()
    for item_id, assertion in assertions.items():
        source, target = assertion.get("from"), assertion.get("to")
        relation = assertion.get("type")
        if not _identifier(source) or not _identifier(target) or source not in concepts or target not in concepts:
            raise ModelError("UNKNOWN_ENDPOINT", item_id)
        rules = RELATIONSHIPS.get(relation, ()) if isinstance(relation, str) else ()
        source_kind, target_kind = concepts[source]["kind"], concepts[target]["kind"]
        if not any((starts is None or source_kind in starts) and (ends is None or target_kind in ends)
                   for starts, ends in rules):
            raise ModelError("INVALID_RELATIONSHIP", item_id)
        if relation == "USES" and assertion.get("legacy") is not True:
            raise ModelError("LEGACY_APPROVAL_REQUIRED", item_id)
        if relation == "CONTAINS":
            containment.setdefault(source, []).append(target)
        contribution = assertion.get("contributionId")
        if contribution is not None and (
                not _identifier(contribution) or concepts.get(contribution, {}).get("kind") != "Repository"):
            raise ModelError("UNKNOWN_CONTRIBUTION", item_id)
        call_site = assertion.get("callSite")
        if call_site is not None and (
                relation not in {"CALLS", "INVOKES"} or not isinstance(call_site, str) or not call_site.strip()):
            raise ModelError("INVALID_CALL_SITE", item_id)
        if relation in {"CALLS", "INVOKES"} and (call_site is None or contribution is None):
            raise ModelError("CALL_SITE_REQUIRED", item_id)
        semantic_id = (source, relation, target, contribution, call_site)
        if semantic_id in semantic_ids:
            raise ModelError("DUPLICATE_ASSERTION", item_id)
        semantic_ids.add(semantic_id)
    _check_owner_cycles(containment)


def _check_bindings(concepts, bindings):
    reviewed = set()
    for binding_id, binding in bindings.items():
        ref_id, api_id = binding.get("referenceId"), binding.get("apiId")
        if not _identifier(ref_id) or concepts.get(ref_id, {}).get("kind") != "ExternalReference":
            raise ModelError("UNKNOWN_REFERENCE", binding_id)
        if (not _identifier(api_id) or concepts.get(api_id, {}).get("kind") != "APIOperation"
                or not _identifier(binding.get("approvalId"))):
            raise ModelError("INVALID_BINDING", binding_id)
        if ref_id in reviewed or _operation_key(concepts[ref_id]) != _operation_key(concepts[api_id]):
            raise ModelError("BINDING_CONFLICT", binding_id)
        reviewed.add(ref_id)


def build_model(concepts, assertions, *, aliases=(), bindings=(), tombstones=()):
    """Validate and copy canonical records. Unbound references remain explicit."""
    by_id, by_assertion, by_binding = _indexed(concepts), _indexed(assertions), _indexed(bindings)
    retired = _indexed(tombstones)
    if {item.casefold() for item in retired} & {item.casefold() for item in by_id}:
        raise ModelError("RETIRED_ID_REUSED")
    containment = _check_concepts(by_id)
    _check_assertions(by_id, by_assertion, containment)
    _check_bindings(by_id, by_binding)
    alias_map = {}
    taken = {item_id.casefold() for item_id in (*by_id, *retired)}
    for alias in aliases:
        if not isinstance(alias, dict):
            raise ModelError("INVALID_ALIAS")
        previous, current = alias.get("alias"), alias.get("conceptId")
        if (not _identifier(previous) or previous.casefold() in taken
                or not _identifier(current) or current not in by_id or not _identifier(alias.get("approvalId"))):
            raise ModelError("INVALID_ALIAS", previous)
        alias_map[previous] = deepcopy(alias)
        taken.add(previous.casefold())
    model = {
        "ontologyVersion": VERSION,
        "concepts": dict(sorted(by_id.items())),
        "assertions": dict(sorted(by_assertion.items())),
        "bindings": dict(sorted(by_binding.items())),
        "aliases": dict(sorted(alias_map.items())),
    }
    if retired:
        model["tombstones"] = dict(sorted(retired.items()))
    return model


def resolve_id(model, identifier):
    """Resolve a canonical ID or an approved alias."""
    if identifier in model["concepts"]:
        return identifier
    return model["aliases"].get(identifier, {}).get("conceptId")
