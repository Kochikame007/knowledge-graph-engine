"""Generate an offline explorer from authenticated query projections."""

from collections import deque
from pathlib import Path

from kge_v5.graph.compiler import canonical_json
from kge_v5.graph.context import _ASSERTION_FIELDS, _node_view
from kge_v5.graph.ontology import ModelError
from kge_v5.graph.query import GraphQuery
from kge_v5.sources.registry import RegistryError, _authorize


_TEMPLATE = Path(__file__).parent / "templates" / "explorer.html"
_HIERARCHY = {"CONTAINS", "EXPOSES", "HANDLED_BY", "PARTICIPATES", "USES"}
_DEPENDENCIES = {"CALLS", "INVOKES"}
_DEPENDENCY_WORK = 2000


def explorer_payload(graph, roots, *, allowed, max_views=40, max_bytes=2 * 1024 * 1024, section_limit=40,
                     trace=(), trace_kind=None, freshness=None):
    """Build a bounded, authorization-filtered collection of navigable views."""
    if (type(max_views) is not int or not 1 <= max_views <= 250
            or not isinstance(roots, (tuple, list)) or not roots or len(roots) > max_views
            or type(max_bytes) is not int or not 1024 <= max_bytes <= 8 * 1024 * 1024
            or type(section_limit) is not int or not 1 <= section_limit <= 100):
        raise RegistryError("INVALID_BUDGET")
    if trace_kind not in (None, "recorded", "synthetic"):
        raise RegistryError("INVALID_TRACE")
    query = GraphQuery(graph, allowed=allowed, freshness=freshness)
    authorized_roots = []
    for root in roots:
        try:
            item = query.get(root)["id"]
        except ModelError as error:
            if error.code != "NOT_FOUND":
                raise
            continue
        if item not in authorized_roots:
            authorized_roots.append(item)
    # Reserve continuation for visible endpoint/handler pairs before expanding the general graph.
    scopes = set(authorized_roots)
    endpoints = sorted(item["id"] for item in query._view["concepts"].values()
                       if item["kind"] == "APIOperation" and item.get("moduleEndpointScope") == 1
                       and scopes.intersection((item.get("ownerId"), item.get("contributionId"))))
    handlers = sorted({edge["to"] for endpoint in endpoints for key in query._view["forward"][endpoint]
                       if (edge := query._view["assertions"][key])["type"] == "HANDLED_BY"})
    priority = set(endpoints) | set(handlers)
    pending = deque(dict.fromkeys((*authorized_roots, *endpoints, *handlers)))
    visited = set(pending)
    views = {}
    proof = {}
    nodes = {}

    def present(item):
        record = _node_view(item)
        if item["kind"] == "APIOperation" and item.get("moduleEndpointScope") == 1:
            owner = query._view["concepts"].get(item.get("ownerId"))
            if owner is not None and owner.get("name"):
                record["providerName"] = owner["name"]
        return record

    def retain_assertion(assertion_id):
        if assertion_id in proof:
            return
        edge = query._edge(assertion_id)
        record = {key: value for key, value in edge.items() if key in _ASSERTION_FIELDS}
        citations = edge.get("evidenceIds", [])
        record["evidenceIds"] = citations[:section_limit]
        record["evidence"] = [query._view["evidence"][key] for key in record["evidenceIds"]]
        properties = edge.get("properties")
        decisive = graph["assertions"][assertion_id].get("evidenceIds", ())
        if (edge["type"] == "INVOKES" and type(edge.get("angularHttpCaller")) is int
                and edge["angularHttpCaller"] == 1 and isinstance(properties, dict)
                and properties.get("selectionMode") in ("native-operator-reviewed", "model-relevance-qualified")
                and decisive and set(decisive) <= set(record["evidenceIds"])):
            record["selectionMode"] = properties["selectionMode"]
        if len(citations) > section_limit:
            record["evidenceLimited"] = True
        proof[assertion_id] = record
        for key in ("from", "to", "resolvedTargetId"):
            if key in edge:
                nodes[edge[key]] = present(query._view["concepts"][edge[key]])

    def visible_descendants(root):
        collected = {root}
        frontier = deque([root])
        work = 0
        while frontier and len(collected) <= 100:
            branch = frontier.popleft()
            for edge in query._view["forward"][branch]:
                work += 1
                if work > _DEPENDENCY_WORK:
                    return sorted(collected - {root}), True
                record = query._view["assertions"][edge]
                descendant = record["to"]
                if record["type"] in _HIERARCHY and descendant not in collected:
                    collected.add(descendant)
                    frontier.append(descendant)
                    if len(collected) > 100:
                        return sorted(collected - {root}), True
        return sorted(collected - {root}), False

    def dependency_page(view):
        remaining = section_limit
        exact, summaries = view["exactDependencies"], []
        remaining -= min(len(exact), remaining)
        limited = view["dependencyLimited"] or len(exact) > section_limit
        for summary in view["dependencySummaries"]:
            assertions = summary["assertionIds"][:remaining]
            if assertions:
                summaries.append({**summary, "assertionIds": assertions, "count": len(assertions)})
            remaining -= len(assertions)
            limited |= len(assertions) < summary["count"]
            if remaining == 0 and limited:
                break
        return {"exact": exact[:section_limit], "summaries": summaries, "limited": limited}

    def snapshot(events=None, limited=False):
        return {"revision": graph["revision"] if authorized_roots else None,
                "roots": authorized_roots, "views": views, "nodes": nodes, "proof": proof,
                "trace": {"kind": trace_kind, "assertionIds": events} if events else None,
                "truncated": limited}

    byte_limited = False

    while pending and len(views) < max_views:
        item_id = pending.popleft()
        prior_proof, prior_nodes = set(proof), set(nodes)
        view = query.expand(item_id, limit=section_limit, dependency_work=_DEPENDENCY_WORK)
        details = query.details(item_id, include_connections=False, evidence_limit=section_limit)
        child_ids = [item["concept"]["id"] for item in view["children"]]
        scope, scope_limited = visible_descendants(item_id)
        expanded = query.expand(item_id, expanded=scope, limit=section_limit, dependency_work=_DEPENDENCY_WORK)
        collapsed, expanded = dependency_page(view), dependency_page(expanded)
        expanded["limited"] |= scope_limited
        relevant = view["confirmedRelevantApplications"]
        views[item_id] = {
            "concept": present(details["concept"]),
            "children": [{**item, "concept": present(item["concept"])} for item in view["children"]],
            "coverage": details["coverage"],
            "freshness": details["freshness"],
            **({"reference": details["reference"]} if "reference" in details else {}),
            **({"coverageReport": details["coverageReport"]} if "coverageReport" in details else {}),
            "engineering": view["engineering"], "evidence": details["evidence"],
            "relevantApplications": relevant[:section_limit],
            "collapsed": collapsed, "expanded": expanded,
            "crosslinks": {"incoming": [], "outgoing": []},
            "neighborhood": {"incoming": [], "outgoing": [], "limited": False},
            "limits": {"children": view["nextCursor"] is not None,
                       "engineering": view["engineeringCursor"] is not None,
                       "evidence": details["evidenceLimited"], "relevance": len(relevant) > section_limit},
        }
        for item in view["children"]:
            for assertion_id in item["relationshipIds"]:
                retain_assertion(assertion_id)
        outgoing = []
        for direction in ("incoming", "outgoing"):
            excluded = _HIERARCHY if direction == "incoming" else _HIERARCHY | _DEPENDENCIES
            page = query.connections(item_id, direction=direction, limit=section_limit, exclude=excluded)
            views[item_id]["limits"][direction] = page["nextCursor"] is not None
            for connection in page["items"]:
                edge = connection["assertion"]
                retain_assertion(edge["id"])
                views[item_id]["crosslinks"][direction].append(edge["id"])
                outgoing.append(connection["neighborId"])
        neighbors = []
        for direction in ("incoming", "outgoing"):
            page = query.connections(item_id, direction=direction, limit=section_limit)
            neighborhood = views[item_id]["neighborhood"]
            records = {row["assertion"]["id"]: row["neighborId"] for row in page["items"]}
            if item_id in priority:
                index, other = ("reverse", "from") if direction == "incoming" else ("forward", "to")
                implementations = {key: edge[other] for key in query._view[index][item_id]
                                   if (edge := query._view["assertions"][key])["type"] == "HANDLED_BY"}
                records = {**implementations, **records}
            neighborhood["limited"] |= page["nextCursor"] is not None or len(records) > section_limit
            for edge_id, neighbor in list(records.items())[:section_limit]:
                retain_assertion(edge_id)
                neighborhood[direction].append(edge_id)
                neighbors.append(neighbor)
        for group in (collapsed, expanded):
            for item in group["exact"]:
                outgoing.append(item["to"])
                retain_assertion(item["assertionId"])
            for item in group["summaries"]:
                outgoing.append(item["targetId"])
                for assertion_id in item["assertionIds"]:
                    retain_assertion(assertion_id)
        for target in relevant[:section_limit]:
            nodes[target] = _node_view(query._view["concepts"][target])
        if len(render_data(snapshot(limited=True)).encode("utf-8")) > max_bytes:
            if item_id in authorized_roots:
                raise RegistryError("BUDGET_EXCEEDED")
            del views[item_id]
            for key in proof.keys() - prior_proof:
                del proof[key]
            for key in nodes.keys() - prior_nodes:
                del nodes[key]
            byte_limited = True
            break
        for item in (*child_ids, *relevant[:section_limit], *outgoing, *neighbors):
            if item not in visited:
                visited.add(item)
                pending.append(item)
    events = []
    if trace_kind is not None:
        for index, assertion_id in enumerate(trace):
            if index >= 1000:
                break
            if isinstance(assertion_id, str) and assertion_id in proof and allowed("trace", assertion_id) is True:
                events.append(assertion_id)
    payload = snapshot(events, limited=bool(pending) or byte_limited)
    if len(render_data(payload).encode("utf-8")) > max_bytes:
        payload = snapshot(limited=True)
    return payload


def render_data(payload):
    return canonical_json(payload).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def render_explorer(payload):
    """Embed filtered JSON without allowing source text to become HTML or script."""
    return _TEMPLATE.read_text(encoding="utf-8").replace("__KGE_EXPLORER_DATA__", render_data(payload), 1)


def export_explorer(store, roots, *, actor, policy, service_actor, service_policy,
                    max_views=40, max_bytes=2 * 1024 * 1024, section_limit=40, trace=(), trace_kind=None,
                    trace_store=None, trace_id=None, freshness=None):
    """Authorize an export before the internal service reads any graph."""
    _authorize(actor, policy, "export_explorer", store.enterprise)
    graph = store.published(actor=service_actor, policy=service_policy)
    if graph is None:
        raise RegistryError("NOT_FOUND")
    if trace_id is not None:
        if trace_store is None or trace_store.enterprise != store.enterprise or trace or trace_kind is not None:
            raise RegistryError("INVALID_TRACE")
        trace = trace_store.read(trace_id, graph["revision"], actor=actor, policy=policy)
        trace_kind = "recorded"

    def allowed(kind, item_id):
        return policy(actor, "explorer_" + kind, (store.enterprise, graph["revision"], item_id))

    return render_explorer(explorer_payload(graph, roots, allowed=allowed, max_views=max_views,
                                            max_bytes=max_bytes, section_limit=section_limit,
                                            trace=trace, trace_kind=trace_kind,
                                            freshness=freshness))
