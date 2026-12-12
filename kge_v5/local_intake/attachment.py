"""Explicit standalone document attachment, separately versioned from its inputs."""

from hashlib import sha256
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from kge_v5.graph.compiler import canonical_json
from kge_v5.graph.explorer import render_data
from kge_v5.local_go.bundle import _id, _line_bytes
from kge_v5.local_java import graph as java
from kge_v5.sources.registry import RegistryError

from . import document, planning


SCHEMA = "kge-local-attachment/1"
PLAN_SCHEMA = "kge-local-attachment-plan/1"
ATTACH_RELATION = "RELATED_TO"
RELATIONS = (*java.RELATIONS, ATTACH_RELATION, "HAS_SECTION")
MAX_PASSAGE_BYTES = 2048
MAX_PASSAGE_LINES = 12
MAX_OVERLAY_BYTES = 32 * 1024
_TARGET = re.compile(r"node:[0-9a-f]{64}")
_NODE = re.compile(r"(?:node|document|section):[0-9a-f]{64}")
_PLAN = re.compile(r"attachment-plan:[0-9a-f]{64}")
_LINES = re.compile(r"([1-9][0-9]{0,6}):([1-9][0-9]{0,6})")


def _encode(value):
    return (canonical_json(value) + "\n").encode()


def _read(path, limit):
    return planning._read_file(planning.local_path(path), limit, "ATTACHMENT_ARTIFACT_BUDGET_EXCEEDED")


def _record(raw, error):
    try:
        value = json.loads(raw)
        if type(value) is not dict or _encode(value) != raw:
            raise ValueError
        return value
    except (ValueError, RecursionError):
        raise RegistryError(error) from None


def _target(base, identifier):
    if not _TARGET.fullmatch(identifier):
        raise RegistryError("EXACT_ATTACHMENT_TARGET_REQUIRED")
    node = base["nodes"].get(identifier)
    if node is None or node["kind"] != "MavenModule":
        raise RegistryError("ATTACHMENT_MODULE_NOT_FOUND")
    declaration, = (edge for edge in base["edges"].values()
                    if edge["target"] == identifier and edge["relation"] in {"DECLARES_MODULE", "DECLARES_SUBMODULE"})
    return node, declaration


def _passage_bounds(raw, graph, owners, first, last, *, lines=None):
    lines = _line_bytes(raw) if lines is None else lines
    if not (1 <= first <= last <= len(lines) and last - first + 1 <= MAX_PASSAGE_LINES):
        raise RegistryError("INVALID_ATTACHMENT_PASSAGE_RANGE")
    owner = owners.get(first)
    if owner is None or any(owners.get(line) != owner for line in range(first, last + 1)):
        raise RegistryError("ATTACHMENT_PASSAGE_NOT_PLAIN_SECTION_TEXT")
    sections = {graph["citations"][node["citations"][0]]["startLine"]: node
                for node in graph["nodes"].values() if node["kind"] == "Section"}
    if owner not in sections:
        raise RegistryError("ATTACHMENT_SECTION_NOT_REPRESENTED")
    section = sections[owner]
    heading = graph["citations"][section["citations"][0]]
    if ((first != heading["endLine"] + 1 and lines[first - 2].strip())
            or (last < len(lines) and last + 1 not in sections and lines[last].strip())):
        raise RegistryError("ATTACHMENT_COMPLETE_PARAGRAPH_REQUIRED")
    excerpt = b"".join(lines[first - 1:last])
    if len(excerpt) > MAX_PASSAGE_BYTES:
        raise RegistryError("ATTACHMENT_PASSAGE_BUDGET_EXCEEDED")
    if re.search(rb"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", excerpt):
        raise RegistryError("ATTACHMENT_PASSAGE_NOT_PLAIN_SECTION_TEXT")
    start = sum(map(len, lines[:first - 1]))
    citation = document._citation(graph["snapshot"], raw, start, start + len(excerpt), (first, last))
    return {"sectionId": section["id"], "citation": citation, "text": excerpt.decode("utf-8")}


def _base_input(base_dir, revision):
    base_dir = planning.local_path(base_dir)
    raw_base = _read(base_dir / "graph.json", java.MAX_BUNDLE)
    return base_dir, raw_base, java.decode(raw_base, revision)


def _markdown_input(path):
    path = planning.local_path(path)
    if path.suffix.casefold() not in {".md", ".markdown"} or not path.is_file():
        raise RegistryError("ATTACHMENT_MARKDOWN_REQUIRED")
    observed = planning.discover(path, None)
    if observed.plan["status"] != "plan-ready" or observed.document is None:
        raise RegistryError(observed.plan["reason"])
    raw_document = observed.document
    owners = {}
    markdown, summary = document.project(observed.plan["source"], raw_document, paragraph_owners=owners)
    return path, raw_document, markdown, summary, owners


def _inspect(base_dir, revision, target_id, path, passage_lines):
    extent = _LINES.fullmatch(passage_lines)
    if extent is None:
        raise RegistryError("INVALID_ATTACHMENT_PASSAGE_RANGE")
    base_dir, raw_base, base = _base_input(base_dir, revision)
    node, declaration = _target(base, target_id)
    exact_target_ids = declaration["citations"]
    path, raw_document, markdown, summary, owners = _markdown_input(path)
    passage = _passage_bounds(raw_document, markdown, owners, int(extent[1]), int(extent[2]))
    headings = sorted(
        ({"node": section, "citation": markdown["citations"][section["citations"][0]]}
         for section in markdown["nodes"].values() if section["kind"] == "Section"),
        key=lambda item: item["citation"]["startLine"],
    )
    root_id = markdown["snapshot"]["documentId"]
    document_citation, = markdown["nodes"][root_id]["citations"]
    plan = {"schemaVersion": PLAN_SCHEMA, "status": "inspected", "relation": ATTACH_RELATION,
            "base": {"directory": str(base_dir), "revision": revision, "sha256": sha256(raw_base).hexdigest()},
            "target": {"node": node, "declaration": declaration,
                       "citations": [base["citations"][item] for item in exact_target_ids]},
            "document": {"path": str(path), "snapshot": markdown["snapshot"], "revision": markdown["revision"],
                         "citation": markdown["citations"][document_citation],
                         "headings": headings, "coverage": summary["coverage"]},
            "passageLines": passage_lines, "passage": passage}
    return {**plan, "planId": _id("attachment-plan", plan)}, base, raw_base, markdown


def _output(path, base_dir, document_path):
    output = planning.local_path(path, fresh=True)
    if output.is_relative_to(base_dir.absolute()) or output == document_path.absolute():
        raise RegistryError("OUTPUT_WITHIN_ATTACHMENT_INPUT")
    if os.path.lexists(output):
        raise RegistryError("OUTPUT_NOT_EMPTY")
    return output


def _publish(output, files):
    with TemporaryDirectory(prefix=".kge-attachment-", dir=output.parent) as temporary:
        ready = Path(temporary) / "result"
        ready.mkdir()
        for name, raw in files.items():
            (ready / name).write_bytes(raw)
        if os.path.lexists(output):
            raise RegistryError("OUTPUT_NOT_EMPTY")
        try:
            ready.rename(output)
        except OSError:
            if os.path.lexists(output):
                raise RegistryError("OUTPUT_NOT_EMPTY") from None
            raise


def inspect(args):
    output = _output(args.output, args.base, args.document)
    plan, _, _, _ = _inspect(args.base, args.revision, args.target, args.document, args.lines)
    _publish(output, {"plan.json": _encode(plan)})
    return plan


def proposal_plan(plan, task, session):
    payload = {key: value for key, value in plan.items() if key != "planId"}
    provenance = {"task": task, "sessionId": session, "proposalId": _id("proposal", task, session, plan["planId"])}
    _proposal_provenance(provenance)
    payload["proposal"] = provenance
    return {**payload, "planId": _id("attachment-plan", payload)}


def _proposal_provenance(proposal):
    if (type(proposal) is not dict or set(proposal) != {"task", "sessionId", "proposalId"}
            or proposal["task"] != "markdown-attachment/1"
            or type(proposal["sessionId"]) is not str or not re.fullmatch(r"session:[0-9a-f]{32}", proposal["sessionId"])
            or type(proposal["proposalId"]) is not str or not re.fullmatch(r"proposal:[0-9a-f]{64}", proposal["proposalId"])):
        raise RegistryError("INVALID_ATTACHMENT_PROPOSAL_PROVENANCE")


def _edge(base, markdown, target_id, plan_id, proposal=None):
    _, declaration = _target(base, target_id)
    doc = markdown["snapshot"]["documentId"]
    provenance = {"kind": "user_supplied", "inspectionPlanId": plan_id}
    if proposal is not None:
        _proposal_provenance(proposal)
        provenance["proposal"] = proposal
    return {"id": _id("edge", target_id, ATTACH_RELATION, doc), "source": target_id, "target": doc,
            "relation": ATTACH_RELATION, "targetEvidenceIds": declaration["citations"],
            "documentEvidenceIds": markdown["nodes"][doc]["citations"],
            "provenance": provenance}


def confirm(args):
    output = _output(args.output, args.base, args.document)
    plan = _record(_read(args.plan, planning.MAX_DOCUMENT_GRAPH_BYTES), "INVALID_ATTACHMENT_PLAN")
    try:
        if (plan["schemaVersion"] != PLAN_SCHEMA or plan["status"] != "inspected" or not _PLAN.fullmatch(args.plan_id)
                or plan["planId"] != args.plan_id
                or _id("attachment-plan", {key: value for key, value in plan.items() if key != "planId"}) != args.plan_id
                or plan["base"]["directory"] != str(args.base.absolute())
                or plan["document"]["path"] != str(args.document.absolute())):
            raise ValueError
        revision, target_id = plan["base"]["revision"], plan["target"]["node"]["id"]
        lines = plan["passageLines"]
    except (KeyError, TypeError, ValueError):
        raise RegistryError("INVALID_ATTACHMENT_PLAN") from None
    current, base, raw_base, markdown = _inspect(args.base, revision, target_id, args.document, lines)
    if "proposal" in plan:
        proposal = plan["proposal"]
        _proposal_provenance(proposal)
        current = proposal_plan(current, proposal["task"], proposal["sessionId"])
    if plan != current:
        raise RegistryError("STALE_ATTACHMENT_PLAN")
    raw_markdown = _encode(markdown)
    edge = _edge(base, markdown, target_id, args.plan_id, plan.get("proposal"))
    overlay = {"schemaVersion": SCHEMA, "base": {"revision": base["revision"], "sha256": sha256(raw_base).hexdigest()},
               "document": {"revision": markdown["revision"], "sha256": sha256(raw_markdown).hexdigest()},
               "attachment": edge, "passage": plan["passage"]}
    overlay["revision"] = _id("rev", overlay)
    _validate_passage(overlay["passage"], markdown)
    raw_overlay = _encode(overlay)
    if len(raw_overlay) > MAX_OVERLAY_BYTES or len(raw_markdown) > planning.MAX_DOCUMENT_GRAPH_BYTES:
        raise RegistryError("ATTACHMENT_ARTIFACT_BUDGET_EXCEEDED")
    template = Path(__file__).with_name("attachment.html").read_text(encoding="utf-8")
    data = render_data({"overlay": overlay, "target": plan["target"], "document": markdown})
    html = template.replace("__KGE_ATTACHMENT_DATA__", data, 1)
    if "proposal" in plan:
        html = html.replace("<p>User-supplied relation.", "<p>Agent-proposed attachment, confirmed by the user. "
                            "User-supplied relation.", 1)
    _publish(output, {"overlay.json": raw_overlay, "base.json": raw_base, "document.json": raw_markdown,
                      "viewer.html": html.encode("utf-8")})
    return {"schemaVersion": SCHEMA, "revision": overlay["revision"], "baseRevision": base["revision"],
            "attachment": edge, "artifacts": {"overlay": "overlay.json", "base": "base.json",
                                             "document": "document.json", "viewer": "viewer.html"}}


def _require(condition):
    if not condition:
        raise RegistryError("INVALID_ATTACHMENT_OVERLAY")


def _validate_passage(passage, markdown):
    text = passage["text"]
    citation = passage["citation"]
    section = markdown["nodes"][passage["sectionId"]]
    heading = markdown["citations"][section["citations"][0]]
    snapshot = markdown["snapshot"]
    first, last = citation["startLine"], citation["endLine"]
    start, stop = citation["startByte"], citation["endByte"]
    extent = text.encode("utf-8")
    fields = {key: value for key, value in citation.items() if key != "id"}
    _require(section["kind"] == "Section" and citation["path"] == snapshot["name"]
             and citation["scope"] == "lines" and type(first) is int and type(last) is int
             and type(start) is int and type(stop) is int and heading["endByte"] <= start < stop <= snapshot["bytes"]
             and heading["endLine"] < first <= last < first + MAX_PASSAGE_LINES
             and 0 < len(extent) == stop - start <= MAX_PASSAGE_BYTES
             and len(_line_bytes(extent)) == last - first + 1
             and not re.search(rb"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", extent)
             and sha256(extent).hexdigest() == citation["sha256"]
             and citation["id"] == _id("cite", snapshot, fields))
    for other in markdown["nodes"].values():
        if other["kind"] == "Section":
            boundary = markdown["citations"][other["citations"][0]]
            if boundary["startLine"] > heading["startLine"]:
                _require(last < boundary["startLine"] and stop <= boundary["startByte"])


def _load(directory, revision):
    overlay = _record(_read(directory / "overlay.json", MAX_OVERLAY_BYTES), "INVALID_ATTACHMENT_OVERLAY")
    try:
        _require(overlay["schemaVersion"] == SCHEMA and overlay["revision"] ==
                 _id("rev", {key: value for key, value in overlay.items() if key != "revision"}))
        if overlay["revision"] != revision:
            raise RegistryError("REVISION_MISMATCH")
        raw_base = _read(directory / "base.json", java.MAX_BUNDLE)
        raw_markdown = _read(directory / "document.json", planning.MAX_DOCUMENT_GRAPH_BYTES)
        _require(overlay["base"]["sha256"] == sha256(raw_base).hexdigest()
                 and overlay["document"]["sha256"] == sha256(raw_markdown).hexdigest())
        base = java.decode(raw_base, overlay["base"]["revision"])
        markdown = document.decode(raw_markdown, overlay["document"]["revision"])
        edge = overlay["attachment"]
        plan_id = edge["provenance"]["inspectionPlanId"]
        _require(_PLAN.fullmatch(plan_id)
                 and edge == _edge(base, markdown, edge["source"], plan_id, edge["provenance"].get("proposal")))
        _validate_passage(overlay["passage"], markdown)
    except RegistryError:
        raise
    except (KeyError, TypeError, ValueError, RecursionError, AttributeError):
        raise RegistryError("INVALID_ATTACHMENT_OVERLAY") from None
    return overlay, base, markdown


def traverse(args):
    if not _NODE.fullmatch(args.seed):
        raise RegistryError("INVALID_ARGUMENT")
    overlay, base, markdown = _load(args.directory, args.revision)
    if args.relation in java.RELATIONS and _TARGET.fullmatch(args.seed):
        result = java.traverse(base, args.seed, args.direction, args.relation)
        result.update(schemaVersion=SCHEMA, revision=overlay["revision"], baseRevision=base["revision"])
        return result
    nodes = base["nodes"] | markdown["nodes"]
    citations = base["citations"] | markdown["citations"]
    edge = overlay["attachment"]
    candidates = [edge] if args.relation == ATTACH_RELATION else list(markdown["edges"].values())
    key = "source" if args.direction == "outgoing" else "target"
    selected = sorted((item for item in candidates if item["relation"] == args.relation and item[key] == args.seed),
                      key=lambda item: item["id"])
    visible = selected[:java.MAX_RESULTS]
    ids = {identifier for item in visible for identifier in (item["source"], item["target"])}
    if args.seed in nodes:
        ids.add(args.seed)
    evidence = {citation for item in visible for field in ("citations", "targetEvidenceIds", "documentEvidenceIds")
                for citation in item.get(field, ())}
    evidence.update(citation for identifier in ids for citation in nodes[identifier]["citations"])
    passage = overlay["passage"] if overlay["passage"]["sectionId"] in ids else None
    return {"schemaVersion": SCHEMA, "revision": overlay["revision"], "baseRevision": base["revision"],
            "scope": {"seed": args.seed, "direction": args.direction, "relation": args.relation, "limit": java.MAX_RESULTS},
            "outcome": "matched" if visible else "no_match", "truncated": len(selected) > len(visible),
            "nodes": [nodes[item] for item in sorted(ids)], "edges": visible,
            "citations": [citations[item] for item in sorted(evidence)], "passage": passage}
