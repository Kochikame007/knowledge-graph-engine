"""Generate an offline explorer from authenticated query projections."""

from collections import deque
from pathlib import Path

from kge_v5.compiler import canonical_json
from kge_v5.context import _ASSERTION_FIELDS, _node_view
from kge_v5.ontology import ModelError
from kge_v5.query import GraphQuery
from kge_v5.registry import RegistryError, _authorize


_TEMPLATE = Path(__file__).with_name("explorer.html")
_HIERARCHY = {"CONTAINS", "EXPOSES", "HANDLED_BY", "PARTICIPATES", "USES"}


def explorer_payload(graph, roots, *, allowed, max_views=100, max_bytes=2 * 1024 * 1024,
                     trace=(), trace_kind=None, freshness=None):
    """Build a bounded, authorization-filtered collection of navigable views."""
    if (type(max_views) is not int or not 1 <= max_views <= 250
            or not isinstance(roots, (tuple, list)) or not roots or len(roots) > max_views
            or type(max_bytes) is not int or not 1024 <= max_bytes <= 8 * 1024 * 1024):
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
    pending = deque(authorized_roots)
    visited = set(authorized_roots)
    views = {}
    proof = {}

    def retain_assertion(assertion_id):
        edge = query._edge(assertion_id)
        record = {key: value for key, value in edge.items() if key in _ASSERTION_FIELDS}
        record["evidence"] = [query._view["evidence"][key] for key in edge.get("evidenceIds", [])]
        proof[assertion_id] = record

    def visible_descendants(root):
        collected = {root}
        frontier = deque([root])
        while frontier and len(collected) < 100:
            branch = frontier.popleft()
            for edge in query._view["forward"][branch]:
                record = query._view["assertions"][edge]
                descendant = record["to"]
                if record["type"] in _HIERARCHY and descendant not in collected:
                    collected.add(descendant)
                    frontier.append(descendant)
                    if len(collected) == 100:
                        break
        return sorted(collected - {root})

    while pending and len(views) < max_views:
        item_id = pending.popleft()
        view = query.expand(item_id, limit=100)
        details = query.details(item_id)
        child_ids = [item["concept"]["id"] for item in view["children"]]
        expanded = query.expand(item_id, expanded=visible_descendants(item_id), limit=100)
        views[item_id] = {
            "concept": _node_view(details["concept"]),
            "children": [{**item, "concept": _node_view(item["concept"])} for item in view["children"]],
            "coverage": details["coverage"],
            "freshness": details["freshness"],
            **({"reference": details["reference"]} if "reference" in details else {}),
            **({"coverageReport": details["coverageReport"]} if "coverageReport" in details else {}),
            "engineering": view["engineering"], "evidence": details["evidence"],
            "relevantApplications": view["confirmedRelevantApplications"],
            "collapsed": {"exact": view["exactDependencies"], "summaries": view["dependencySummaries"]},
            "expanded": {"exact": expanded["exactDependencies"], "summaries": expanded["dependencySummaries"]},
            "crosslinks": {"incoming": [], "outgoing": []},
            "truncated": (view["nextCursor"] is not None or view["engineeringCursor"] is not None
                          or details["connections"]["nextCursor"] is not None),
        }
        outgoing = []
        for connection in details["connections"]["items"]:
            edge = connection["assertion"]
            direction = connection["direction"]
            if edge["type"] in _HIERARCHY or direction == "outgoing" and edge["type"] in {"CALLS", "INVOKES"}:
                continue
            retain_assertion(edge["id"])
            views[item_id]["crosslinks"][direction].append(edge["id"])
            outgoing.append(connection["neighborId"])
        for group in (view, expanded):
            for item in group["exactDependencies"]:
                outgoing.append(item["to"])
                retain_assertion(item["assertionId"])
            for item in group["dependencySummaries"]:
                outgoing.append(item["targetId"])
                for assertion_id in item["assertionIds"]:
                    retain_assertion(assertion_id)
        for item in (*child_ids, *view["confirmedRelevantApplications"], *outgoing):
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
    payload = {
        "revision": graph["revision"] if authorized_roots else None,
        "roots": authorized_roots, "views": views, "proof": proof,
        "trace": {"kind": trace_kind, "assertionIds": events} if events else None,
        "truncated": bool(pending),
    }
    if len(canonical_json(payload)) > max_bytes:
        raise RegistryError("BUDGET_EXCEEDED")
    return payload


def render_explorer(payload):
    """Embed filtered JSON without allowing source text to become HTML or script."""
    data = canonical_json(payload).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return _TEMPLATE.read_text(encoding="utf-8").replace("__KGE_EXPLORER_DATA__", data, 1)


def export_explorer(store, roots, *, actor, policy, service_actor, service_policy,
                    max_views=100, max_bytes=2 * 1024 * 1024, trace=(), trace_kind=None,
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
                                            max_bytes=max_bytes, trace=trace, trace_kind=trace_kind,
                                            freshness=freshness))
