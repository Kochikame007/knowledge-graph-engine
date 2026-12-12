"""Versioned, artifact-only projection of statically declared Java ownership."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import PurePosixPath
import re

from kge_v5.graph.compiler import canonical_json
from kge_v5.local_go.bundle import MAX_BUNDLE, _digest, _id, _line_bytes
from kge_v5.sources.registry import RegistryError
from kge_v5.sources.source import _portable_parts


SCHEMA = "kge-local-java/1"
RELATIONS = {
    "DECLARES_MODULE": ("MavenProject", "MavenModule"),
    "DECLARES_SUBMODULE": ("MavenModule", "MavenModule"),
    "OWNS_ENDPOINT": ("MavenModule", "APIEndpoint"),
    "HANDLED_BY": ("APIEndpoint", "JavaHandler"),
}
KINDS = sorted({kind for pair in RELATIONS.values() for kind in pair})
VOCABULARY = {"nodeKinds": KINDS, "predicates": RELATIONS}
RUNTIME = "unknown"
MAX_RESULTS = 100
_OID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
_SHA = re.compile(r"[0-9a-f]{64}")


def citation(snapshot, path, data, span):
    fields = {"path": path, "scope": "whole-file", "sha256": sha256(data).hexdigest()}
    if span is not None:
        start, end = span
        lines = _line_bytes(data)
        fields.update(scope="lines", startLine=start, endLine=end,
                      sha256=sha256(b"".join(lines[start - 1:end])).hexdigest())
    return {"id": _id("cite", snapshot, fields), **fields}


def _node_id(snapshot, kind, key):
    return _id("node", snapshot["repositoryId"], kind, key)


def project(snapshot, proof, *, reactor_root=PurePosixPath(".")):
    facts, evidence, projects, boundaries, parents, endpoints, conflicts = proof
    nodes, edges, citations = {}, {}, {}

    def retain(ids):
        for item in ids:
            citations[item] = evidence[item]
        return sorted(set(ids))

    def node(kind, key, label, ids, **fields):
        item = _node_id(snapshot, kind, key)
        nodes[item] = {"id": item, "kind": kind, "key": key, "label": label,
                       "citations": retain(ids), **fields}
        return item

    def edge(source, relation, target, ids):
        item = _id("edge", source, relation, target)
        edges[item] = {"id": item, "source": source, "relation": relation, "target": target,
                       "citations": retain(ids)}

    root = reactor_root
    module_ids = {}
    for path in (root, *sorted(parents)):
        if path not in projects:
            continue
        fact = facts[projects[path]]
        kind = "MavenProject" if path == root else "MavenModule"
        module_ids[path] = node(kind, [path.as_posix()], fact["artifactId"], fact["evidenceIds"])
    for path, parent in parents.items():
        relationship = "DECLARES_MODULE" if parent == root else "DECLARES_SUBMODULE"
        edge(module_ids[parent], relationship, module_ids[path], boundaries[path])

    for (scope, verb, route, version), index in endpoints.items():
        fact = facts[index]
        route_ids = fact["evidenceIds"]
        path = evidence[route_ids[0]]["path"]
        owner = module_ids[scope]
        ids = boundaries[scope] + route_ids
        key = [scope.as_posix(), verb, route, version]
        endpoint = node("APIEndpoint", key, f"{verb} {route}", ids, owner=owner)
        handler = node("JavaHandler", [*key, path, fact["routeOwner"], fact["handler"]],
                       f'{fact["routeOwner"]}.{fact["handler"]}', route_ids, owner=owner)
        edge(owner, "OWNS_ENDPOINT", endpoint, ids)
        edge(endpoint, "HANDLED_BY", handler, ids)

    ambiguous = sorted(_node_id(snapshot, "APIEndpoint", [scope.as_posix(), verb, route, version])
                       for scope, verb, route, version in conflicts if scope in module_ids and scope != root)
    payload = {"schemaVersion": SCHEMA, "snapshot": snapshot, "runtime": RUNTIME, "vocabulary": VOCABULARY,
               "nodes": nodes, "edges": edges, "citations": citations, "ambiguousEndpointIds": ambiguous}
    return {**payload, "revision": "rev:" + _digest(payload)}


def _require(condition):
    if not condition:
        raise RegistryError("INVALID_JAVA_GRAPH")


def validate(graph, *, pinned_bytes=None):
    snapshot = graph["snapshot"]
    _require(graph["schemaVersion"] == SCHEMA and graph["runtime"] == RUNTIME
             and _OID.fullmatch(snapshot["commit"]) and _OID.fullmatch(snapshot["tree"])
             and re.fullmatch(r"repo:[0-9a-f]{64}", snapshot["repositoryId"])
             and _digest(graph["vocabulary"]) == _digest(VOCABULARY))
    _require(graph["revision"] == "rev:" + _digest({key: value for key, value in graph.items()
                                                  if key != "revision"}))
    nodes, edges, citations = (graph[key] for key in ("nodes", "edges", "citations"))
    seen = {}
    for item, loc in citations.items():
        _portable_parts(loc["path"].encode(), seen)
        fields = {key: value for key, value in loc.items() if key != "id"}
        _require(item == loc["id"] == _id("cite", snapshot, fields) and _SHA.fullmatch(loc["sha256"]))
        if loc["scope"] == "lines":
            start, end = loc["startLine"], loc["endLine"]
            _require(type(start) is int and type(end) is int and 1 <= start <= end)
            span = (start, end)
        else:
            _require(loc["scope"] == "whole-file" and "startLine" not in loc and "endLine" not in loc)
            span = None
        if pinned_bytes is not None:
            data = pinned_bytes[loc["path"]]
            _require((span is None or span[1] <= len(_line_bytes(data))) and
                     loc == citation(snapshot, loc["path"], data, span))

    used = set()
    for record in (*nodes.values(), *edges.values()):
        ids = record["citations"]
        _require(ids and ids == sorted(set(ids)) and set(ids) <= citations.keys())
        used.update(ids)
    _require(used == citations.keys())
    for item, node in nodes.items():
        kind, key = node["kind"], node["key"]
        _require(item == node["id"] == _node_id(snapshot, kind, key) and kind in KINDS
                 and isinstance(key, list) and all(isinstance(value, str) for value in key)
                 and isinstance(node["label"], str) and node["label"])
        expected = {"MavenProject": 1, "MavenModule": 1, "APIEndpoint": 4, "JavaHandler": 7}
        _require(len(key) == expected[kind])
        if kind in {"APIEndpoint", "JavaHandler"}:
            _require(node["owner"] == _node_id(snapshot, "MavenModule", key[:1]) and node["owner"] in nodes)
    ownership, handling, containment = Counter(), Counter(), Counter()
    for item, edge in edges.items():
        source, relation, target = edge["source"], edge["relation"], edge["target"]
        first, last = nodes[source], nodes[target]
        _require(item == edge["id"] == _id("edge", source, relation, target)
                 and (first["kind"], last["kind"]) == RELATIONS[relation]
                 and set(first["citations"] + last["citations"]) <= set(edge["citations"]))
        if relation == "HANDLED_BY":
            _require(first["key"] == last["key"][:4] and first["owner"] == last["owner"]
                     and all(citations[loc]["path"] == last["key"][4] and citations[loc]["scope"] == "lines"
                             for loc in last["citations"]))
            handling[source] += 1
            handling[target] += 1
        elif relation == "OWNS_ENDPOINT":
            _require(last["owner"] == source)
            ownership[target] += 1
        else:
            containment[target] += 1
    for item, node in nodes.items():
        kind = node["kind"]
        _require(kind != "APIEndpoint" or ownership[item] == 1 and handling[item] == 1)
        _require(kind != "JavaHandler" or handling[item] == 1)
        _require(kind != "MavenModule" or containment[item] == 1)
    ambiguous = graph["ambiguousEndpointIds"]
    _require(ambiguous == sorted(set(ambiguous))
             and all(re.fullmatch(r"node:[0-9a-f]{64}", item) and item not in nodes for item in ambiguous))
    return graph


def load(directory, revision):
    with (directory / "graph.json").open("rb") as handle:
        return decode(handle.read(MAX_BUNDLE + 1), revision)


def decode(raw, revision):
    try:
        _require(len(raw) <= MAX_BUNDLE)
        graph = validate(json.loads(raw))
        _require(raw == (canonical_json(graph) + "\n").encode())
    except (KeyError, TypeError, ValueError, RecursionError):
        raise RegistryError("INVALID_JAVA_GRAPH") from None
    if graph["revision"] != revision:
        raise RegistryError("REVISION_MISMATCH")
    return graph


def traverse(graph, seed, direction, relation):
    if not re.fullmatch(r"node:[0-9a-f]{64}", seed):
        raise RegistryError("INVALID_ARGUMENT")
    field = "source" if direction == "outgoing" else "target"
    selected = [edge for edge in graph["edges"].values()
                if edge[field] == seed and edge["relation"] == relation]
    selected.sort(key=lambda edge: edge["id"])
    clipped = selected[:MAX_RESULTS]
    node_ids = {node for edge in clipped for node in (edge["source"], edge["target"])}
    if seed in graph["nodes"]:
        node_ids.add(seed)
    cite_ids = {item for edge in clipped for item in edge["citations"]}
    outcome = ("ambiguous" if seed in graph["ambiguousEndpointIds"] else
               "matched" if clipped else "no_match")
    return {"schemaVersion": SCHEMA, "revision": graph["revision"], "snapshot": graph["snapshot"],
            "runtime": RUNTIME, "scope": {"seed": seed, "direction": direction, "relation": relation,
                                          "hops": 1, "limit": MAX_RESULTS},
            "outcome": outcome, "truncated": len(selected) > len(clipped),
            "nodes": [graph["nodes"][item] for item in sorted(node_ids)], "edges": clipped,
            "citations": [graph["citations"][item] for item in sorted(cite_ids)]}
