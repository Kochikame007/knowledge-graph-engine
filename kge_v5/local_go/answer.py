"""Project cited answers from one exact minimal graph revision."""

from collections import defaultdict, deque
import re

from kge_v5.graph.query import TraversalBudget, _budgets
from kge_v5.local_go import bundle
from kge_v5.sources.evidence import Locator
from kge_v5.sources.registry import RegistryError


def _paths(graph, seed, target, direction, budget):
    adjacent = defaultdict(list)
    for row in graph["edges"]:
        edge = row["edge"]
        start, end = (edge["from"], edge["to"]) if direction == "outgoing" else (edge["to"], edge["from"])
        adjacent[start].append((end, row))

    nodes = {row["id"]: row for row in graph["nodes"]}
    pending = deque([((seed,), ())])
    paths, work = [], 0
    while pending:
        node_ids, chain = pending.popleft()
        current = node_ids[-1]
        if current == target:
            if len(paths) == budget.paths:
                return paths, work, True
            if direction == "incoming":
                node_ids, chain = node_ids[::-1], chain[::-1]
            paths.append({"nodes": [nodes[key] for key in node_ids],
                          "steps": [{"edge": row["edge"], "citation": row["citation"],
                                     "citationPath": row["citationPath"]} for row in chain]})
            continue
        if len(chain) == budget.depth:
            continue
        for neighbor, row in adjacent[current]:
            if work == budget.work:
                return paths, work, True
            work += 1
            if neighbor not in node_ids:
                pending.append(((*node_ids, neighbor), (*chain, row)))
    return paths, work, False


def _callers(graph):
    nodes = {row["id"]: row for row in graph["nodes"]}
    by_caller = defaultdict(list)
    for row in graph["edges"]:
        by_caller[row["edge"]["from"]].append({"edge": row["edge"], "citation": row["citation"],
                                               "citationPath": row["citationPath"]})
    return [{"caller": nodes[key], "calls": by_caller[key]} for key in sorted(by_caller)]


def project(document, expected_revision, mode, *, seed=None, target=None, direction="outgoing",
            relation="CALLS", budget=TraversalBudget(), file=None):
    """Return canonical paths, direct callers or an explicit runtime abstention."""
    if not isinstance(expected_revision, str) or not re.fullmatch(r"rev:[0-9a-f]{64}", expected_revision):
        raise RegistryError("INVALID_GO_GRAPH_REVISION")
    if mode == "runtime":
        bundle.validate(document)
        actual = bundle.revision(document)
        if actual != expected_revision:
            raise RegistryError("GO_GRAPH_REVISION_MISMATCH")
        return {"schemaVersion": "1.0", "revision": actual, "snapshot": document["snapshot"],
                "query": {"mode": mode}, "status": "unknown", "reason": "runtime_evidence_unavailable"}
    if mode not in ("path", "callers") or not isinstance(seed, str) or not seed:
        raise RegistryError("INVALID_QUERY")
    _budgets(budget)
    if mode == "callers":
        if file is not None:
            Locator(file)
        direction, relation = "incoming", "CALLS"
        budget = TraversalBudget(depth=1, nodes=budget.nodes, edges=budget.edges, work=budget.work)
    elif (file is not None or not isinstance(target, str) or not target or seed == target
          or direction not in ("incoming", "outgoing") or relation not in bundle.RELATIONS):
        raise RegistryError("INVALID_QUERY")

    graph = bundle.traverse(document, seed, direction=direction, relation=relation, budget=budget,
                            depth_is_scope=True, citation_path=file)
    if graph["revision"] != expected_revision:
        raise RegistryError("GO_GRAPH_REVISION_MISMATCH")
    query = {"mode": mode, "seed": seed, "direction": direction, "relation": relation}
    if mode == "path":
        query["target"] = target
    elif file is not None:
        query["file"] = file
    coverage = {"scope": "observed_static_graph", "completeWithinScope": False, "depth": budget.depth,
                "nodeLimit": budget.nodes, "edgeLimit": budget.edges, "workLimitPerPhase": budget.work,
                "traversalWork": graph["work"]}
    result = {"schemaVersion": "1.0", "revision": graph["revision"], "snapshot": graph["snapshot"],
              "query": query, "coverage": coverage}
    result_key = "paths" if mode == "path" else "callers"
    if graph["status"] == "unknown" or (mode == "path" and all(node["id"] != target for node in document["nodes"])):
        return {**result, result_key: [], "status": "unknown", "reason": "unknown_node"}
    if file is not None and all(node.get("path") != file for node in document["nodes"]):
        return {**result, result_key: [], "status": "unknown", "reason": "unknown_file"}

    truncated = graph["truncated"]
    if mode == "path":
        rows, work, path_truncated = _paths(graph, seed, target, direction, budget)
        rows.sort(key=lambda path: (len(path["steps"]), tuple(step["edge"]["id"] for step in path["steps"])))
        coverage.update(pathLimit=budget.paths, pathWork=work)
        truncated |= path_truncated
    else:
        rows = _callers(graph)
    coverage["completeWithinScope"] = not truncated
    status = "incomplete" if truncated else "supported" if rows else "no_match"
    return {**result, result_key: rows, "status": status}
