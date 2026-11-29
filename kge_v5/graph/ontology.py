"""Identity and relationship validation for the V5 canonical model."""

from copy import deepcopy
import re

from kge_v5.graph.conditional_http import KIND as CONDITIONAL_HTTP, VERSION as HTTP_VERSION, record_valid
from kge_v5.sources.registry import RegistryError, _digest
from kge_v5.semantic import (
    ASSETS, NEW_KINDS, SEMANTIC_VERSION, SHARED_VERSION, _attributes, asset_id, reference_key, target_key, valid_name,
)


VERSION = "1.0"
DEPLOYMENT_VERSION = "1.3"
DEPLOYMENT_VERSIONS = (DEPLOYMENT_VERSION, HTTP_VERSION)
SHARED_VERSIONS = (SHARED_VERSION, *DEPLOYMENT_VERSIONS)
VERIFIED_VERSIONS = (SEMANTIC_VERSION, *SHARED_VERSIONS)
DEPLOYMENT_KINDS = {"KubernetesDeployment", "KubernetesService"}
DEPLOYMENT_RELATIONSHIPS = {
    "DECLARED_IMAGE_OF": ("Artifact", "KubernetesDeployment"),
    "CONFIGURED_TARGET": ("Invocation", "KubernetesService"),
    "SELECTS_WORKLOAD": ("KubernetesService", "KubernetesDeployment"),
}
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
SEMANTIC_RELATIONSHIPS = {
    "CONTAINS": ({"Repository"}, {"InterfaceContract", "DataContract", "MessageChannel", "CodeSymbol"}),
    "DECLARES_OPERATION": ({"InterfaceContract"}, {"InterfaceOperation"}),
    "REQUEST_SCHEMA": ({"InterfaceOperation"}, {"DataContract"}),
    "RESPONSE_SCHEMA": ({"InterfaceOperation"}, {"DataContract"}),
    "IMPLEMENTS_OPERATION": ({"CodeSymbol"}, {"InterfaceOperation"}),
    "HAS_INVOCATION": ({"CodeSymbol"}, {"Invocation"}),
    "INVOKES": ({"Invocation"}, {"ExternalReference"}),
    "HAS_MESSAGE_INTERACTION": ({"CodeSymbol"}, {"MessageInteraction"}),
    "PUBLISHES_TO": ({"MessageInteraction"}, {"ExternalReference"}),
    "SUBSCRIBES_TO": ({"MessageInteraction"}, {"ExternalReference"}),
}
_ASSET_TYPES = {value: name for name, value in ASSETS.items()}
_SHARED_RELATIONSHIPS = {
    "CONTAINS": ({"Repository", "Module"}, SEMANTIC_RELATIONSHIPS["CONTAINS"][1]),
    "REQUEST_SCHEMA": ({"InterfaceOperation"}, {"DataContract", "ExternalReference"}),
    "RESPONSE_SCHEMA": ({"InterfaceOperation"}, {"DataContract", "ExternalReference"}),
    "IMPLEMENTS_OPERATION": ({"CodeSymbol"}, {"InterfaceOperation", "ExternalReference"}),
    "IMPORTS_CONTRACT": ({"CodeSymbol"}, {"ExternalReference"}),
    "GENERATED_FROM_CONTRACT": ({"CodeSymbol"}, {"ExternalReference"}),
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


def _check_semantic_concept(item, concepts):
    identity, kind, owner = item["id"], item["kind"], item.get("ownerId")
    properties, repo = item.get("properties", {}), item.get("contributionId")
    parent = concepts.get(owner, {})
    shared = item["semanticSchema"] == 2
    def valid_owner(key):
        scope = concepts.get(key, {})
        return key == repo or shared and scope.get("kind") == "Module" and scope.get("ownerId") == repo

    if not repo or not item.get("evidenceIds"):
        raise ModelError("INVALID_SEMANTIC_CONCEPT", identity)
    if kind in _ASSET_TYPES:
        semantic = _ASSET_TYPES[kind]
        technical_owner = parent.get("ownerId") if semantic == "operation" else owner
        if not valid_owner(technical_owner):
            raise ModelError("INVALID_SEMANTIC_OWNER", identity)
        try:
            _attributes(semantic, properties)
            if identity != asset_id(semantic, technical_owner, properties):
                raise ModelError("INVALID_SEMANTIC_ID", identity)
        except RegistryError:
            raise ModelError("INVALID_SEMANTIC_CONCEPT", identity) from None
        expected = asset_id("interface", technical_owner, properties) if semantic == "operation" else owner
        if semantic == "reference" and (owner != repo or properties["protocol"] == "schema" and not shared):
            raise ModelError("INVALID_SEMANTIC_OWNER", identity)
        if (owner != expected or semantic == "operation" and
                (parent.get("kind") != "InterfaceContract" or parent.get("contributionId") != repo
                 or set(properties) != {"namespace", "name", "version", "operation"})):
            raise ModelError("INVALID_SEMANTIC_OWNER", identity)
        return
    if kind == "CodeSymbol" and valid_owner(owner) and set(properties) == {"symbol"} and valid_name(properties["symbol"]):
        return
    if (kind in {"Invocation", "MessageInteraction"} and parent.get("kind") == "CodeSymbol"
            and (parent.get("semanticSchema") == item["semanticSchema"]
                 or shared and parent.get("semanticSchema") is None) and parent.get("contributionId") == repo):
        if (kind == "Invocation" and properties == {"protocol": "rpc"}
                or kind == "MessageInteraction" and set(properties) == {"protocol", "mode"}
                and properties["protocol"] == "message" and properties["mode"] in {"publish", "subscribe"}):
            return
    raise ModelError("INVALID_SEMANTIC_CONCEPT", identity)


def _check_concepts(concepts, version):
    semantic_ids = set()
    parents = {}
    for item_id, item in concepts.items():
        kind, owner_id = item.get("kind"), item.get("ownerId")
        typed = item.get("semanticSchema")
        if (not isinstance(kind, str) or kind not in KINDS | NEW_KINDS | DEPLOYMENT_KINDS
                or not isinstance(item.get("properties", {}), dict)
                or (typed is not None or kind in NEW_KINDS)
                and (type(typed) is not int or typed not in ((1, 2) if version in SHARED_VERSIONS else
                                                          (1,) if version == SEMANTIC_VERSION else ()))):
            raise ModelError("INVALID_CONCEPT", item_id)
        if owner_id is not None:
            owner_kind = concepts.get(owner_id, {}).get("kind") if _identifier(owner_id) else None
            if not isinstance(owner_kind, str) or owner_kind not in OWNERS | ({"InterfaceContract"} if typed else set()):
                raise ModelError("UNKNOWN_OWNER", item_id)
            parents.setdefault(owner_id, []).append(item_id)
        contribution_id = item.get("contributionId")
        if contribution_id is not None and (
            not _identifier(contribution_id) or concepts.get(contribution_id, {}).get("kind") != "Repository"
        ):
            raise ModelError("UNKNOWN_CONTRIBUTION", item_id)
        signature = None
        if typed:
            _check_semantic_concept(item, concepts)
        if kind in DEPLOYMENT_KINDS:
            properties = item.get("properties", {})
            if (version not in DEPLOYMENT_VERSIONS or typed is not None or not contribution_id
                    or set(properties) != {"claimClass", "manifestSet", "namespace", "resourceName"}
                    or properties["claimClass"] != "declared" or not item.get("evidenceIds")
                    or not _identifier(properties["manifestSet"])
                    or not _kubernetes_name(properties["resourceName"])
                    or properties["namespace"] is not None and not _kubernetes_name(properties["namespace"])
                    or item_id != deployment_resource_id(kind, contribution_id, properties)):
                raise ModelError("INVALID_DEPLOYMENT_CONCEPT", item_id)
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


def _check_semantic_assertion(assertion, source, target, version):
    relation = assertion["type"]
    if not isinstance(relation, str):
        raise ModelError("INVALID_SEMANTIC_RELATIONSHIP", assertion["id"])
    schema = assertion.get("semanticSchema")
    shared = schema == 2 and version in SHARED_VERSIONS
    rules = SEMANTIC_RELATIONSHIPS.get(relation, ((), ()))
    starts, ends = _SHARED_RELATIONSHIPS.get(relation, rules) if shared else rules
    repo = assertion.get("contributionId")
    scoped_source = (source["id"] == repo or shared and source["kind"] == "Module" and source.get("ownerId") == repo
                     if relation == "CONTAINS" else
                     source.get("contributionId") == repo and (source.get("semanticSchema") == schema
                     or shared and source["kind"] == "CodeSymbol" and source.get("semanticSchema") is None))
    if (not (shared or schema == 1 and version in VERIFIED_VERSIONS)
            or source["kind"] not in starts
            or target["kind"] not in ends or not repo or not assertion.get("evidenceIds")
            or target.get("semanticSchema") != schema or target.get("contributionId") != repo or not scoped_source):
        raise ModelError("INVALID_SEMANTIC_RELATIONSHIP", assertion["id"])
    if relation in {"CONTAINS", "DECLARES_OPERATION", "HAS_INVOCATION", "HAS_MESSAGE_INTERACTION"}:
        valid = target["ownerId"] == source["id"]
    elif relation in {"REQUEST_SCHEMA", "RESPONSE_SCHEMA"}:
        valid = (target["properties"]["protocol"] == "schema" if target["kind"] == "ExternalReference"
                 else source["properties"]["namespace"] == target["properties"]["namespace"])
    elif relation == "IMPLEMENTS_OPERATION" and target["kind"] == "ExternalReference":
        valid = target["properties"]["protocol"] == "rpc"
    elif relation == "INVOKES":
        valid = target["properties"]["protocol"] == "rpc"
    elif relation in {"PUBLISHES_TO", "SUBSCRIBES_TO"}:
        valid = (target["properties"]["protocol"] == "message" and source["properties"]["mode"]
                 == ("publish" if relation == "PUBLISHES_TO" else "subscribe"))
    else:
        valid = True
    if not valid:
        raise ModelError("INVALID_SEMANTIC_RELATIONSHIP", assertion["id"])


def _kubernetes_name(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", value))


def deployment_resource_id(kind, repository, properties):
    prefix = "k8s-deployment" if kind == "KubernetesDeployment" else "k8s-service"
    return prefix + ":" + _digest((repository, properties["manifestSet"], properties["namespace"],
                                    properties["resourceName"]))


def deployment_endpoint(edge):
    properties = edge.get("properties", {})
    return properties.get("protocol"), properties.get("port")


def _check_deployment_assertion(edge, source, target, version):
    relation = edge["type"]
    properties = edge.get("properties", {})
    repo = edge.get("contributionId")
    if (version not in DEPLOYMENT_VERSIONS or (source["kind"], target["kind"]) != DEPLOYMENT_RELATIONSHIPS[relation]
            or not repo or source.get("contributionId") != repo or target.get("contributionId") != repo
            or "semanticSchema" in edge or not edge.get("evidenceIds") or not isinstance(properties, dict)
            or properties.get("claimClass") != "declared"):
        raise ModelError("INVALID_DEPLOYMENT_RELATIONSHIP", edge["id"])
    if relation == "DECLARED_IMAGE_OF":
        valid = set(properties) == {"claimClass", "container"} and _kubernetes_name(properties["container"])
    else:
        protocol, port = deployment_endpoint(edge)
        valid = protocol == "TCP" and type(port) is int and 1 <= port <= 65535
        if relation == "CONFIGURED_TARGET":
            valid = (valid and set(properties) == {"claimClass", "port", "protocol", "environmentKey", "address"}
                     and source.get("semanticSchema") == 2 and source.get("properties") == {"protocol": "rpc"}
                     and isinstance(properties["environmentKey"], str)
                     and bool(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", properties["environmentKey"]))
                     and properties["address"] == f"{target['properties']['resourceName']}:{port}")
        else:
            target_port = properties.get("targetPort")
            valid = (valid and set(properties) == {"claimClass", "port", "protocol", "targetPort", "container"}
                     and type(target_port) is int and 1 <= target_port <= 65535
                     and _kubernetes_name(properties["container"])
                     and all(source["properties"][key] == target["properties"][key]
                             for key in ("manifestSet", "namespace")))
    if not valid:
        raise ModelError("INVALID_DEPLOYMENT_RELATIONSHIP", edge["id"])


def _check_assertions(concepts, assertions, containment, version):
    semantic_ids = set()
    typed_roles = set()
    for item_id, assertion in assertions.items():
        source, target = assertion.get("from"), assertion.get("to")
        relation = assertion.get("type")
        if not _identifier(source) or not _identifier(target) or source not in concepts or target not in concepts:
            raise ModelError("UNKNOWN_ENDPOINT", item_id)
        rules = RELATIONSHIPS.get(relation, ()) if isinstance(relation, str) else ()
        source_kind, target_kind = concepts[source]["kind"], concepts[target]["kind"]
        if isinstance(relation, str) and relation in DEPLOYMENT_RELATIONSHIPS:
            _check_deployment_assertion(assertion, concepts[source], concepts[target], version)
        elif source_kind in DEPLOYMENT_KINDS or target_kind in DEPLOYMENT_KINDS:
            raise ModelError("INVALID_DEPLOYMENT_RELATIONSHIP", item_id)
        elif any(item.get("semanticSchema") is not None for item in (assertion, concepts[source], concepts[target])):
            _check_semantic_assertion(assertion, concepts[source], concepts[target], version)
            if relation in {"REQUEST_SCHEMA", "RESPONSE_SCHEMA", "INVOKES", "PUBLISHES_TO", "SUBSCRIBES_TO"}:
                role = (source, relation)
                if role in typed_roles:
                    raise ModelError("DUPLICATE_SEMANTIC_ROLE", item_id)
                typed_roles.add(role)
        elif not any((starts is None or source_kind in starts) and (ends is None or target_kind in ends)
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
        if relation == "SELECTS_WORKLOAD":
            semantic_id += deployment_endpoint(assertion)
        if semantic_id in semantic_ids:
            raise ModelError("DUPLICATE_ASSERTION", item_id)
        semantic_ids.add(semantic_id)
    _check_owner_cycles(containment)


def binding_target(binding):
    return binding["targetId"] if "targetId" in binding else binding["apiId"]


def _check_bindings(concepts, bindings, version, assertions=None):
    reviewed = set()
    conditional_calls = set()
    conditional_refs = set()
    for binding_id, binding in bindings.items():
        if binding.get("kind") == CONDITIONAL_HTTP:
            if (version != HTTP_VERSION or assertions is None or not record_valid(binding, concepts, assertions)
                    or binding["assertionId"] in conditional_calls):
                raise ModelError("INVALID_BINDING", binding_id)
            conditional_calls.add(binding["assertionId"])
            conditional_refs.add(binding["referenceId"])
            continue
        ref_id, api_id = binding.get("referenceId"), binding.get("apiId")
        if not _identifier(ref_id) or concepts.get(ref_id, {}).get("kind") != "ExternalReference":
            raise ModelError("UNKNOWN_REFERENCE", binding_id)
        reference = concepts[ref_id]
        if reference.get("semanticSchema"):
            target_id = binding.get("targetId")
            target = concepts.get(target_id, {}) if _identifier(target_id) else {}
            kinds = {"InterfaceOperation", "MessageChannel", "DataContract"} if version in SHARED_VERSIONS else {
                "InterfaceOperation", "MessageChannel"}
            if (version not in VERIFIED_VERSIONS or "apiId" in binding or not target.get("semanticSchema")
                    or target["kind"] not in kinds
                    or target_key(target) != reference_key(reference["properties"])
                    or not _identifier(binding.get("approvalId")) or ref_id in reviewed
                    or binding.get("evidenceIds") != sorted(set(reference["evidenceIds"]) | set(target["evidenceIds"]))):
                raise ModelError("INVALID_BINDING", binding_id)
            reviewed.add(ref_id)
            continue
        if ("targetId" in binding or not _identifier(api_id) or concepts.get(api_id, {}).get("kind") != "APIOperation"
                or not _identifier(binding.get("approvalId"))):
            raise ModelError("INVALID_BINDING", binding_id)
        if ref_id in reviewed or _operation_key(concepts[ref_id]) != _operation_key(concepts[api_id]):
            raise ModelError("BINDING_CONFLICT", binding_id)
        reviewed.add(ref_id)
    if conditional_refs & reviewed:
        raise ModelError("BINDING_CONFLICT")
    if version == HTTP_VERSION and not conditional_calls:
        raise ModelError("INVALID_ONTOLOGY_VERSION")


def build_model(concepts, assertions, *, aliases=(), bindings=(), tombstones=(), ontology_version=VERSION):
    """Validate and copy canonical records. Unbound references remain explicit."""
    if ontology_version not in (VERSION, *VERIFIED_VERSIONS):
        raise ModelError("INVALID_ONTOLOGY_VERSION")
    by_id, by_assertion, by_binding = _indexed(concepts), _indexed(assertions), _indexed(bindings)
    retired = _indexed(tombstones)
    if {item.casefold() for item in retired} & {item.casefold() for item in by_id}:
        raise ModelError("RETIRED_ID_REUSED")
    containment = _check_concepts(by_id, ontology_version)
    _check_assertions(by_id, by_assertion, containment, ontology_version)
    _check_bindings(by_id, by_binding, ontology_version, by_assertion)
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
        "ontologyVersion": ontology_version,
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
