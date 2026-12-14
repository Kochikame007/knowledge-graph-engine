"""Render a compact graph and its citations for viewers that disable JavaScript."""

from html import escape
from pathlib import PurePosixPath


_RELATIONS = {
    "CALLS": "calls",
    "DECLARES": "declares",
    "HAS_HEADING": "contains the heading",
    "LINKS_TO": "links to",
    "DECLARES_DOCUMENT": "declares the document",
}
_TYPES = {"Document": "Markdown document", "Heading": "Markdown heading", "Symbol": "Go symbol"}


def _graphs(payload):
    return tuple(payload[key] for key in ("bundle", "declarations", "topology") if payload.get(key))


def snapshot(payload):
    """Return the plain text used in the viewer header and source disclosure."""
    base = payload["bundle"]
    if presentation := payload.get("presentation"):
        return {"TITLE": presentation["title"], "COUNTS": presentation["counts"],
                "COMMIT": base["snapshot"]["commit"], "TREE": payload["tree"], "REVISION": payload["revision"]}
    declarations = payload.get("declarations") or {}
    module = next((node for node in declarations.get("nodes", ())
                   if node["kind"] == "Module" and node.get("path") == "go.mod"), None)
    title = module["name"].removeprefix("github.com/") + " repository graph" if module else "Repository graph"
    graphs = _graphs(payload)
    nodes = sum(len(graph["nodes"]) for graph in graphs)
    edges = sum(len(graph["edges"]) for graph in graphs)
    counts = f"Full artifact: {nodes} nodes, {edges} directed links. "
    counts += f"{len(base['nodes'])} Go nodes and {len(declarations.get('nodes', ()))} declaration nodes."
    if payload.get("topology"):
        counts += f" {len(payload['topology']['nodes'])} application topology nodes. Runtime behavior is unknown."
    return {"TITLE": title, "COUNTS": counts, "COMMIT": base["snapshot"]["commit"],
            "TREE": payload["tree"], "REVISION": payload["revision"]}


def _label(node):
    return escape(node.get("name") or node["path"])


def _kind(node):
    if node["kind"] == "File" and node["path"].endswith(".go"):
        return "Go source file"
    return escape(_TYPES.get(node["kind"], node["kind"]))


def _witness(title, edge, nodes, citations, *, expanded=False):
    source, target = (nodes[edge[key]] for key in ("from", "to"))
    cite = citations[edge["evidenceId"]]
    path = escape(nodes[cite["fileId"]]["path"])
    first, last = cite["startLine"], cite["endLine"]
    locator = f"{path}:{first}" if first == last else f"{path}:{first}–{last}"
    disclosure = " open" if expanded else ""
    return (
        f'<article class="review-witness"><h3>{escape(title)}</h3>'
        '<div class="review-link">'
        f'<div class="review-node"><small>{_kind(source)}</small><strong>{_label(source)}</strong></div>'
        f'<span class="review-predicate">{_RELATIONS[edge["type"]]}</span>'
        f'<div class="review-node"><small>{_kind(target)}</small><strong>{_label(target)}</strong></div>'
        '</div>'
        f'<details{disclosure}><summary>Source citation · {locator}</summary>'
        f'<p>Edge <code>{escape(edge["id"])}</code></p>'
        f'<p>SHA-256 <code>{escape(cite["sha256"])}</code></p></details></article>'
    )


def render_preview(payload):
    """Show selected original edges with source locators and native disclosure controls."""
    graphs = _graphs(payload)
    nodes = {node["id"]: node for graph in graphs for node in graph["nodes"]}
    citations = {cite["id"]: cite for graph in graphs for cite in graph["evidence"]}
    paths = {node["path"] for node in nodes.values() if node["kind"] == "File"}
    documents = sorted({node["path"] for node in nodes.values() if node["kind"] == "Document"})
    additions = (payload.get("declarations") or {}).get("edges", ())
    links = [edge for edge in additions if edge["type"] == "LINKS_TO"
             and nodes[edge["to"]]["kind"] != "Reference"]
    code_links = [edge for edge in links if PurePosixPath(nodes[edge["to"]]["path"]).suffix == ".go"]
    doc_link = next(iter(code_links or links), None)
    preferred_path = nodes[doc_link["to"]]["path"] if code_links else None
    calls = [edge for edge in payload["bundle"]["edges"] if edge["type"] == "CALLS" and edge["from"] != edge["to"]]
    call = next((edge for edge in calls
                 if nodes[citations[edge["evidenceId"]]["fileId"]]["path"] == preferred_path),
                next(iter(calls), None))
    if not call:
        call = next((edge for edge in payload["bundle"]["edges"] if edge["type"] == "DECLARES"), None)
    heading = next((edge for edge in additions if edge["type"] == "HAS_HEADING"
                    and (not doc_link or edge["from"] == doc_link["from"])), None)
    examples = (
        ("review-docs", "Document to Go source" if code_links else "Declared document link", doc_link),
        ("review-code", "Go call" if call and call["type"] == "CALLS" else "Go declaration", call),
        ("review-heading", "Markdown heading", heading),
    )
    represented = f"{len(paths):,} tracked paths represented"
    if isinstance(payload.get("trackedEntries"), int):
        represented = f"{len(paths):,} of {payload['trackedEntries']:,} tracked paths represented"
    links_html = "".join(f'<a href="#{anchor}">{title}</a>' for anchor, title, edge in examples if edge)
    examples_html = "".join(
        f'<div id="{anchor}">{_witness(title, edge, nodes, citations, expanded=edge == doc_link)}</div>'
        for anchor, title, edge in examples if edge
    )
    document_list = "".join(f"<li>{escape(path)}</li>" for path in documents[:12])
    if documents:
        suffix = f" (first 12 of {len(documents)})" if len(documents) > 12 else ""
        document_list = f"<details><summary>Markdown documents{suffix}</summary><ul>{document_list}</ul></details>"
    return (
        '<section class="surface review" id="static-review" aria-labelledby="review-title">'
        '<h2 id="review-title">Graph preview</h2>'
        f'<p class="review-counts">{represented} · {len(documents)} Markdown '
        f'{"document" if len(documents) == 1 else "documents"}</p>'
        '<p>Explore the cited examples below. Open this file in a browser with JavaScript '
        'enabled to use the full graph, search, and zoom.</p>'
        + (f'<nav class="review-nav" aria-label="Graph examples">{links_html}</nav>'
           if links_html else "<p>This graph has no Go or Markdown relationships to preview.</p>")
        + examples_html + document_list + "</section>"
    )
