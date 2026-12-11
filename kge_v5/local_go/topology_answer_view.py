"""Render cited topology and optionally validate an exact offline reply."""

from hashlib import sha256
from html import escape
import re

from kge_v5.graph.compiler import canonical_json
from kge_v5.graph.publication import _atomic
from kge_v5.local_go.reader import _fields, _write_page, identity
from kge_v5.local_go.reader_explanation import MAX_RESPONSE_BYTES, MAX_SENTENCE_LENGTH, _validate
from kge_v5.sources.registry import RegistryError


_ROLES = {"ownedScriptTag": "Owned script tag", "literalRequest": "Literal request",
          "registeredHandler": "Registered handler", "serviceDeclaration": "Service declaration",
          "serviceEntry": "Service entry binding", "authorityGap": "Authority gap",
          "unlinkedRegisteredHandler": "Unlinked endpoint handler"}
_STATUS = {"supported": "Cited declaration path", "no_match": "No match within the requested graph scope",
           "missing": "Requested node is missing from this graph", "unsupported": "Reader scope is unsupported",
           "incomplete": "Result is incomplete within this graph scope", "unknown": "Runtime evidence is unavailable"}
_SAFE = re.compile(r"[A-Za-z0-9_/.:~-]{1,160}")
_MAX_PACKET = 6000


def _extent(cite):
    first, last = cite["startLine"], cite["endLine"]
    return f'{cite["path"]}:{first}' + (f"-{last}" if first != last else "")


def _index(result, key):
    return {row["id"]: row for row in result[key]}


def _compact(result, groups):
    """Return the exact authorized short supports for one complete path."""
    evidence = _index(result, "evidence")
    return {f"s{i}": {**row, "locator": _extent(evidence[row["evidenceId"]])}
            for i, row in enumerate((row for group in groups for row in group["primaryCitations"]), 1)}


def packet(result):
    """Prepare known facts and exact sentence choices. This function has no transport."""
    nodes = _index(result, "nodes")
    query = {key: value for key, value in result["query"].items() if key not in {"seed", "target"}}
    for key in ("seed", "target"):
        if result["query"].get(key) in nodes:
            query[key] = nodes[result["query"][key]]["name"]
    context = {"query": query, "status": result["status"], "unknowns": result["unknowns"],
               "completeWithinScope": result["coverage"]["completeWithinScope"]}
    claims, supports = {}, {}
    paths = result["alternatives"] if result["status"] == "no_match" else result["paths"]
    if len(paths) == 1 and result["status"] in {"supported", "no_match", "unknown"}:
        page, endpoint, service = (nodes[key] for key in paths[0]["nodeIds"])
        labels = [page["route"], endpoint["route"], service["name"], service["entryPoint"]]
        supports = _compact(result, (paths[0], *result["unlinkedDeclarations"]))
        by_role = {row["role"]: key for key, row in supports.items()}
        public = [*labels, *(row["locator"] for row in supports.values()),
                  *(str(query[key]) for key in ("seed", "target", "route") if key in query)]
        if all(_SAFE.fullmatch(label) for label in public):
            scoped = {"page": labels[0], "method": endpoint["method"], "route": labels[1],
                      "handler": endpoint["handler"], "service": labels[2], "entryPoint": labels[3]}
            if _SAFE.fullmatch(scoped["handler"]):
                context["nearbyDeclaration" if result["status"] == "no_match" else "declaredPath"] = scoped
                if result["status"] == "supported" and all(role in by_role for role in
                                                          ("literalRequest", "registeredHandler", "serviceEntry")):
                    _claim(claims, [
                        f'{labels[0]} declares a request matching {endpoint["method"]} {labels[1]}, hosted in the '
                        f'declarations by {labels[2]} with entry {labels[3]}.',
                        f'The declared path from {labels[0]} reaches {labels[2]} through {endpoint["method"]} '
                        f'{labels[1]}; the service entry is {labels[3]}.',
                    ], by_role, ("literalRequest", "registeredHandler", "serviceEntry"))
                elif result["status"] == "no_match" and all(role in by_role for role in
                                                           ("literalRequest", "registeredHandler")):
                    _claim(claims, [
                        f'The graph has no {query["method"]} match for {query["route"]} from {labels[0]}. '
                        f'The nearby declared match uses {endpoint["method"]}.',
                    ], by_role, ("literalRequest", "registeredHandler"))
                    if result["unlinkedDeclarations"] and "unlinkedRegisteredHandler" in by_role:
                        declaration, = result["unlinkedDeclarations"]
                        unlinked = nodes[declaration["endpointId"]]
                        if _SAFE.fullmatch(unlinked["handler"]):
                            context["declaredEndpointWithoutPageLink"] = {
                                "method": unlinked["method"], "route": unlinked["route"],
                                "handler": unlinked["handler"], "service": labels[2]}
                            _claim(claims, [
                                f'{unlinked["method"]} {unlinked["route"]} is declared for {labels[2]}; the graph '
                                f'has no matching page link from {labels[0]}.',
                            ], by_role, ("unlinkedRegisteredHandler", "serviceDeclaration")
                                if "serviceDeclaration" in by_role else ("unlinkedRegisteredHandler",))
                if "authorityGap" in by_role:
                    _claim(claims, ["Effective routing, authentication and runtime are unknown in this static graph."],
                           by_role, ("authorityGap",))
        else:
            supports = {}
    if any(not _SAFE.fullmatch(str(value)) for value in query.values() if value is not None):
        raise RegistryError("TOPOLOGY_PUBLIC_LABELS_UNAVAILABLE")
    offered = {"resultId": identity(result), "context": context,
               "locators": {key: {"role": row["role"], "locator": row["locator"]} for key, row in supports.items()},
               "claims": [{"claimId": key, "sentences": value["sentences"], "supports": value["supports"]}
                          for key, value in claims.items()]}
    offered["requestId"] = "request:" + sha256(canonical_json(offered).encode()).hexdigest()
    if len(canonical_json(offered).encode()) > _MAX_PACKET:
        raise RegistryError("TOPOLOGY_EXPLANATION_BUDGET")
    return offered, claims, supports


def _claim(claims, sentences, handles, roles):
    bounded = [sentence for sentence in sentences if len(sentence) <= MAX_SENTENCE_LENGTH]
    if bounded:
        claims[f"k{len(claims) + 1}"] = {"sentences": bounded, "supports": [handles[role] for role in roles], "rows": ()}


def _replay(path, offer, claims, supports):
    with path.open("rb") as stream:
        raw = stream.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise RegistryError("TOPOLOGY_REPLY_LIMIT")
    validated = _validate(raw.decode("utf-8"), offer["resultId"], offer["requestId"], claims)
    return {"status": "validated" if validated else "abstained", "requestId": offer["requestId"],
            "rawResponseSha256": sha256(raw).hexdigest(),
            "sentences": [{"claimId": item["claimId"], "sentence": item["sentence"],
                           "supports": [{"handle": key, **supports[key]} for key in item["supports"]]}
                          for item in validated]}


def _citation(cite):
    return escape(_extent(cite)) + f' · SHA-256 <code>{escape(cite["sha256"])}</code> · <code>{escape(cite["id"])}</code>'


def render(result, explanation):
    nodes, edges, evidence = (_index(result, key) for key in ("nodes", "edges", "evidence"))
    query = {key: (nodes[value]["name"] if key in {"seed", "target"} and value in nodes else value)
             for key, value in result["query"].items()}

    def path_html(path):
        page, endpoint, service = (nodes[key] for key in path["nodeIds"])
        heading = escape(" → ".join(node["name"] for node in (page, endpoint, service)))
        details = _fields({"Handler": endpoint["handler"], "Declared service": service["name"],
                           "Service entry point": service["entryPoint"]})
        primary = "".join(f'<li>{_ROLES[row["role"]]} · {_citation(evidence[row["evidenceId"]])}</li>'
                          for row in path["primaryCitations"])
        if not primary:
            primary = "<li>Compact roles could not be established. Full graph evidence is available below.</li>"
        records = "".join(f'<li>{escape(edges[key]["type"])} · <code>{escape(key)}</code></li>' for key in path["edgeIds"])
        return f"<section><h3>{heading}</h3><dl>{details}</dl><ul>{primary}</ul><ul>{records}</ul></section>"

    paths = "".join(map(path_html, result["paths"]))
    alternatives = "".join(map(path_html, result["alternatives"]))
    declarations = "".join(
        "<section><dl>" + _fields({"Declared endpoint": nodes[row["endpointId"]]["name"],
                                    "Handler": nodes[row["endpointId"]]["handler"],
                                    "Declared service": nodes[row["serviceId"]]["name"]})
        + "</dl><ul>" + "".join(f'<li>{_ROLES[cite["role"]]} · {_citation(evidence[cite["evidenceId"]])}</li>'
                               for cite in row["primaryCitations"]) + "</ul></section>"
        for row in result["unlinkedDeclarations"])
    links = "".join(f'<li><code>{escape(edge["id"])}</code> · {escape(edge["type"])}'
                    f'<p><code>{escape(edge["from"])}</code> → <code>{escape(edge["to"])}</code></p>'
                    '<ul>' + "".join(f'<li>{escape(gap["kind"])} · ' +
                                     ", ".join(f"<code>{escape(key)}</code>" for key in gap["evidenceIds"]) + "</li>"
                                     for gap in edge["authorityGaps"]) + "</ul>"
                    '<ul>' + "".join(f"<li><code>{escape(key)}</code></li>" for key in edge["evidenceIds"]) + "</ul></li>"
                    for edge in edges.values())
    all_evidence = "".join(f"<li>{_citation(cite)}</li>" for cite in evidence.values())
    coverage = result["coverage"]
    bounds = _fields({"Complete within graph scope": "Yes" if coverage["completeWithinScope"] else "Unestablished",
                      "Path limit": coverage["pathLimit"], "Alternative limit": coverage["alternativeLimit"]})
    scope_ids = _fields({key.title() + " ID": value for key, value in result["query"].items() if key in {"seed", "target"}})
    if explanation["status"] == "validated":
        panel = "".join(f'<p>{escape(item["sentence"])}</p><ul>' +
                        "".join(f'<li>{_citation(evidence[row["evidenceId"]])}</li>' for row in item["supports"]) + "</ul>"
                        for item in explanation["sentences"])
        panel = "<p>KGE verified the replayed wording and attached its citations.</p>" + panel
    else:
        panel = f'<p>Explanation {escape(explanation["status"])}. The cited answer remains available.</p>'
    return ("""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<title>KGE topology reader</title><style>
body{font:1rem/1.55 system-ui,sans-serif;max-width:64rem;margin:2rem auto;padding:0 1rem;color:#17212b}
dd,code,li{overflow-wrap:anywhere}dt{font-weight:600}dd{margin:0 0 .3rem}
section{border:1px solid #b8c5d0;padding:0 1rem;margin-block:1rem}summary{cursor:pointer;font-weight:600}
</style></head><body><main><h1>KGE topology reader</h1><dl>"""
            + _fields({"Revision": result["revision"], "Commit": result["snapshot"]["commit"], "Tree": result["tree"]})
            + "</dl><h2>Query scope</h2><dl>" + _fields(query) + bounds + "</dl><h2>" + _STATUS[result["status"]] + "</h2>"
            + "<p>Effective routing, authentication and runtime are unknown. This view covers declared topology in the pinned graph.</p>"
            + paths + ("<h2>Nearby declared alternatives</h2>" + alternatives if alternatives else "")
            + ("<h2>Declared endpoint, page link absent</h2>" + declarations if declarations else "")
            + "<h2>Optional explanation</h2>" + panel
            + "<details><summary>Full edge evidence and identifiers</summary><dl>" + scope_ids + "</dl><ul>"
            + links + "</ul><ul>"
            + all_evidence + '</ul><p><a href="canonical.json">Open complete structured answer</a></p></details>'
            + "</main></body></html>\n")


def export(result, output, *, prepare=False, reply=None):
    output.mkdir(exist_ok=True)
    answer, page, explanation_path = (output / name for name in ("canonical.json", "reader.html", "explanation.json"))
    try:
        with answer.open("xb") as stream:
            stream.write((canonical_json(result) + "\n").encode())
    except FileExistsError:
        raise RegistryError("OUTPUT_NOT_EMPTY") from None
    outcome = {"resultId": identity(result), "status": "omitted", "providerRequestAttempted": False}
    _write_page(page, render(result, outcome))
    artifacts = {"canonical": str(answer), "reader": str(page), "explanation": str(explanation_path)}
    if prepare or reply is not None:
        try:
            offer, claims, supports = packet(result)
            if prepare:
                path = output / "explanation-packet.json"
                _atomic(path, offer)
                artifacts["packet"] = str(path)
            if reply is not None:
                outcome.update(_replay(reply, offer, claims, supports))
        except (RegistryError, UnicodeError, RecursionError) as error:
            outcome.update(status="withheld", reason=getattr(error, "code", "TOPOLOGY_REPLY_INVALID"))
        except OSError:
            outcome.update(status="unavailable", reason="TOPOLOGY_REPLY_UNAVAILABLE")
        _write_page(page, render(result, outcome))
    _atomic(explanation_path, outcome)
    return {"revision": result["revision"], "status": result["status"], "resultId": outcome["resultId"],
            "explanationStatus": outcome["status"], "artifacts": artifacts}
