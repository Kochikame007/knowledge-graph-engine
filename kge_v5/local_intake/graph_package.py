"""Portable, revision-pinned export and traversal of a Java graph with cited Markdown."""

from collections import deque
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from kge_v5.graph.explorer import render_data
from kge_v5.local_go.bundle import MAX_BUNDLE, _id
from kge_v5.local_java import graph as java
from kge_v5.sources.registry import RegistryError

from . import attachment, document, planning


SCHEMA = "kge-graph-package/1"
BATCH_SCHEMA = "kge-graph-package/2"
ONTOLOGY = {
    "schemaVersion": "kge-graph-package-ontology/1",
    "nodeKinds": sorted([*java.KINDS, "Document", "Passage"]),
    "predicates": {**{name: list(kinds) for name, kinds in java.RELATIONS.items()},
                   "HAS_PASSAGE": ["Document", "Passage"], "RELATED_TO": ["Passage", "MavenModule"]},
}
AREAS = {
    "repo": ("Repository", {"MavenProject", "MavenModule", "JavaHandler"}),
    "architecture": ("Architecture", {"MavenModule", "APIEndpoint"}),
    "domain": ("Domain", set()),
    "libs": ("Libraries", set()),
    "docs": ("Documents", {"Document", "Passage"}),
}
_INVALID = "INVALID_GRAPH_PACKAGE"
_STATIC = {"index.json", "ontology.json", "viewer.html", "indexes/nodes.jsonl", "indexes/edges.jsonl",
           "indexes/adjacency.jsonl", "evidence/citations.jsonl", "evidence/excerpts.jsonl", "repo/coverage.json",
           *(f"{name}/index.json" for name in AREAS)}
_SHARD = re.compile(r"graph/(nodes|edges)-[0-9]{4}\.jsonl")
_ROWS_PER_SHARD = 2048


def add_commands(commands):
    package = commands.add_parser("package", help="Export or read one self-contained graph package")
    actions = package.add_subparsers(dest="package_action", required=True)
    export = actions.add_parser("export", help="Export a validated Java graph and confirmed Markdown attachment")
    export.add_argument("--base", type=Path, required=True)
    export.add_argument("--attachment", type=Path, required=True)
    export.add_argument("--attachment-revision", required=True)
    export.add_argument("--output", type=Path, required=True)
    verify = actions.add_parser("verify", help="Verify the exact graph package")
    trace = actions.add_parser("trace", help="Find the shortest cited path in one direction")
    for action in (verify, trace):
        action.add_argument("directory", type=Path)
    trace.add_argument("seed")
    trace.add_argument("target")
    trace.add_argument("--direction", choices=("incoming", "outgoing"), required=True)
    for action in (export, verify, trace):
        action.add_argument("--revision", required=True)
        action.add_argument("--json", action="store_true")


def _require(condition):
    if not condition:
        raise RegistryError(_INVALID)


def _read(path, limit=MAX_BUNDLE):
    return planning._read_file(planning.local_path(path), limit, _INVALID)


def _json(raw):
    value = json.loads(raw)
    _require(type(value) is dict and attachment._encode(value) == raw)
    return value


def _compose(base, overlay, markdown):
    """Preserve Java records and project only the confirmed Markdown passage."""
    nodes, edges = dict(base["nodes"]), dict(base["edges"])
    citations = dict(base["citations"])
    snapshot = markdown["snapshot"]
    passage = overlay["passage"]
    witness = overlay["attachment"]
    cite = passage["citation"]
    document_id = snapshot["documentId"]
    passage_id = _id("passage", document_id, cite["id"])
    heading = markdown["nodes"][passage["sectionId"]]["name"]
    _require(document_id not in nodes and passage_id not in nodes and cite["id"] not in citations)
    citations[cite["id"]] = cite
    nodes[document_id] = {"id": document_id, "kind": "Document", "label": snapshot["name"], "citations": [cite["id"]]}
    nodes[passage_id] = {"id": passage_id, "kind": "Passage", "label": heading,
                         "owner": document_id, "citations": [cite["id"]]}
    for start, relation, end, support in (
        (document_id, "HAS_PASSAGE", passage_id, [cite["id"]]),
        (passage_id, "RELATED_TO", witness["source"], [cite["id"], *witness["targetEvidenceIds"]]),
    ):
        key = _id("edge", start, relation, end)
        _require(key not in edges)
        edges[key] = {"id": key, "source": start, "target": end, "relation": relation, "citations": support}
        if relation == "RELATED_TO":
            edges[key]["provenance"] = {**witness["provenance"], "attachmentEdgeId": witness["id"],
                                        "attachmentRevision": overlay["revision"]}
    excerpt = {"id": cite["id"], "sourceId": document_id, "text": passage["text"]}
    return {"nodes": nodes, "edges": edges, "citations": citations, "excerpts": {excerpt["id"]: excerpt}}


def _adjacency(nodes, edges):
    adjacent = {key: {"id": key, "incoming": [], "outgoing": []} for key in sorted(nodes)}
    for key, edge in sorted(edges.items()):
        adjacent[edge["source"]]["outgoing"].append(key)
        adjacent[edge["target"]]["incoming"].append(key)
    return adjacent


def _area_indexes(nodes):
    areas = {}
    for name, (label, kinds) in AREAS.items():
        ids = sorted(key for key, node in nodes.items() if node["kind"] in kinds)
        areas[name] = {"label": label, "status": "represented" if ids else "empty" if kinds else "unsupported",
                       "nodeIds": ids}
    return areas


def _records(model, summary, schema=SCHEMA):
    """Create machine files with stable record order and independently derived indexes."""
    files = {}

    def table(name, rows):
        files[name] = (b"".join(map(attachment._encode, rows)), len(rows))

    for kind in ("nodes", "edges"):
        records = [item for _, item in sorted(model[kind].items())]
        lookup = []
        for offset in range(0, len(records), _ROWS_PER_SHARD):
            path = f"graph/{kind}-{offset // _ROWS_PER_SHARD + 1:04d}.jsonl"
            chunk = records[offset:offset + _ROWS_PER_SHARD]
            table(path, chunk)
            for row, record in enumerate(chunk, 1):
                item = {"id": record["id"], "file": path, "row": row}
                if kind == "nodes":
                    item.update(label=record["label"], kind=record["kind"])
                lookup.append(item)
        table(f"indexes/{kind}.jsonl", lookup)
    table("indexes/adjacency.jsonl", list(_adjacency(model["nodes"], model["edges"]).values()))
    for name in ("citations", "excerpts"):
        table(f"evidence/{name}.jsonl", [item for _, item in sorted(model[name].items())])
    counts = {name: len(rows) for name, rows in model.items()}
    areas = _area_indexes(model["nodes"])
    index = {"schemaVersion": schema, "counts": counts, "runtime": summary["runtime"],
             "areas": {name: {"path": f"{name}/index.json", "label": area["label"],
                              "status": area["status"], "count": len(area["nodeIds"])} for name, area in areas.items()},
             "coverage": "repo/coverage.json", "ontology": "ontology.json", "viewer": "viewer.html"}
    coverage = summary["coverage"]
    objects = {"index.json": index, "ontology.json": ONTOLOGY, "repo/coverage.json": coverage,
               **{f"{name}/index.json": area for name, area in areas.items()}}
    files.update({name: (attachment._encode(value), None) for name, value in objects.items()})
    return files


def _viewer(model, summary):
    template = Path(__file__).with_name("graph_package.html").read_text(encoding="utf-8")
    payload = {**model, "areas": _area_indexes(model["nodes"]), "name": summary["snapshot"]["repository"],
               "adjacency": _adjacency(model["nodes"], model["edges"])}
    if any("supports" in excerpt for excerpt in model["excerpts"].values()):
        payload["excerptLookup"] = {cite: excerpt["id"] for excerpt in model["excerpts"].values()
                                    for cite in excerpt["supports"]}
    return template.replace("__KGE_PACKAGE_DATA__", render_data(payload), 1).encode("utf-8")


def export(args):
    from kge_v5.local_java.build_service import viewer_coverage

    output = planning.local_path(args.output, fresh=True)
    inputs = [planning.local_path(path) for path in (args.base, args.attachment)]
    if any(output.is_relative_to(path) for path in inputs):
        raise RegistryError("OUTPUT_WITHIN_SOURCE")
    if output.exists():
        raise RegistryError("OUTPUT_NOT_EMPTY")
    expected, supplied = inputs
    base = java.decode(_read(expected / "graph.json"), args.revision)
    overlay, associated_base, markdown = attachment._load(supplied, args.attachment_revision)
    _require(associated_base == base)
    summary = _json(_read(expected / "summary.json"))
    viewer_coverage(base, summary)
    model = _compose(base, overlay, markdown)
    return publish(output, model, summary, schema=SCHEMA,
                   sources={"git": base["snapshot"], "markdown": markdown["snapshot"]},
                   revisions={"java": base["revision"], "attachment": overlay["revision"]})


def publish(output, model, summary, *, schema, sources, revisions):
    files = _records(model, summary, schema)
    files["viewer.html"] = (_viewer(model, summary), None)
    adapters = {"java": java.SCHEMA, "markdown": document.SCHEMA}
    adapters["attachment"] = attachment.SCHEMA if schema == SCHEMA else "kge-document-batch/1"
    payload = {"schemaVersion": schema, "ontologyVersion": ONTOLOGY["schemaVersion"],
               "adapterVersions": adapters, "sources": sources, "inputRevisions": revisions,
               "files": {name: {"sha256": sha256(raw).hexdigest(), "bytes": len(raw), **(
                   {"records": rows} if rows is not None else {})} for name, (raw, rows) in sorted(files.items())}}
    manifest = {**payload, "revision": _id("rev", payload)}
    with TemporaryDirectory(prefix=".kge-pack-", dir=output.parent) as directory:
        staged = Path(directory) / "package"
        staged.mkdir()
        for name, (raw, _) in files.items():
            path = staged / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(raw)
        (staged / "manifest.json").write_bytes(attachment._encode(manifest))
        _load(staged, manifest["revision"])
        if output.exists():
            raise RegistryError("OUTPUT_NOT_EMPTY")
        staged.rename(output)
    return {"revision": manifest["revision"], "status": "exported", "manifest": "manifest.json", "viewer": "viewer.html",
            "counts": {name: len(rows) for name, rows in model.items()}}


def _load(directory, expected, *, include_manifest=False, max_total_bytes=None):
    """Verify the pinned manifest, declared file bytes, graph references and regenerated indexes."""
    try:
        manifest = _json(_read(directory / "manifest.json", 1024 * 1024))
        if manifest["revision"] != expected:
            raise RegistryError("REVISION_MISMATCH")
        payload = {key: value for key, value in manifest.items() if key != "revision"}
        schema = manifest["schemaVersion"]
        _require(schema in {SCHEMA, BATCH_SCHEMA} and manifest["revision"] == _id("rev", payload))
        entries = manifest["files"]
        _require(type(entries) is dict and len(entries) <= 256 and _STATIC <= entries.keys())
        files = {}
        model = {name: {} for name in ("nodes", "edges", "citations", "excerpts")}
        for name, metadata in sorted(entries.items()):
            shard = _SHARD.fullmatch(name)
            _require(name in _STATIC or shard is not None)
            limit = MAX_BUNDLE
            if max_total_bytes is not None:
                size = metadata["bytes"]
                _require(type(size) is int and 0 <= size <= max_total_bytes)
                max_total_bytes -= size
                limit = min(limit, size)
            raw = _read(directory / name, limit)
            _require(len(raw) == metadata["bytes"] and sha256(raw).hexdigest() == metadata["sha256"])
            files[name] = raw
            group = shard[1] if shard else {"evidence/citations.jsonl": "citations",
                                           "evidence/excerpts.jsonl": "excerpts"}.get(name)
            if not group:
                continue
            lines = raw.splitlines(keepends=True)
            _require(len(lines) == metadata["records"])
            for line in lines:
                item = _json(line)
                _require(item["id"] not in model[group])
                model[group][item["id"]] = item
        _validate_model(model, manifest["sources"], schema)
        summary = {"runtime": _json(files["index.json"])["runtime"], "coverage": _json(files["repo/coverage.json"])}
        regenerated = _records(model, summary, schema)
        _require(files.keys() == regenerated.keys() | {"viewer.html"})
        for name, (raw, count) in regenerated.items():
            _require(files[name] == raw and entries[name].get("records") == count)
        return (model, manifest) if include_manifest else model
    except RegistryError as error:
        if error.code in {_INVALID, "REVISION_MISMATCH"}:
            raise
        raise RegistryError(_INVALID) from None
    except (OSError, KeyError, TypeError, ValueError, AttributeError, RecursionError):
        raise RegistryError(_INVALID) from None


def _validate_model(model, sources, schema):
    nodes, edges, citations, excerpts = (model[key] for key in ("nodes", "edges", "citations", "excerpts"))
    _require(bool(nodes) and (schema == BATCH_SCHEMA or bool(edges) and len(excerpts) == 1))
    for item in [*nodes.values(), *edges.values()]:
        _require(bool(item["citations"]) and set(item["citations"]) <= citations.keys())
    for node in nodes.values():
        _require(node["kind"] in ONTOLOGY["nodeKinds"] and ("owner" not in node or node["owner"] in nodes))
    for key, edge in edges.items():
        source, relation, target = (edge[field] for field in ("source", "relation", "target"))
        _require(key == _id("edge", source, relation, target)
                 and [nodes[source]["kind"], nodes[target]["kind"]] == ONTOLOGY["predicates"][relation])
    for key, excerpt in excerpts.items():
        raw = excerpt["text"].encode("utf-8")
        if schema == SCHEMA:
            support = {key: excerpt["sourceId"]}
            snapshots = {sources["markdown"]["documentId"]: sources["markdown"]}
        else:
            support, snapshots = excerpt["supports"], sources["markdown"]
            _require(bool(support) and key == _id("excerpt", sha256(raw).hexdigest()))
        for citation_id, source_id in support.items():
            cite, source = citations[citation_id], snapshots[source_id]
            locator = {field: value for field, value in cite.items() if field != "id"}
            _require(source_id == source["documentId"] and cite["path"] == source["name"]
                     and citation_id == _id("cite", source, locator)
                     and 0 <= cite["startByte"] < cite["endByte"] <= source["bytes"]
                     and len(raw) == cite["endByte"] - cite["startByte"] and sha256(raw).hexdigest() == cite["sha256"])


def trace(model, seed, target, direction):
    nodes, edges = model["nodes"], model["edges"]
    if seed not in nodes or target not in nodes:
        raise RegistryError("PACKAGE_NODE_NOT_FOUND")
    adjacency = _adjacency(nodes, edges)
    side = "target" if direction == "outgoing" else "source"
    steps = {seed: None}
    pending = deque([seed])
    while pending and target not in steps:
        node = pending.popleft()
        for key in adjacency[node][direction]:
            neighbor = edges[key][side]
            if neighbor not in steps:
                pending.append(neighbor)
                steps[neighbor] = (node, key)
    if target not in steps:
        return {"outcome": "no_match", "nodes": [], "edges": [], "citations": [], "excerpts": []}
    ordered_nodes, ordered_edges = [target], []
    while steps[ordered_nodes[-1]] is not None:
        previous, key = steps[ordered_nodes[-1]]
        ordered_nodes.append(previous)
        ordered_edges.append(edges[key])
    ordered_edges.reverse()
    selected = [nodes[key] for key in reversed(ordered_nodes)]
    support = {key for row in [*selected, *ordered_edges] for key in row["citations"]}
    return {"outcome": "matched", "nodes": selected, "edges": ordered_edges,
            "citations": [model["citations"][key] for key in sorted(support)],
            "excerpts": [excerpt for key, excerpt in sorted(model["excerpts"].items())
                         if key in support or set(excerpt.get("supports", ())) & support]}


def run(args):
    if args.package_action == "export":
        return export(args)
    model = _load(args.directory, args.revision)
    if args.package_action == "trace":
        return {"revision": args.revision, "direction": args.direction,
                **trace(model, args.seed, args.target, args.direction)}
    return {"revision": args.revision, "status": "verified", "counts": {name: len(rows) for name, rows in model.items()}}
