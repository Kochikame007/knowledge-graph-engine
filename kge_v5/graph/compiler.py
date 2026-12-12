"""Deterministic graph compilation and policy-aware hierarchical views."""

from copy import deepcopy
import json
import re

from kge_v5.graph.conditional_http import KIND as CONDITIONAL_HTTP, components as conditional_components
from kge_v5.sources.evidence import Locator
from kge_v5.graph.ontology import (
    DEPLOYMENT_KINDS, DEPLOYMENT_RELATIONSHIPS, SHARED_VERSIONS, VERIFIED_VERSIONS,
    VERSION, ModelError, binding_target, build_model,
)
from kge_v5.sources.registry import _digest


_HIERARCHY = {"CONTAINS", "PARTICIPATES", "EXPOSES", "HANDLED_BY", "USES", "DECLARES_OPERATION"}
_HIERARCHY_VIEWS = {"all": _HIERARCHY, "ownership": {"CONTAINS", "EXPOSES", "DECLARES_OPERATION"},
                    "participation": {"PARTICIPATES", "USES"}, "implementation": {"HANDLED_BY"}}


def canonical_json(data):
    """Stable UTF-8 JSON representation for equal canonical graph content."""
    return json.dumps(data, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def compile_graph(model):
    """Compile a validated candidate model without publishing it."""
    version = model.get("ontologyVersion")
    if version not in (VERSION, *VERIFIED_VERSIONS):
        raise ModelError("INVALID_ONTOLOGY_VERSION")
    graph = build_model(
        model["concepts"].values(), model["assertions"].values(),
        aliases=model.get("aliases", {}).values(), bindings=model.get("bindings", {}).values(),
        tombstones=model.get("tombstones", {}).values(), ontology_version=version,
    )
    evidence = dict(sorted(deepcopy(model.get("evidence", {})).items()))
    for record in evidence.values():
        if "path" in record:
            Locator(record["path"], record.get("startLine"), record.get("endLine"))
    graph["evidence"] = evidence
    graph["unresolvedReferences"] = sorted(deepcopy(model.get("unresolvedReferences", [])),
                                           key=lambda record: record["referenceId"])
    engineering = {}
    for repo_id, records in model.get("engineering", {}).items():
        if graph["concepts"].get(repo_id, {}).get("kind") != "Repository":
            raise ModelError("UNKNOWN_CONTRIBUTION", repo_id)
        for record in records:
            if not record.get("evidenceIds") or any(
                evidence.get(item_id, {}).get("repositoryId") != repo_id for item_id in record["evidenceIds"]
            ):
                raise ModelError("EVIDENCE_MISSING", repo_id)
        engineering[repo_id] = sorted(deepcopy(records), key=canonical_json)
    graph["engineering"] = engineering
    if "coverage" in model:
        coverage = model["coverage"]
        if any(graph["concepts"].get(repo, {}).get("kind") != "Repository"
               or state not in ("complete", "partial", "inspected") for repo, state in coverage.items()):
            raise ModelError("INVALID_COVERAGE")
        graph["coverage"] = dict(coverage)
    if "coverageReports" in model:
        reports = model["coverageReports"]
        modules = model.get("coverageModules", {})
        if any(graph["concepts"].get(repo, {}).get("kind") != "Repository"
               or report.get("schemaVersion") != 1 or report.get("state") not in ("partial", "inspected")
               or graph.get("coverage", {}).get(repo) != report["state"] for repo, report in reports.items()):
            raise ModelError("INVALID_COVERAGE")
        if any(graph["concepts"].get(module, {}).get("kind") != "Module"
               or details["sourcePath"] not in reports.get(details["repositoryId"], {}).get("modules", {})
               for module, details in modules.items()):
            raise ModelError("INVALID_COVERAGE")
        graph["coverageReports"] = deepcopy(reports)
        graph["coverageModules"] = deepcopy(modules)
    indexes = {
        "forward": {item_id: [] for item_id in graph["concepts"]},
        "reverse": {item_id: [] for item_id in graph["concepts"]},
        "evidence": {item_id: [] for item_id in evidence},
    }
    for edge_id, edge in graph["assertions"].items():
        indexes["forward"][edge["from"]].append(edge_id)
        indexes["reverse"][edge["to"]].append(edge_id)
    for group in ("concepts", "assertions"):
        for item_id, item in graph[group].items():
            if "evidenceIds" not in item:
                continue
            citations = item["evidenceIds"]
            if not isinstance(citations, list) or any(not isinstance(citation, str) for citation in citations):
                raise ModelError("INVALID_EVIDENCE_REFS", item_id)
            item["evidenceIds"] = sorted(set(citations))
            for citation in item["evidenceIds"]:
                if citation not in evidence:
                    raise ModelError("EVIDENCE_MISSING", item_id)
                indexes["evidence"][citation].append({"kind": group, "id": item_id})
            if _deployment_claim(item) or item.get("nativeRpcDependency") == 1:
                rows = [evidence[citation] for citation in item["evidenceIds"]]
                if (not rows or any(row.get("repositoryId") != item.get("contributionId")
                                    or row.get("verification") != "EVIDENCE_CHECKED"
                                    or row.get("kind") != "SOURCE_CODE" or not isinstance(row.get("snapshotId"), str)
                                    for row in rows)
                        or len({row["snapshotId"] for row in rows}) != 1):
                    raise ModelError("INVALID_DEPLOYMENT_EVIDENCE" if _deployment_claim(item)
                                     else "INVALID_NATIVE_RPC_EVIDENCE", item_id)
    for binding in graph["bindings"].values():
        if any(key not in evidence for key in binding.get("evidenceIds", ())):
            raise ModelError("EVIDENCE_MISSING", binding["id"])
        if binding.get("kind") == CONDITIONAL_HTTP:
            for repository, proof in conditional_components(binding, graph["concepts"], graph["assertions"]):
                records = [evidence[key] for item in proof for key in item["evidenceIds"]]
                if (any(record.get("kind") != "SOURCE_CODE" or record.get("verification") != "EVIDENCE_CHECKED"
                        or record.get("repositoryId") != repository
                        or not isinstance(record.get("snapshotId"), str) or not record["snapshotId"]
                        or not isinstance(record.get("contentDigest"), str)
                        or not re.fullmatch(r"[0-9a-f]{64}", record["contentDigest"]) for record in records)
                        or len({record["snapshotId"] for record in records}) != 1):
                    raise ModelError("INVALID_HTTP_BINDING_EVIDENCE", binding["id"])
    payload = {**graph, "indexes": indexes}
    canonical_json(payload)  # Reject invalid JSON values before revision derivation.
    return {**payload, "revision": "rev:" + _digest(payload)}


def _visible_bindings(graph, node_allowed, binding_allowed, evidence_allowed):
    return {
        binding["referenceId"]: binding_target(binding)
        for binding in graph["bindings"].values()
        if binding.get("kind") != CONDITIONAL_HTTP
        and node_allowed(binding["referenceId"]) and node_allowed(binding_target(binding))
        and binding_allowed(binding["id"])
        and all(evidence_allowed(key) for key in binding.get("evidenceIds", ()))
    }


def _conditional_bindings(graph, concepts, assertions, evidence, allowed):
    selected = {}
    for binding in graph["bindings"].values():
        if (binding.get("kind") != CONDITIONAL_HTTP or allowed("binding", binding["id"]) is not True
                or allowed("reference_state", binding["referenceId"]) is not True
                or not set(binding["evidenceIds"]) <= evidence):
            continue
        caller, provider = conditional_components(binding, graph["concepts"], graph["assertions"])
        if (caller[0] not in concepts or provider[0] not in concepts
                or any(item["id"] not in concepts for _, rows in (caller, provider) for item in rows[:2])
                or any(rows[2]["id"] not in assertions for _, rows in (caller, provider))):
            continue
        selected[binding["assertionId"]] = {
            "kind": CONDITIONAL_HTTP, "bindingId": binding["id"], "targetId": binding["apiId"],
            "ruleVersion": binding["ruleVersion"], "conditions": deepcopy(binding["conditions"]),
            "evidenceIds": list(binding["evidenceIds"]),
        }
    return selected


def _hidden_http_calls(graph, assertions, evidence):
    # Apply this in opt-in mode even to unbound calls. Hiding an edge must not
    # imply a conditional binding exists or reveal its target or approval.
    hidden = []
    for key, edge in assertions.items():
        if edge["type"] != "INVOKES" or edge.get("semanticSchema"):
            continue
        reference = graph["concepts"][edge["to"]]
        if reference["kind"] != "ExternalReference" or not {"method", "path"} <= reference.get("properties", {}).keys():
            continue
        caller = graph["concepts"][edge["from"]]
        proof = set(graph["assertions"][key].get("evidenceIds", ())) | set(caller.get("evidenceIds", ()))
        if not proof or not proof <= evidence:
            hidden.append(key)
    return hidden


def _deployment_claim(item):
    return (item.get("kind") in DEPLOYMENT_KINDS or item.get("type") in DEPLOYMENT_RELATIONSHIPS
            or item.get("deploymentBuild") == 1)


def _decisive_claim(item):
    return (_deployment_claim(item) or item.get("nativeRpcDependency") == 1 or item.get("angularHttpCaller") == 1
            or item.get("moduleEndpointScope") == 1)


def visible_graph(graph, allowed, *, include_conditional=False):
    """Filter topology, bindings, evidence and alias records before consumption."""
    concepts = {item_id: deepcopy(item) for item_id, item in graph["concepts"].items()
                if allowed("concept", item_id) is True}
    def decisive(item):
        return (item.get("contributionId") in concepts and all(
            allowed("evidence", citation) is True for citation in item.get("evidenceIds", ())))

    concepts = {key: concept for key, concept in concepts.items()
                if not _decisive_claim(concept) or decisive(concept)}
    concepts = {key: concept for key, concept in concepts.items()
                if concept.get("moduleEndpointScope") != 1 or concept.get("ownerId") in concepts}
    assertions = {
        edge_id: deepcopy(edge) for edge_id, edge in graph["assertions"].items()
        if edge["from"] in concepts and edge["to"] in concepts and allowed("assertion", edge_id) is True
        and (not _decisive_claim(edge) or decisive(edge))
    }
    visible_packages = {edge["to"] for edge in assertions.values() if edge["type"] == "DEPENDS_ON_LIBRARY"
                        and edge.get("contributionId") in concepts
                        and any(allowed("evidence", key) is True for key in edge.get("evidenceIds", []))}
    hidden_packages = {item_id for item_id, item in concepts.items()
                       if item["kind"] == "DependencyPackage"
                       and item.get("properties", {}).get("catalog") == "declared-usage"
                       and item_id not in visible_packages}
    if hidden_packages:
        concepts = {key: item for key, item in concepts.items() if key not in hidden_packages}
        assertions = {key: edge for key, edge in assertions.items()
                      if edge["from"] in concepts and edge["to"] in concepts}
    for concept in concepts.values():
        for field in ("ownerId", "contributionId"):
            if concept.get(field) not in concepts:
                concept.pop(field, None)
        provider = concept.get("properties", {}).get("providerId")
        if concept["kind"] == "APIOperation" and provider not in concepts:
            concept.get("properties", {}).pop("providerId", None)
    for edge in assertions.values():
        if edge.get("contributionId") not in concepts:
            edge.pop("contributionId", None)
    allowed_evidence = set()
    for item in [*concepts.values(), *assertions.values()]:
        ids = [item_id for item_id in item.get("evidenceIds", [])
               if allowed("evidence", item_id) is True
               and graph["evidence"].get(item_id, {}).get("repositoryId") in concepts]
        allowed_evidence.update(ids)
        if "evidenceIds" in item:
            item["evidenceIds"] = ids
    if graph["ontologyVersion"] in SHARED_VERSIONS:
        assertions = {key: edge for key, edge in assertions.items()
                      if not edge.get("semanticSchema") or concepts[edge["to"]]["kind"] != "ExternalReference"
                      or edge["evidenceIds"] == graph["assertions"][key]["evidenceIds"]}
    def binding_allowed(key):
        row = graph["bindings"][key]
        return (allowed("binding", key) is True and (row.get("angularHttpCaller") != 1
                or allowed("reference_state", row["referenceId"]) is True))

    bindings = _visible_bindings(graph, concepts.__contains__, binding_allowed, allowed_evidence.__contains__)
    shared_proof = {binding["referenceId"]: binding["evidenceIds"] for binding in graph["bindings"].values()
                    if (graph["ontologyVersion"] in SHARED_VERSIONS and "targetId" in binding
                        or binding.get("angularHttpCaller") == 1)
                    and binding["referenceId"] in bindings}
    conditional = (_conditional_bindings(graph, concepts, assertions, allowed_evidence, allowed)
                   if include_conditional else {})
    hidden_http_calls = _hidden_http_calls(graph, assertions, allowed_evidence) if include_conditional else []
    forward = {item_id: [] for item_id in concepts}
    reverse = {item_id: [] for item_id in concepts}
    for edge_id, edge in assertions.items():
        forward[edge["from"]].append(edge_id)
        reverse[edge["to"]].append(edge_id)
    return {
        "concepts": concepts, "assertions": assertions,
        "evidence": {item_id: deepcopy(graph["evidence"][item_id]) for item_id in sorted(allowed_evidence)},
        "forward": forward, "reverse": reverse, "resolvedReferences": bindings,
        **({"resolvedEvidence": shared_proof} if shared_proof else {}),
        **({"conditionalBindings": conditional} if conditional else {}),
        **({"hiddenHttpCalls": hidden_http_calls} if hidden_http_calls else {}),
        "aliases": {name: record["conceptId"] for name, record in graph["aliases"].items()
                    if record["conceptId"] in concepts and allowed("alias", name) is True},
    }


def _outgoing(view, root, relations):
    return [view["assertions"][edge_id] for edge_id in view["forward"][root]
            if view["assertions"][edge_id]["type"] in relations]


def _expanded_nodes(view, root, expanded, spend=None):
    seen = {root}
    queue = [root]
    for current in queue:
        if current not in expanded and current != root:
            continue
        for edge_id in view["forward"][current]:
            if spend and not spend():
                return seen
            edge = view["assertions"][edge_id]
            if edge["type"] not in _HIERARCHY:
                continue
            if edge["to"] not in seen:
                seen.add(edge["to"])
                queue.append(edge["to"])
    return seen


def project(graph, root, *, allowed, expanded=(), include_engineering=True, hierarchy="all"):
    """Build a shallow view with exact links or aggregate dependencies, after filtering."""
    return _project_view(graph, visible_graph(graph, allowed), root, allowed=allowed, expanded=expanded,
                         include_engineering=include_engineering, hierarchy=hierarchy)


def _project_view(graph, view, root, *, allowed, expanded=(), include_engineering=True,
                  hierarchy="all", dependency_work=None):
    if root not in view["concepts"]:
        raise ModelError("NOT_FOUND")
    if hierarchy not in _HIERARCHY_VIEWS:
        raise ModelError("INVALID_QUERY")
    remaining = dependency_work
    limited = False

    def spend():
        nonlocal remaining, limited
        if remaining is None:
            return True
        if remaining == 0:
            limited = True
            return False
        remaining -= 1
        return True

    direct_edges = _outgoing(view, root, _HIERARCHY_VIEWS[hierarchy])
    discovery_targets = {edge["to"] for edge in direct_edges if edge["type"] == "PARTICIPATES"}
    explicit_app_codes = {
        edge["to"] for discovery in discovery_targets
        if view["concepts"][discovery]["kind"] == "Discovery"
        for edge in _outgoing(view, discovery, {"PARTICIPATES"})
    }
    children = {}
    for edge in direct_edges:
        if edge["type"] == "USES" and edge["to"] in explicit_app_codes:
            continue
        child = children.setdefault(edge["to"], {"concept": view["concepts"][edge["to"]], "relationshipIds": [],
                                                 "relationshipTypes": []})
        child["relationshipIds"].append(edge["id"])
        if edge["type"] not in child["relationshipTypes"]:
            child["relationshipTypes"].append(edge["type"])
    confirmed = [
        view["assertions"][edge_id]["from"] for edge_id in view["reverse"][root]
        if view["assertions"][edge_id]["type"] == "RELEVANT_TO"
    ]
    # Collect exact root links first so a large descendant neighborhood cannot displace them.
    exact, summaries = [], {}
    exact_scope = {root}

    def collect(nodes):
        for node in sorted(nodes):
            for edge_id in view["forward"][node]:
                if not spend():
                    return
                edge = view["assertions"][edge_id]
                if edge["type"] not in {"CALLS", "INVOKES"}:
                    continue
                target = view["resolvedReferences"].get(edge["to"], edge["to"])
                if node in exact_scope:
                    exact.append({"assertionId": edge["id"], "from": node, "to": target,
                                  "originalTargetId": edge["to"]})
                else:
                    summaries.setdefault(target, []).append(edge["id"])

    if dependency_work is not None:
        collect({root})
    expanded = set(expanded)
    for group in sorted(expanded):
        if view["concepts"].get(group, {}).get("kind") == "EntryPointGroup":
            expanded.update(_expanded_nodes(view, group, view["concepts"], spend))
    exact_scope = _expanded_nodes(view, root, expanded, spend)
    reachable = _expanded_nodes(view, root, view["concepts"], spend)
    collect(reachable if dependency_work is None else reachable - {root})
    engineering = []
    if include_engineering and allowed("engineering", root) is True:
        engineering = [deepcopy(item) for item in graph["engineering"].get(root, [])
                       if all(allowed("evidence", item_id) is True for item_id in item["evidenceIds"])]
    return {"root": view["concepts"][root], "children": list(children.values()),
            "confirmedRelevantApplications": sorted(set(confirmed)), "exactDependencies": exact,
            "engineering": engineering,
            **({"dependencyLimited": limited} if dependency_work is not None else {}),
            "dependencySummaries": [
                {"targetId": target, "count": len(proof), "assertionIds": proof}
                for target, proof in sorted(summaries.items())
            ]}
