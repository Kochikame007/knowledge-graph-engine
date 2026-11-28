"""Reproduce the Online Boutique explorer investigation without altering the snapshot."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from run_validation import engine_identity, load, save
from kge_v5.compiler import canonical_json, compile_graph
from kge_v5.explorer import explorer_payload
from kge_v5.query import GraphQuery, TraversalBudget
from kge_v5.registry import RegistryError


def pages(first, next_page):
    order = list(first["items"])
    page_sizes = [len(order)]
    cursor = first["nextCursor"]
    while cursor:
        page = next_page(cursor)
        page_sizes.append(len(page["items"]))
        order.extend(page["items"])
        cursor = page["nextCursor"]
    return order, page_sizes


def main(directory, browser=None, fixture=None):
    graph = load(directory / "published-graph.json")
    workflow = load(directory / "workflow.json")
    score = load(directory / "independent-score.json")
    transcript = load(directory / "transcript.json")
    html = (directory / "explorer.html").read_text(encoding="utf-8")
    snapshot = json.loads(re.search(r'<script id="explorer-data" type="application/json">(.*?)</script>', html, re.S)[1])
    root, = snapshot["roots"]
    assert root == workflow["repositoryId"]
    assert graph["revision"] == workflow["publication"]["revision"] == snapshot["revision"]
    assert any(event["command"][:2] == ["explore", root] and event["exit"] == 0 for event in transcript)
    allow = lambda *_: True
    query = GraphQuery(graph, allowed=allow)
    current = query.get(root)
    expanded = query.expand(root, limit=100)
    engineering, engineering_pages = pages(query.engineering(root), lambda cursor: query.engineering(root, cursor=cursor))
    connections, connection_pages = pages(query.connections(root), lambda cursor: query.connections(root, cursor=cursor))
    traversal = {direction: query.traverse([root], direction=direction, edge_types=("CALLS", "INVOKES"),
                                           budget=TraversalBudget(depth=3))
                 for direction in ("outgoing", "incoming")}
    export = explorer_payload(graph, [root], allowed=allow)
    small = explorer_payload(graph, [root], allowed=allow, max_views=1)
    try:
        explorer_payload(graph, [root], allowed=allow, max_bytes=1024)
    except RegistryError as error:
        small_bytes = error.code
    else:
        small_bytes = "accepted"
    from_export = snapshot["views"][root]
    output = {
        "engine": engine_identity(),
        "benchmarkEngineMatches": engine_identity() == workflow["engine"],
        "sourcePin": workflow["pin"],
        "revision": graph["revision"],
        "published": {
            "entityCounts": dict(sorted(Counter(item["kind"] for item in graph["concepts"].values()).items())),
            "relationshipCounts": dict(sorted(Counter(item["type"] for item in graph["assertions"].values()).items())),
            "entityTotal": len(graph["concepts"]), "relationshipTotal": len(graph["assertions"]),
            "evidenceTotal": len(graph["evidence"]), "bindings": len(graph["bindings"]),
            "unresolvedReferences": len(graph["unresolvedReferences"]), "root": current,
            "recompileByteEquivalent": canonical_json(compile_graph(graph)) == canonical_json(graph),
        },
        "discovery": {
            "moduleCandidates": workflow["ready"]["jobs"][0]["moduleCandidates"],
            "proposedRegistryChanges": workflow["registration"]["changes"],
            "technicalOwnership": workflow["ready"]["jobs"][0]["technicalOwnership"],
            "independent": {"componentDirectories": len(score["source"]["sourceComponentDirectories"]),
                            "protoServices": len(score["source"]["protoServices"]),
                            "rpcMethods": len(score["source"]["protoMethods"]),
                            "releaseDeployments": len(score["source"]["kubernetesReleaseDeployments"]),
                            "sampledCheckoutCalls": len(score["source"]["checkoutCallSites"])},
        },
        "queries": {
            "children": len(expanded["children"]), "childCursor": expanded["nextCursor"],
            "exactDependencies": len(expanded["exactDependencies"]),
            "dependencySummaries": len(expanded["dependencySummaries"]),
            "engineeringRecords": len(engineering), "engineeringPageSizes": engineering_pages,
            "connections": len(connections), "connectionPageSizes": connection_pages,
            "traversal": {key: {"concepts": len(value["concepts"]), "assertions": len(value["assertions"]),
                                "truncated": value["truncated"]} for key, value in traversal.items()},
        },
        "export": {
            "embeddedPayloadUtf8Bytes": len(canonical_json(snapshot).encode()),
            "htmlBytes": (directory / "explorer.html").stat().st_size,
            "views": len(snapshot["views"]), "proofRecords": len(snapshot["proof"]),
            "globalViewLimitReached": snapshot["truncated"],
            "rootLocalTruncation": from_export["truncated"],
            "rootChildren": len(from_export["children"]),
            "rootEngineeringRecords": len(from_export["engineering"]),
            "rootIncomingCrosslinks": len(from_export["crosslinks"]["incoming"]),
            "rootOutgoingCrosslinks": len(from_export["crosslinks"]["outgoing"]),
            "hasRootCursorFields": any("cursor" in key.casefold() for key in from_export),
            "sameAllAllowedViewsAndProof": export["views"] == snapshot["views"] and export["proof"] == snapshot["proof"],
            "forcedViewCap": {"views": len(small["views"]), "globalTruncation": small["truncated"]},
            "forcedByteCapResult": small_bytes,
        },
    }
    if browser:
        output["onlineBoutiqueBrowser"] = load(browser)
    if fixture:
        output["syntheticBrowserControl"] = load(fixture)
    save(directory / "explorer-investigation-results.json", output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--browser", type=Path)
    parser.add_argument("--fixture", type=Path)
    args = parser.parse_args()
    main(args.directory, args.browser, args.fixture)
