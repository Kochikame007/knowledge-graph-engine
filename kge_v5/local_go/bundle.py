"""The unchanged minimal graph contract and its artifact-only reader."""

from collections import Counter, defaultdict, deque
from hashlib import sha256
import json
from pathlib import Path

from kge_v5.graph.compiler import canonical_json
from kge_v5.graph.query import TraversalBudget, _budgets
from kge_v5.sources.registry import RegistryError


SCHEMA_SHA = "154fb8da4975f65dfb8d064ef8d990051ebb3198eb05ea8e3fccaf5e813bde2b"
_SCHEMA = Path(__file__).resolve().parents[2] / "docs/iteration-0-schema/minimal-repository.schema.json"
RELATIONS = ("DECLARES", "REFERENCES", "CALLS")
MAX_BUNDLE = 64 * 1024 * 1024


def _digest(value):
    return sha256(canonical_json(value).encode()).hexdigest()


def _id(prefix, *parts):
    return prefix + ":" + _digest(parts)


def revision(bundle):
    return "rev:" + _digest(bundle)


def _line_bytes(data):
    # LF is the Tree-sitter row boundary. Keep CRLF and the final line exactly.
    parts = data.split(b"\n")
    return [part + b"\n" for part in parts[:-1]] + ([parts[-1]] if parts[-1] else [])


def build(repository, commit, files, definitions, calls, field_proofs=None):
    from kge_v5.local_go.proof import _span

    repository_id = _id("repo", repository)
    file_ids = {path: _id("file", repository_id, path) for path in files}
    symbols = {key: _id("sym", repository_id, *key) for key in definitions}
    nodes = [{"id": item, "kind": "File", "path": path} for path, item in file_ids.items()]
    nodes.extend({"id": symbols[key], "kind": "Symbol", "name": item.display} for key, item in definitions.items())
    edges, citations, proven, field_witnesses = {}, {}, set(), {}
    lines = {path: _line_bytes(data) for path, data in files.items()}

    def location(path, span):
        first, last = span
        if not 1 <= first <= last <= len(lines[path]):
            raise RegistryError("GO_GRAPH_CITATION_MISMATCH")
        digest = sha256(b"".join(lines[path][first - 1:last])).hexdigest()
        return {"path": path, "startLine": first, "endLine": last, "sha256": digest}

    def emit(relation, left, right, path, span):
        first, last = span
        file_id = file_ids[path]
        digest = location(path, span)["sha256"]
        citation = _id("ev", commit, file_id, first, last, digest)
        identity = _id("edge", relation, left, right, first, last)
        citations[citation] = {"id": citation, "fileId": file_id, "startLine": first, "endLine": last,
                               "sha256": digest, "method": "static_extraction"}
        edges[identity] = {"id": identity, "type": relation, "from": left, "to": right, "evidenceId": citation}
        return identity

    for key, item in definitions.items():
        emit("DECLARES", file_ids[item.path], symbols[key], item.path, _span(item.node))
    for left, right, span, _ in calls:
        path = definitions[left].path
        identity = emit("CALLS", symbols[left], symbols[right], path, span)
        proven.add((symbols[left], symbols[right], file_ids[path], *span))
        if field_proofs and (witnesses := field_proofs.get((left, right, span))):
            field_witnesses[identity] = [
                {"fieldDeclaration": location(*field), "concreteTypeDeclaration": location(*concrete)}
                for field, concrete in sorted(witnesses)
            ]
    bundle = {"schemaVersion": "1.0", "snapshot": {"repositoryId": repository_id, "commit": commit},
              "nodes": sorted(nodes, key=lambda row: row["id"]),
              "edges": sorted(edges.values(), key=lambda row: row["id"]),
              "evidence": sorted(citations.values(), key=lambda row: row["id"])}
    return bundle, proven, field_witnesses


def validate(bundle, *, files=None, proven=None):
    """Check schema and relational closure, plus pinned byte/proof checks on export."""
    try:
        from jsonschema import Draft202012Validator
        from jsonschema.exceptions import ValidationError
    except ImportError:
        raise RegistryError("GO_GRAPH_DEPENDENCIES_REQUIRED") from None

    schema = _SCHEMA.read_bytes()
    if sha256(schema).hexdigest() != SCHEMA_SHA:
        raise RegistryError("GO_GRAPH_SCHEMA_MISMATCH")
    try:
        Draft202012Validator(json.loads(schema)).validate(bundle)
    except ValidationError:
        raise RegistryError("INVALID_GO_GRAPH_BUNDLE") from None
    nodes, edges, evidence = ({row["id"]: row for row in bundle[key]} for key in ("nodes", "edges", "evidence"))
    paths = {key: row["path"] for key, row in nodes.items() if row["kind"] == "File"}
    if (len(nodes.keys() | edges.keys() | evidence.keys()) != sum(len(bundle[key]) for key in
                                                                ("nodes", "edges", "evidence"))
            or len(set(paths.values())) != len(paths)):
        raise RegistryError("INVALID_GO_GRAPH_BUNDLE")
    if files is not None and set(paths.values()) != files.keys():
        raise RegistryError("GO_GRAPH_CITATION_MISMATCH")
    source_lines = {path: _line_bytes(data) for path, data in files.items()} if files is not None else None
    for row in evidence.values():
        path = paths.get(row["fileId"])
        first, last = row["startLine"], row["endLine"]
        if path is None or first > last:
            raise RegistryError("INVALID_GO_GRAPH_BUNDLE")
        if source_lines is not None:
            lines = source_lines[path]
            if last > len(lines) or sha256(b"".join(lines[first - 1:last])).hexdigest() != row["sha256"]:
                raise RegistryError("GO_GRAPH_CITATION_MISMATCH")

    declarations, occurrences, used = {}, set(), set()
    for edge in edges.values():
        left, right, kind = edge["from"], edge["to"], edge["type"]
        cite = evidence.get(edge["evidenceId"])
        if left not in nodes or right not in nodes or right in paths or cite is None:
            raise RegistryError("INVALID_GO_GRAPH_BUNDLE")
        occurrence = (left, right, cite["fileId"], cite["startLine"], cite["endLine"])
        signature = kind, occurrence
        if signature in occurrences or kind == "CALLS" and left in paths:
            raise RegistryError("INVALID_GO_GRAPH_BUNDLE")
        occurrences.add(signature)
        used.add(cite["id"])
        if kind == "DECLARES":
            if left not in paths or left != cite["fileId"] or right in declarations:
                raise RegistryError("INVALID_GO_GRAPH_BUNDLE")
            declarations[right] = cite
        if kind == "CALLS" and proven is not None and occurrence not in proven:
            raise RegistryError("GO_GRAPH_CALL_NOT_PROVED")
    if declarations.keys() != nodes.keys() - paths.keys() or used != evidence.keys():
        raise RegistryError("INVALID_GO_GRAPH_BUNDLE")
    for (kind, (left, _, file_id, first, last)) in occurrences:
        if kind == "DECLARES":
            continue
        source = declarations.get(left)
        if source is None and left != file_id or source is not None and (
                file_id != source["fileId"] or first < source["startLine"] or last > source["endLine"]):
            raise RegistryError("INVALID_GO_GRAPH_BUNDLE")
    return nodes, edges, evidence


def traverse(bundle, seed, *, direction, relation=None, budget=TraversalBudget(), depth_is_scope=False,
             citation_path=None):
    """Follow directed minimal edges and return the same canonical IDs and citations."""
    _budgets(budget)
    if direction not in ("incoming", "outgoing", "both") or relation not in (None, *RELATIONS):
        raise RegistryError("INVALID_QUERY")
    nodes, edges, evidence = validate(bundle)
    result = {"schemaVersion": "1.0", "revision": revision(bundle), "snapshot": bundle["snapshot"],
              "seed": seed, "direction": direction, "relation": relation, "nodes": [], "edges": [],
              "truncated": False, "work": 0}
    if seed not in nodes:
        return {**result, "status": "unknown"}
    adjacent = defaultdict(list)
    for edge in sorted(edges.values(), key=lambda row: row["id"]):
        if relation is not None and edge["type"] != relation:
            continue
        if citation_path is not None and nodes[evidence[edge["evidenceId"]]["fileId"]]["path"] != citation_path:
            continue
        if direction != "incoming":
            adjacent[edge["from"]].append((edge, edge["to"], "outgoing"))
        if direction != "outgoing":
            adjacent[edge["to"]].append((edge, edge["from"], "incoming"))

    found, pending, emitted = {seed: nodes[seed]}, deque([(seed, 0)]), {}
    while pending:
        current, depth = pending.popleft()
        if depth_is_scope and depth == budget.depth:
            continue
        for edge, neighbor, orientation in adjacent[current]:
            prior = emitted.get(edge["id"])
            if result["work"] == budget.work:
                result["truncated"] = True
                pending.clear()
                break
            result["work"] += 1
            if depth == budget.depth or prior is None and len(emitted) == budget.edges or (
                    neighbor not in found and len(found) == budget.nodes):
                result["truncated"] |= prior is None
                continue
            if prior is None:
                citation = evidence[edge["evidenceId"]]
                emitted[edge["id"]] = {"edge": edge, "direction": orientation, "citation": citation,
                                       "citationPath": nodes[citation["fileId"]]["path"]}
            if neighbor not in found:
                found[neighbor] = nodes[neighbor]
                pending.append((neighbor, depth + 1))
    result.update(nodes=list(found.values()), edges=list(emitted.values()))
    return {**result, "status": ("truncated" if result["truncated"] else "match" if emitted else "no_match")}


def counts(rows, field):
    return dict(Counter(row[field] for row in rows))
