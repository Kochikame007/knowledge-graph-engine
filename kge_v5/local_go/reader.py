"""Offline rendering of the canonical cited answer and checked model sentences."""

from hashlib import sha256
from html import escape
from tempfile import NamedTemporaryFile
from pathlib import Path

from kge_v5.graph.compiler import canonical_json
from kge_v5.graph.publication import _atomic
from kge_v5.sources.registry import RegistryError


_STATUS = {
    "supported": "Verified static result",
    "no_match": "No match in this graph within the requested scope.",
    "incomplete": "Query incomplete. The limits prevented a complete result.",
    "unknown": "The requested scope is unavailable in this graph.",
}
_EXPLANATION_STATUS = {
    "omitted": "Explanation omitted.",
    "withheld": "Explanation withheld. The verified result remains available.",
    "abstained": "The local model abstained.",
    "unavailable": "Explanation unavailable. The verified result remains available.",
}


def identity(result):
    return "result:" + sha256(canonical_json(result).encode()).hexdigest()


def _label(node):
    return node.get("name", node.get("path", node["id"]))


def _step(row, names):
    edge, cite = row["edge"], row["citation"]
    left, right = edge["from"], edge["to"]
    first, last = cite["startLine"], cite["endLine"]
    extent = str(first) if first == last else f"{first}–{last}"
    return (f'<strong>{escape(names.get(left, left))}</strong> '
            f'{escape(edge["type"])} <strong>{escape(names.get(right, right))}</strong>'
            f'<p class="citation">{escape(row["citationPath"])}:{extent}<br>'
            f'SHA-256 <code>{escape(cite["sha256"])}</code></p>'
            f'<details><summary>Graph identifiers</summary><dl>'
            f'<dt>From</dt><dd>{escape(left)}</dd><dt>To</dt><dd>{escape(right)}</dd>'
            f'<dt>Edge</dt><dd>{escape(edge["id"])}</dd><dt>Citation</dt><dd>{escape(cite["id"])}</dd></dl></details>')


def _fields(values):
    return "".join(f"<dt>{escape(label)}</dt><dd>{escape(str(value))}</dd>" for label, value in values.items())


def render(result, *, status="omitted", sentences=None, labels=None):
    snapshot, query, coverage = result["snapshot"], result["query"], result.get("coverage", {})
    heading = _STATUS[result["status"]]
    if result.get("reason") == "runtime_evidence_unavailable":
        heading = "Runtime behavior unknown. This graph records static source evidence."
    scope = {"Query": query["mode"]}
    for key, label in (("seed", "Seed"), ("target", "Target"), ("direction", "Search direction"),
                       ("relation", "Relationship"), ("file", "Caller file")):
        if key in query:
            node_id = query[key]
            name = (labels or {}).get(node_id) if key in ("seed", "target") else None
            scope[label] = f"{name} ({node_id})" if name else node_id
    if coverage:
        scope.update({"Maximum depth": coverage["depth"], "Node limit": coverage["nodeLimit"],
                      "Edge limit": coverage["edgeLimit"], "Work limit per phase": coverage["workLimitPerPhase"],
                      "Complete within this graph scope": "Yes" if coverage["completeWithinScope"] else "Unestablished"})
        if "pathLimit" in coverage:
            scope["Path limit"] = coverage["pathLimit"]
    names = dict(labels or {})
    names.update((node["id"], _label(node)) for path in result.get("paths", ()) for node in path["nodes"])
    names.update((row["caller"]["id"], _label(row["caller"])) for row in result.get("callers", ()))
    paths = "".join('<section><h3>' + escape(" → ".join(map(_label, path["nodes"]))) + '</h3><ol>'
                    + "".join(f"<li>{_step(step, names)}</li>" for step in path["steps"]) + "</ol></section>"
                    for path in result.get("paths", ()))
    callers = "".join(f'<section><h3>{escape(_label(row["caller"]))}</h3><ul>'
                      + "".join(f"<li>{_step(step, names)}</li>" for step in row["calls"]) + "</ul></section>"
                      for row in result.get("callers", ()))
    if sentences:
        explanation = "<p>Local model explanation. KGE verified the sentences and attached the citations.</p>"
        for item in sentences:
            explanation += (f"<p>{escape(item['sentence'])}</p><ul>"
                            + "".join(f"<li>{_step(row, names)}</li>" for row in item["rows"]) + "</ul>")
    else:
        explanation = f"<p>{_EXPLANATION_STATUS[status]}</p>"
    return ("""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<title>KGE verified graph reader</title><style>
body{font:1rem system-ui,sans-serif;max-width:64rem;margin:2rem auto;padding:0 1rem;color:#17212b}
dd,code,.citation{overflow-wrap:anywhere}dt{font-weight:600}dd{margin:0 0 .5rem}
li{margin:.8rem 0}section{margin-block:1.4rem}.citation{margin:.35rem 0}summary{cursor:pointer}
</style></head><body><main><h1>KGE verified graph reader</h1><dl>"""
            + _fields({"Revision": result["revision"], "Repository": snapshot["repositoryId"],
                       "Commit": snapshot["commit"], "Result ID": identity(result)})
            + '</dl><h2>Query scope</h2><dl>' + _fields(scope) + '</dl>'
            + '<p>Extraction coverage is incomplete outside the supported static source subset.</p>'
            + f'<h2>{escape(heading)}</h2>' + paths + callers
            + '<h2>Optional explanation</h2>' + explanation + '</main></body></html>\n')


def _write_page(path, content):
    temporary = None
    try:
        with NamedTemporaryFile("wb", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(content.encode("utf-8"))
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def export(result, output, *, ollama_url=None, retain_model_evidence=False, public_labels=False, labels=None):
    """Write the canonical view before any optional provider work."""
    output.mkdir(exist_ok=True)
    canonical, page = output / "canonical.json", output / "reader.html"
    try:
        with canonical.open("xb") as stream:
            stream.write((canonical_json(result) + "\n").encode())
    except FileExistsError:
        raise RegistryError("OUTPUT_NOT_EMPTY") from None
    _write_page(page, render(result, labels=labels))
    explanation = {"resultId": identity(result), "status": "omitted", "providerRequestAttempted": False}
    if ollama_url is not None:
        from kge_v5.local_go.reader_explanation import explain

        explanation, sentences = explain(result, ollama_url, output, retain=retain_model_evidence,
                                         public_labels=public_labels, labels=labels)
        _write_page(page, render(result, status=explanation["status"], sentences=sentences, labels=labels))
    _atomic(output / "explanation.json", explanation)
    return {"revision": result["revision"], "snapshot": result["snapshot"], "status": result["status"],
            "resultId": explanation["resultId"], "explanationStatus": explanation["status"],
            "artifacts": {"canonical": str(canonical), "reader": str(page),
                          "explanation": str(output / "explanation.json")}}
