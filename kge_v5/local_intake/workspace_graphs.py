"""Serve bounded graph projections from verified local build artifacts."""

from collections import defaultdict, deque
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import re

from kge_v5.graph.compiler import canonical_json
from kge_v5.local_go import bundle as go_bundle, declarations as go_declarations
from kge_v5.local_go.build_service import render_viewer as render_go_viewer
from kge_v5.local_java import graph as java_graph
from kge_v5.local_java.build_service import render_viewer as render_java_viewer
from kge_v5.sources.source import _portable_parts
from kge_v5.sources.registry import RegistryError

from . import graph_package, planning

_MAX_ARTIFACT = 32 * 1024 * 1024
_REVISION = re.compile(r"rev:[0-9a-f]{64}")
_VIEW_NODES = 160
_VIEW_EDGES = 300
_GO_FILES = ("bundle.json", "declarations.json", "summary.json", "viewer.html")


def _read(directory, filename, maximum=_MAX_ARTIFACT):
    return planning._read_file(planning.local_path(directory / filename), maximum, "WORKSPACE_GRAPH_BUDGET")


def _object(directory, filename):
    raw = _read(directory, filename)
    value = json.loads(raw)
    if raw != (canonical_json(value) + "\n").encode():
        raise RegistryError("WORKSPACE_GRAPH_INVALID")
    return value


def _go(directory, revision, html, frozen):
    """Join the unchanged base and declarations, validating closure without source reads."""
    names = _GO_FILES[:-1]
    raw = {name: _read(directory, name) for name in names}
    if frozen and any(sha256(data).hexdigest() != frozen[name] for name, data in
                      (*raw.items(), ("viewer.html", html))):
        raise RegistryError("WORKSPACE_GRAPH_INVALID")
    base, addition, summary = (json.loads(raw[name]) for name in names)
    tree = summary["tree"]
    if (any((canonical_json(value) + "\n").encode() != raw[name]
            for name, value in zip(names, (base, addition, summary)))
            or go_bundle.revision(base) != revision or summary["revision"] != revision
            or summary["snapshot"] != base["snapshot"] or addition["baseRevision"] != revision
            or addition["schemaVersion"] != go_declarations.VERSION or addition["snapshot"] != base["snapshot"]
            or addition["tree"] != tree or not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", tree)
            or addition["revision"] != "decl:" + go_bundle._digest(
                {key: value for key, value in addition.items() if key != "revision"})
            or summary["declarations"]["revision"] != addition["revision"]):
        raise RegistryError("WORKSPACE_GRAPH_INVALID")
    go_bundle.validate(base)
    if "topology" in summary:
        # Keep the standalone renderer as the authority for this optional
        # projection until the workspace can expose all of its cited records.
        raise RegistryError("WORKSPACE_GO_TOPOLOGY_UNSUPPORTED")
    joined = {name: {item["id"]: item for item in (*base[name], *addition[name])}
              for name in ("nodes", "edges", "evidence")}
    identifiers = [item["id"] for name in joined for item in (*base[name], *addition[name])]
    if len(set(identifiers)) != len(identifiers) or len(identifiers) > 60000:
        raise RegistryError("WORKSPACE_GRAPH_INVALID")
    snapshot = {**base["snapshot"], "tree": tree}
    coverage = summary["coverage"]
    if coverage["trackedEntries"] != len(coverage["pathCoverage"]):
        raise RegistryError("WORKSPACE_GRAPH_INVALID")
    if not frozen:
        payload = {"bundle": base, "revision": revision, "tree": tree, "profile": coverage["profile"],
                   "declarations": addition, "trackedEntries": coverage["trackedEntries"]}
        if render_go_viewer(payload).replace("\n", os.linesep).encode() != html:
            raise RegistryError("WORKSPACE_GRAPH_INVALID")
    path_nodes = joined["nodes"]
    for item in addition["nodes"]:
        path, kind = item["path"], item["kind"]
        _portable_parts(path.encode(), {})
        if kind not in go_declarations.vocabulary()["nodeKinds"]:
            raise RegistryError("WORKSPACE_GRAPH_INVALID")
        identity = (go_bundle._id("file", snapshot["repositoryId"], path) if kind == "File" else
                    go_bundle._id("decl-node", snapshot["repositoryId"], kind, path, item["identity"]))
        if item["id"] != identity:
            raise RegistryError("WORKSPACE_GRAPH_INVALID")
    citations = {}
    for item in joined["evidence"].values():
        file = path_nodes[item["fileId"]]
        if (file["kind"] != "File" or type(item["startLine"]) is not int or type(item["endLine"]) is not int
                or not 1 <= item["startLine"] <= item["endLine"] or not re.fullmatch(r"[0-9a-f]{64}", item["sha256"])):
            raise RegistryError("WORKSPACE_GRAPH_INVALID")
        citations[item["id"]] = {**item, "path": file["path"], "scope": "lines"}
    for item in addition["evidence"]:
        if item["id"] != go_bundle._id("decl-ev", snapshot["commit"], item["fileId"], item["startLine"],
                                       item["endLine"], item["sha256"]):
            raise RegistryError("WORKSPACE_GRAPH_INVALID")
    for item in addition["edges"]:
        relation, start, end, witness = (item[key] for key in ("type", "from", "to", "evidenceId"))
        source, target = path_nodes[start], path_nodes[end]
        left, right = go_declarations.ENDPOINTS[relation]
        if (source["kind"] != left or target["kind"] not in right or source["path"] != citations[witness]["path"]
                or item["id"] != go_bundle._id("decl-edge", relation, start, end, witness)):
            raise RegistryError("WORKSPACE_GRAPH_INVALID")
    by_node = defaultdict(set)
    edges = {}
    for key, item in joined["edges"].items():
        source, target, citation = (item[field] for field in ("from", "to", "evidenceId"))
        if source not in path_nodes or target not in path_nodes or citation not in citations:
            raise RegistryError("WORKSPACE_GRAPH_INVALID")
        edges[key] = {"id": key, "source": source, "target": target, "relation": item["type"], "citations": [citation]}
        by_node[source].add(citation)
        by_node[target].add(citation)
    nodes = {key: {**item, "label": item.get("name") or item.get("path") or key,
                   "citations": sorted(by_node[key])} for key, item in path_nodes.items()}
    vocabulary = go_declarations.vocabulary()
    vocabulary["nodeKinds"] = sorted(set(vocabulary["nodeKinds"]) | {"Symbol"})
    vocabulary["predicates"].update({"DECLARES": {"sourceKind": "File", "targetKinds": ["Symbol"]},
                                     "REFERENCES": {"sourceKind": "Symbol", "targetKinds": ["File", "Symbol"]},
                                     "CALLS": {"sourceKind": "Symbol", "targetKinds": ["Symbol"]}})
    return {"nodes": nodes, "edges": edges, "citations": citations}, snapshot, summary, vocabulary


@dataclass
class Graph:
    directory: Path
    metadata: dict
    nodes: dict
    edges: dict
    citations: dict
    ontology: dict
    issues: tuple
    viewer_digest: str
    excerpts: dict

    @property
    def ref(self):
        return {key: self.metadata[key] for key in ("graphId", "revision", "kind")}

    @property
    def fingerprint(self):
        return sha256(canonical_json([self.metadata, self.viewer_digest]).encode()).hexdigest()

    def offline(self):
        raw = _read(self.directory, "viewer.html")
        if sha256(raw).hexdigest() != self.viewer_digest:
            raise RegistryError("WORKSPACE_GRAPH_INVALID")
        return raw

    def overview(self):
        by_relation = defaultdict(list)
        for edge in self.edges.values():
            by_relation[edge["relation"]].append(edge)
        # Round-robin sampling keeps distinct native relationships visible.
        # Isolated nodes use the remaining space after cited connections.
        groups = deque(deque(by_relation[key]) for key in sorted(by_relation))
        ids = {}
        while groups and len(ids) < _VIEW_NODES:
            group = groups.popleft()
            edge = group.popleft()
            endpoints = (edge["source"], edge["target"])
            if len(ids.keys() | set(endpoints)) <= _VIEW_NODES:
                ids.update(dict.fromkeys(endpoints))
            if group:
                groups.append(group)
        for identifier in self.nodes:
            if len(ids) >= _VIEW_NODES:
                break
            ids[identifier] = None
        nodes = [self.nodes[identifier] for identifier in ids]
        edges = [edge for edge in self.edges.values() if {edge["source"], edge["target"]} <= ids.keys()][:_VIEW_EDGES]
        return {"nodes": nodes, "edges": edges, "nodeCount": len(self.nodes), "edgeCount": len(self.edges),
                "truncated": len(nodes) < len(self.nodes) or len(edges) < len(self.edges)}

    def catalog(self, query):
        if query.keys() - {"q", "kind", "owner", "limit", "cursor"} or any(len(v) != 1 for v in query.values()):
            raise RegistryError("INVALID_WORKSPACE_QUERY")
        filters = {key: query.get(key, [""])[0] for key in ("q", "kind", "owner")}
        if any(len(value) > 200 for value in filters.values()):
            raise RegistryError("INVALID_WORKSPACE_QUERY")
        limit = query.get("limit", ["100"])[0]
        if not re.fullmatch(r"[1-9][0-9]{0,2}", limit) or (limit := int(limit)) > 200:
            raise RegistryError("INVALID_WORKSPACE_QUERY")
        scope = sha256(canonical_json([self.ref, filters]).encode()).hexdigest()
        offset = 0
        if "cursor" in query:
            match = re.fullmatch(r"([0-9a-f]{64})\.([1-9][0-9]{0,8})", query["cursor"][0])
            if not match or match[1] != scope:
                raise RegistryError("INVALID_WORKSPACE_QUERY")
            offset = int(match[2])
        q, kind, owner = (filters[key] for key in ("q", "kind", "owner"))
        nodes = [node for node in self.nodes.values() if (not kind or node["kind"] == kind)
                 and (not owner or node.get("owner") == owner)
                 and (not q or q.casefold() in " ".join((node["label"], node["id"],
                            *(self.citations[cite]["path"] for cite in node["citations"]))).casefold())]
        nodes.sort(key=lambda node: (node["label"].casefold(), node["id"]))
        if offset and offset >= len(nodes):
            raise RegistryError("INVALID_WORKSPACE_QUERY")
        end = offset + limit
        return {"nodes": nodes[offset:end], "total": len(self.nodes), "matched": len(nodes),
                "nextCursor": f"{scope}.{end}" if end < len(nodes) else None}

    def relationships(self, node_id):
        if node_id not in self.nodes:
            raise RegistryError("WORKSPACE_NOT_FOUND")
        return {"nodeId": node_id, "incoming": [edge for edge in self.edges.values() if edge["target"] == node_id],
                "outgoing": [edge for edge in self.edges.values() if edge["source"] == node_id]}

    def path(self, body):
        seed, target, direction = (body.get(field) for field in ("seed", "target", "direction"))
        if (type(seed) is not str or type(target) is not str
                or direction not in ("incoming", "outgoing", "both")):
            raise RegistryError("INVALID_WORKSPACE_QUERY")
        if seed not in self.nodes or target not in self.nodes:
            return {"outcome": "no_match", "nodes": [], "edges": [], "citations": [], "truncated": False}
        neighbors = {node_id: [] for node_id in self.nodes}
        for edge in self.edges.values():
            if direction in ("outgoing", "both"):
                neighbors[edge["source"]].append((edge["target"], edge))
            if direction in ("incoming", "both"):
                neighbors[edge["target"]].append((edge["source"], edge))
        pending = deque([seed])
        previous = {seed: None}
        while pending:
            node_id = pending.popleft()
            if node_id == target:
                path, edges = [target], []
                while previous[node_id] is not None:
                    node_id, edge = previous[node_id]
                    path.append(node_id)
                    edges.append(edge)
                path.reverse()
                edges.reverse()
                ids = sorted({citation for edge in edges for citation in edge["citations"]})
                return {"outcome": "matched", "nodes": [self.nodes[item] for item in path],
                        "edges": edges, "citations": [self.citations[item] for item in ids], "truncated": False}
            for item, edge in neighbors[node_id]:
                if item not in previous:
                    previous[item] = (node_id, edge)
                    pending.append(item)
        return {"outcome": "no_match", "nodes": [], "edges": [], "citations": [], "truncated": False}

    def read(self, suffix, query):
        if suffix != ["nodes"] and query:
            raise RegistryError("INVALID_WORKSPACE_QUERY")
        match suffix:
            case []:
                return self.metadata
            case ["overview"]:
                return self.overview()
            case ["nodes"]:
                return self.catalog(query)
            case ["nodes", node_id] if node_id in self.nodes:
                return {"node": self.nodes[node_id]}
            case ["nodes", node_id, "relationships"]:
                return self.relationships(node_id)
            case ["coverage"]:
                return {"coverage": self.metadata["coverage"]}
            case ["ontology"]:
                return {"ontology": self.ontology}
            case ["unresolved"]:
                return {"items": list(self.issues), "total": len(self.issues)}
            case ["evidence", citation_id] if citation_id in self.citations:
                return {"citation": self.citations[citation_id], "excerpt": self.excerpts.get(citation_id)}
        raise RegistryError("WORKSPACE_NOT_FOUND")


def load(directory, kind, revision, *, frozen=None, label=None):
    """Validate native graph artifacts and bind the corresponding offline viewer."""
    if not isinstance(revision, str) or not _REVISION.fullmatch(revision):
        raise RegistryError("WORKSPACE_GRAPH_INVALID")
    try:
        html = _read(directory, "viewer.html")
        digest = sha256(html).hexdigest()
        if kind == "java":
            model = java_graph.decode(_read(directory, "graph.json", java_graph.MAX_BUNDLE), revision)
            summary = _object(directory, "summary.json")
            if html != render_java_viewer(model, summary).replace("\n", os.linesep).encode():
                raise RegistryError("WORKSPACE_GRAPH_INVALID")
            snapshot, ontology = model["snapshot"], model["vocabulary"]
            issues = tuple({"id": item, "reason": "ambiguous_endpoint"} for item in model["ambiguousEndpointIds"])
            excerpts = {}
        elif kind == "package":
            model, manifest = graph_package._load(directory, revision, include_manifest=True,
                                                   max_total_bytes=_MAX_ARTIFACT)
            if digest != manifest["files"]["viewer.html"]["sha256"]:
                raise RegistryError("WORKSPACE_GRAPH_INVALID")
            snapshot = manifest["sources"]["git"]
            ontology = graph_package.ONTOLOGY
            summary = {"coverage": _object(directory, "repo/coverage.json")}
            issues = ()
            excerpts = {citation: excerpt["text"] for key, excerpt in model["excerpts"].items()
                        for citation in excerpt.get("supports", {key: None})}
        elif kind == "go":
            model, snapshot, summary, ontology = _go(directory, revision, html, frozen)
            issues, excerpts = (), {}
            if not label:
                label = _object(directory, "plan.json")["source"]["repository"]
        else:
            raise RegistryError("WORKSPACE_GRAPH_UNSUPPORTED")
        graph_id = "graph:" + sha256(canonical_json([kind, snapshot["repositoryId"]]).encode()).hexdigest()
        native = {}
        if kind == "go":
            native = {"baseRevision": revision, "declarationsRevision": summary["declarations"]["revision"]}
            revision = "rev:" + sha256(canonical_json([native, summary["coverage"], digest]).encode()).hexdigest()
        metadata = {"graphId": graph_id, "revision": revision, "kind": kind, **native,
                    "label": label or snapshot.get("repository", "Repository"), "nodeCount": len(model["nodes"]),
                    "edgeCount": len(model["edges"]), "coverage": summary["coverage"], "sourcePins": snapshot}
        return Graph(directory, metadata, model["nodes"], model["edges"], model["citations"],
                     ontology, issues, digest, excerpts)
    except RegistryError as error:
        if error.code == "WORKSPACE_GO_TOPOLOGY_UNSUPPORTED":
            raise
        raise RegistryError("WORKSPACE_GRAPH_INVALID") from None
    except (KeyError, OSError, TypeError, ValueError, AttributeError, RecursionError):
        raise RegistryError("WORKSPACE_GRAPH_INVALID") from None


def retained_go(arguments):
    """Admit a retained comparison graph only with a pin and all four file digests."""
    path, revision, label, *digests = arguments
    if not 1 <= len(label) <= 100 or not all(re.fullmatch(r"[0-9a-f]{64}", digest) for digest in digests):
        raise RegistryError("INVALID_WORKSPACE_GRAPH_ENROLLMENT")
    return load(planning.local_path(Path(path)), "go", revision,
                frozen=dict(zip(_GO_FILES, digests)), label=label)
