"""Replay the retained Maven-only ThingsBoard map through the canonical artifact services."""

from argparse import ArgumentParser
from base64 import b64encode
import json
from pathlib import Path

from kge_v5.local_go.build_service import render_viewer
from kge_v5.local_go.bundle import MAX_BUNDLE
from kge_v5.local_java.build_service import viewer_coverage
from kge_v5.local_java.graph import load


BANNER = """<style>
.legend {display:none}
.extraction-scope {margin:0 0 .7rem; font-size:.9rem; color:var(--muted)}
#static-review img {display:block; width:min(100%,60rem); height:auto; margin:.7rem auto; border-radius:.5rem}
#static-review {background:#151e2b; color:#e1edf5}
@media (max-width:34rem) {
  .header-inner {padding-block:.85rem}
  .header-inner .stats, #full-graph .map-key {display:none}
  #full-diagram {height:360px}
}
</style>"""
SCOPE = "Maven structure only. Java endpoints and Angular links are missing from this run."


def read_artifact(path):
    """Read at most the graph artifact budget from a selected file."""
    with path.open("rb") as stream:
        data = stream.read(MAX_BUNDLE + 1)
    if len(data) > MAX_BUNDLE:
        raise ValueError(f"Artifact exceeds the graph budget: {path}")
    return data


def map_node(node):
    scope = node["key"][0]
    return {"id": node["id"], "name": node["label"], "kind": node["kind"],
            "path": "pom.xml" if scope == "." else scope + "/pom.xml", "category": "Modules",
            "cluster": "Repository root" if scope == "." else scope.split("/")[0],
            "evidenceIds": node["citations"]}


def map_edge(edge):
    return {"id": edge["id"], "from": edge["source"], "to": edge["target"],
            "type": edge["relation"], "evidenceIds": edge["citations"]}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path, help="Directory with graph.json and summary.json")
    parser.add_argument("--revision", required=True, help="Exact retained ThingsBoard graph revision")
    parser.add_argument("--output", required=True, type=Path, help="Fresh HTML output path")
    parser.add_argument("--preview-image", type=Path, help="Optional retained PNG for the offline preview")
    args = parser.parse_args()

    document = load(args.artifact, args.revision)
    snapshot = document["snapshot"]
    nodes = document["nodes"].values()
    if snapshot["repository"].casefold() != "thingsboard" or any(
            node["kind"] not in {"MavenModule", "MavenProject"} for node in nodes):
        parser.error("expected the Maven-only ThingsBoard graph")
    coverage = viewer_coverage(document, json.loads(read_artifact(args.artifact / "summary.json")))
    represented = sum(item["represented"] for item in coverage["categories"].values())
    counts = f"{len(nodes):,} nodes · {len(document['edges']):,} directed relationships"
    payload = {
        "bundle": {"snapshot": snapshot, "nodes": [map_node(node) for node in nodes],
                   "edges": [map_edge(edge) for edge in document["edges"].values()],
                   "evidence": list(document["citations"].values())},
        "revision": document["revision"], "tree": snapshot["tree"], "trackedEntries": coverage["trackedEntries"],
        "presentation": {"title": "ThingsBoard · Repository map", "counts": counts,
                         "sourceNote": SCOPE, "representedPaths": represented,
                         "openFull": True, "colorClusters": True},
    }
    preview = ""
    if args.preview_image is not None:
        encoded = b64encode(read_artifact(args.preview_image)).decode("ascii")
        preview = f'<img src="data:image/png;base64,{encoded}" alt="Clustered overview of the extracted ThingsBoard modules">'
    static = (f'<p class="extraction-scope">{SCOPE}</p><section class="surface" id="static-review">'
              f'<h2>Full repository graph</h2><p>{counts} · {represented:,} of {coverage["trackedEntries"]:,} tracked paths represented.</p>'
              f'{preview}<p>Open this HTML in a browser with JavaScript enabled to zoom, search, and inspect citations.</p></section>')
    html = render_viewer(payload, static_preview=BANNER + static)
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(html)


if __name__ == "__main__":
    main()
