"""Static standalone Markdown graph and exact artifact-only reads."""

from hashlib import sha256
import json
from pathlib import Path
import re

from kge_v5.graph.compiler import canonical_json
from kge_v5.graph.explorer import render_data
from kge_v5.local_go.bundle import _id, _line_bytes
from kge_v5.local_go.declared_text import markdown
from kge_v5.sources.registry import RegistryError
from kge_v5.sources.source import _portable_parts

from .planning import MAX_DOCUMENT_GRAPH_BYTES, MAX_HEADINGS, local_path


SCHEMA = "kge-local-markdown/1"
_DIGEST = re.compile(r"[0-9a-f]{64}")


def _citation(snapshot, data, start, stop, lines=None):
    fields = {"path": snapshot["name"], "scope": "lines" if lines else "whole-file",
              "startByte": start, "endByte": stop, "sha256": sha256(data[start:stop]).hexdigest()}
    if lines:
        fields.update(startLine=lines[0], endLine=lines[1])
    return {"id": _id("cite", snapshot, fields), **fields}


def project(binding, data, *, paragraph_owners=None):
    path = Path(binding["path"])
    snapshot = {"documentId": binding["documentId"], "name": path.name, "sha256": binding["sha256"],
                "bytes": len(data)}
    document_id = snapshot["documentId"]
    file_citation = _citation(snapshot, data, 0, len(data))
    root = {"id": document_id, "kind": "Document", "name": path.name, "citations": [file_citation["id"]]}
    nodes, edges, citations = {document_id: root}, {}, {file_citation["id"]: file_citation}
    lines = _line_bytes(data)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    text = [line.decode("utf-8-sig" if index == 0 else "utf-8").rstrip("\r\n")
            for index, line in enumerate(lines)]
    omissions = {}
    headings, _ = markdown(text, omissions=omissions, paragraph_owners=paragraph_owners)
    if len(headings) > MAX_HEADINGS:
        omissions["heading_budget"] = len(headings) - MAX_HEADINGS
    for name, level, _, start, end in headings[:MAX_HEADINGS]:
        evidence = _citation(snapshot, data, offsets[start - 1], offsets[end], (start, end))
        citations[evidence["id"]] = evidence
        item = _id("section", document_id, start, end, level, name)
        nodes[item] = {"id": item, "kind": "Section", "name": name, "level": level,
                       "citations": [evidence["id"]]}
        link = _id("edge", document_id, "HAS_SECTION", item)
        edges[link] = {"id": link, "source": document_id, "relation": "HAS_SECTION", "target": item,
                       "citations": [evidence["id"]]}
    payload = {"schemaVersion": SCHEMA, "snapshot": snapshot, "nodes": nodes, "edges": edges,
               "citations": citations}
    graph = {**payload, "revision": _id("rev", payload)}
    coverage = {"trackedEntries": 1, "admittedEntries": 1, "representedEntries": 1,
                "observedHeadings": len(headings), "representedHeadings": len(edges), "omissions": omissions}
    return graph, {"schemaVersion": SCHEMA, "snapshot": snapshot, "revision": graph["revision"], "coverage": coverage}


def write(output, binding, data):
    graph, summary = project(binding, data)
    encoded = (canonical_json(graph) + "\n").encode()
    if len(encoded) > MAX_DOCUMENT_GRAPH_BYTES:
        raise RegistryError("LOCAL_MARKDOWN_GRAPH_BUDGET_EXCEEDED")
    output.mkdir()
    (output / "graph.json").write_bytes(encoded)
    (output / "summary.json").write_bytes((canonical_json(summary) + "\n").encode())
    template = Path(__file__).with_name("document.html").read_text(encoding="utf-8")
    (output / "viewer.html").write_text(template.replace("__KGE_LOCAL_DOCUMENT__", render_data(graph), 1),
                                       encoding="utf-8")
    return {"revision": graph["revision"], "snapshot": graph["snapshot"], "coverage": summary["coverage"],
            "artifacts": {"graph": "graph.json", "coverage": "summary.json", "viewer": "viewer.html"}}


def _require(condition):
    if not condition:
        raise RegistryError("INVALID_LOCAL_MARKDOWN_GRAPH")


def _validate(graph):
    snapshot = graph["snapshot"]
    nodes, edges, citations = graph["nodes"], graph["edges"], graph["citations"]
    root_id = snapshot["documentId"]
    _require(graph["schemaVersion"] == SCHEMA and re.fullmatch(r"document:[0-9a-f]{64}", root_id)
             and _DIGEST.fullmatch(snapshot["sha256"]) and type(snapshot["bytes"]) is int and snapshot["bytes"] >= 0
             and len(_portable_parts(snapshot["name"].encode(), {})) == 1 and len(nodes) <= MAX_HEADINGS + 1
             and len(edges) == len(nodes) - 1 and len(citations) == len(nodes))
    _require(graph["revision"] == _id("rev", {key: value for key, value in graph.items() if key != "revision"}))
    owned, used = set(), set()
    for identifier, node in nodes.items():
        citation_id, = node["citations"]
        loc = citations[citation_id]
        start, stop = loc["startByte"], loc["endByte"]
        _require(node["id"] == identifier and loc["path"] == snapshot["name"] and citation_id == loc["id"]
                 and citation_id == _id("cite", snapshot, {key: value for key, value in loc.items() if key != "id"})
                 and type(start) is int and type(stop) is int and 0 <= start <= stop <= snapshot["bytes"]
                 and _DIGEST.fullmatch(loc["sha256"]) and isinstance(node["name"], str))
        used.add(citation_id)
        if identifier == root_id:
            _require(node["kind"] == "Document" and node["name"] == snapshot["name"] and loc["scope"] == "whole-file"
                     and start == 0 and stop == snapshot["bytes"] and loc["sha256"] == snapshot["sha256"])
        else:
            level, first, last = node["level"], loc["startLine"], loc["endLine"]
            _require(node["kind"] == "Section" and loc["scope"] == "lines" and type(level) is int and 1 <= level <= 6
                     and type(first) is int and type(last) is int and 1 <= first <= last
                     and start < stop and bool(node["name"])
                     and identifier == _id("section", root_id, first, last, level, node["name"]))
    for identifier, edge in edges.items():
        target = edge["target"]
        _require(edge["source"] == root_id and edge["relation"] == "HAS_SECTION" and target != root_id
                 and target not in owned and edge["citations"] == nodes[target]["citations"]
                 and identifier == edge["id"] == _id("edge", root_id, "HAS_SECTION", target))
        owned.add(target)
    _require(root_id in nodes and owned == nodes.keys() - {root_id} and used == citations.keys())


def read(directory, revision, seed=None):
    with local_path(directory / "graph.json").open("rb") as stream:
        graph = decode(stream.read(MAX_DOCUMENT_GRAPH_BYTES + 1), revision)
    if seed is None:
        return graph
    node = graph["nodes"].get(seed)
    scoped = [edge for edge in graph["edges"].values() if seed in (edge["source"], edge["target"])]
    ids = {item for edge in scoped for item in (edge["source"], edge["target"])}
    if node:
        ids.add(seed)
    nodes = {item: graph["nodes"][item] for item in sorted(ids)}
    locs = {item for record in nodes.values() for item in record["citations"]}
    return {"schemaVersion": SCHEMA, "snapshot": graph["snapshot"], "revision": revision, "seed": seed,
            "outcome": "matched" if node else "no_match", "nodes": nodes,
            "edges": {edge["id"]: edge for edge in scoped},
            "citations": {item: graph["citations"][item] for item in sorted(locs)}}


def decode(raw, revision):
    try:
        _require(len(raw) <= MAX_DOCUMENT_GRAPH_BYTES)
        graph = json.loads(raw)
        _require(raw == (canonical_json(graph) + "\n").encode())
        _validate(graph)
    except RegistryError:
        raise
    except (KeyError, TypeError, ValueError, RecursionError, AttributeError):
        raise RegistryError("INVALID_LOCAL_MARKDOWN_GRAPH") from None
    if graph["revision"] != revision:
        raise RegistryError("REVISION_MISMATCH")
    return graph
