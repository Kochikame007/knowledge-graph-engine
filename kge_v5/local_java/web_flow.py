"""Build and read a cited web-flow overlay without changing the Java base artifact."""

from functools import cache
from hashlib import sha256
from html import escape
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from kge_v5.graph.compiler import canonical_json
from kge_v5.local_go import source
from kge_v5.local_go.bundle import MAX_BUNDLE, _digest, _id
from kge_v5.local.artifacts import require_empty_output
from kge_v5.local_go.build_service import render_viewer
from kge_v5.sources.registry import RegistryError

from . import graph, thingsboard_web_proof as proof


SCHEMA = "kge-local-web-flow/1"
CONDITION = ("The dashboard uses the entity state controller outside edit mode, and the selected state "
             "needs to load an unresolved DEVICE entity. Effective routing and runtime are unknown.")
TRACE_RELATIONS = ("DECLARED_PAGE_REQUEST", "MATCHES_DECLARED_HANDLER")


def _json(path):
    with path.open("rb") as stream:
        data = stream.read(MAX_BUNDLE + 1)
    if len(data) > MAX_BUNDLE:
        raise RegistryError("WEB_FLOW_ARTIFACT_LIMIT")
    return json.loads(data)


def _extend(base, evidence, found, owners, tracked):
    snapshot = base["snapshot"]
    nodes, edges = dict(base["nodes"]), dict(base["edges"])

    def node(kind, label, path, owner, citations):
        identifier = _id("node", snapshot["repositoryId"], SCHEMA, kind, path, label)
        nodes[identifier] = {"id": identifier, "kind": kind, "label": label, "path": path,
                             "owner": owner, "citations": sorted(set(citations))}
        return identifier

    def edge(relation, start, end, citations=()):
        identifier = _id("edge", start, relation, end)
        support = set(nodes[start]["citations"] + nodes[end]["citations"] + list(citations))
        edges[identifier] = {"id": identifier, "source": start, "target": end, "relation": relation,
                             "citations": sorted(support)}
        return identifier

    front, back = owners
    page = node("UIPage", "Dashboard /dashboards/:dashboardId", proof.PAGE, front, found["page"])
    request = node("APIEndpoint", f"GET {found['path']}", proof.DEVICE, back, found["request"])
    handler = node("JavaHandler", found["symbol"], proof.CONTROLLER, back, found["handler"])
    edge("CONTAINS_PAGE", front, page)
    edge("CONTAINS_HANDLER", back, handler)
    trace = [edge(TRACE_RELATIONS[0], page, request, found["calls"]), edge(TRACE_RELATIONS[1], request, handler)]
    payload = {"schemaVersion": SCHEMA, "baseRevision": base["revision"], "snapshot": snapshot,
               "runtime": "unknown", "condition": CONDITION, "trace": trace, "trackedEntries": tracked,
               "nodes": nodes, "edges": edges, "citations": {**base["citations"], **evidence}}
    return {**payload, "revision": "rev:" + _digest(payload)}


def _render(document):
    nodes = document["nodes"]
    visual_nodes = []
    for item in nodes.values():
        module = item["kind"].startswith("Maven")
        scope = (item if module else nodes[item["owner"]])["key"][0]
        path = item.get("path")
        if path is None:
            path = item["key"][4] if item["kind"] == "JavaHandler" else (
                "pom.xml" if scope == "." else f"{scope}/pom.xml")
        map_label = {"UIPage": "Dashboard", "JavaHandler": item["label"].rsplit(".", 1)[-1]}.get(
            item["kind"], item["label"])
        visual_nodes.append({"id": item["id"], "name": item["label"], "kind": item["kind"], "path": path,
                             "mapLabel": map_label,
                             "category": "Modules" if module else "Application", "clusterFamily": "Modules",
                             "cluster": "Repository root" if scope == "." else scope.split("/")[0],
                             "evidenceIds": item["citations"]})
    visual_edges = [{"id": row["id"], "from": row["source"], "to": row["target"],
                     "type": row["relation"], "evidenceIds": row["citations"]} for row in document["edges"].values()]
    snapshot = document["snapshot"]
    title = "ThingsBoard · Repository map"
    counts = f"{len(visual_nodes):,} nodes · {len(visual_edges):,} directed relationships"
    represented = len({cite["path"] for cite in document["citations"].values()})
    payload = {"bundle": {"snapshot": snapshot, "nodes": visual_nodes, "edges": visual_edges,
                          "evidence": list(document["citations"].values())},
               "tree": snapshot["tree"], "revision": document["revision"], "trackedEntries": document["trackedEntries"],
               "presentation": {"title": title, "counts": counts, "sourceNote": document["condition"],
                                "representedPaths": represented, "openFull": True, "colorClusters": True,
                                "trace": document["trace"], "traceLabel": "Show Get Device path"}}
    first, second = (document["edges"][identifier] for identifier in document["trace"])
    labels = [nodes[identifier]["label"] for identifier in (first["source"], first["target"], second["target"])]
    steps = "".join(f"<li>{escape(label)}</li>" for label in labels)
    citations = "".join(f"<li>{escape(document['citations'][key]['path'])}:{document['citations'][key]['startLine']}</li>"
                        for key in second["citations"])
    preview = (f'<p class="flow-scope">{escape(document["condition"])}</p><section id="static-review" class="surface">'
               f'<h2>Get Device · Declared flow</h2><ol>{steps}</ol><details><summary>Request and handler citations</summary>'
               f'<ul>{citations}</ul></details><p>Open this HTML with JavaScript enabled to explore the full map.</p></section>'
               '<style>.legend{display:none}.flow-scope{color:var(--muted);font-size:.87rem;margin:0 0 .55rem}'
               '@media(max-width:34rem){.header-inner .stats,#full-graph .map-key{display:none}'
               '#full-diagram{height:360px}}</style>')
    return render_viewer(payload, static_preview=preview)


def build(args):
    output = args.output.absolute()
    require_empty_output(output)
    checkout, commit, tree, rows = source.pinned_tree(args.checkout.absolute(), expected=None, require_clean=True)
    if output.resolve().is_relative_to(checkout.resolve()):
        raise RegistryError("OUTPUT_WITHIN_SOURCE")
    base = graph.load(args.base, args.revision)
    if (commit, tree) != (base["snapshot"]["commit"], base["snapshot"]["tree"]):
        raise RegistryError("WEB_FLOW_SOURCE_MISMATCH")
    from .cli import _identity

    if _identity(checkout)[0] != base["snapshot"]["repositoryId"]:
        raise RegistryError("WEB_FLOW_SOURCE_MISMATCH")
    owners = {node["key"][0]: node["id"] for node in base["nodes"].values() if node["kind"] == "MavenModule"}
    if not {"ui-ngx", "application"} <= owners.keys():
        raise RegistryError("WEB_FLOW_OWNER_UNPROVED")
    inventory = {path: (oid, size) for _, path, _, oid, size, regular in source.tracked_entries(rows) if regular}
    bytes_read = 0

    @cache
    def read(path):
        nonlocal bytes_read
        if path not in inventory:
            raise RegistryError("WEB_FLOW_WITNESS_UNPROVED", (path,))
        oid, size = inventory[path]
        size = int(size)
        if size > source.MAX_BLOB or bytes_read + size > source.MAX_BYTES:
            raise RegistryError("WEB_FLOW_SOURCE_LIMIT")
        data = source._blob(checkout, oid, size)
        bytes_read += size
        return data

    evidence = {}

    def cite(path, lines):
        locator = graph.citation(base["snapshot"], path, read(path), lines)
        evidence[locator["id"]] = locator
        return locator["id"]

    try:
        found = proof.extract(read, cite)
    except UnicodeError:
        raise RegistryError("WEB_FLOW_UNSUPPORTED_TEXT") from None
    document = _extend(base, evidence, found, (owners["ui-ngx"], owners["application"]), len(rows))
    serialized = (canonical_json(document) + "\n").encode("utf-8")
    if len(serialized) > MAX_BUNDLE:
        raise RegistryError("WEB_FLOW_ARTIFACT_LIMIT")
    with TemporaryDirectory(prefix=".web-flow-", dir=output.parent) as temporary:
        staged = Path(temporary) / "result"
        staged.mkdir()
        (staged / "graph.json").write_bytes(serialized)
        (staged / "viewer.html").write_text(_render(document), encoding="utf-8")
        require_empty_output(output)
        if output.exists():
            output.rmdir()
        staged.rename(output)
    return {"revision": document["revision"], "baseRevision": document["baseRevision"], "trace": document["trace"],
            "nodes": len(document["nodes"]), "edges": len(document["edges"]), "citations": len(document["citations"]),
            "artifacts": {"graph": str(output / "graph.json"), "viewer": str(output / "viewer.html")},
            "graphSha256": sha256(serialized).hexdigest()}


def read_trace(args):
    """Return the same cited ordered path when reached from either direction."""
    try:
        document = _json(args.directory / "graph.json")
        revision = document.pop("revision")
        if (document["schemaVersion"] != SCHEMA or revision != args.revision or revision != "rev:" + _digest(document)):
            raise RegistryError("WEB_FLOW_REVISION_MISMATCH")
        edges = [document["edges"][identifier] for identifier in document["trace"]]
        if tuple(row["relation"] for row in edges) != TRACE_RELATIONS or edges[0]["target"] != edges[1]["source"]:
            raise RegistryError("INVALID_WEB_FLOW_ARTIFACT")
        ordered = [edges[0]["source"], edges[0]["target"], edges[1]["target"]]
        return {"revision": revision, "direction": args.direction, "runtime": document["runtime"],
                "condition": document["condition"], "nodes": [document["nodes"][node] for node in ordered],
                "edges": [{**edge, "evidence": [document["citations"][key] for key in edge["citations"]]} for edge in edges]}
    except RegistryError:
        raise
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError):
        raise RegistryError("INVALID_WEB_FLOW_ARTIFACT") from None
