"""Deterministic evidence selection for the separate host-run attachment treatment."""

import re

from .attachment import _encode
from .attachment_task import AttachmentTask
from .task_host import Action, STEP_SCHEMA


TREATMENT = "host-run-attachment/1"
_WORDS = re.compile(r"[^\W_]+", re.UNICODE)
_NAME = r"[A-Za-z][A-Za-z0-9_.-]{0,63}"
_HTTP = re.compile(r"\b(GET|HEAD|POST|PUT|PATCH|DELETE|OPTIONS|TRACE)\s+(/[^\s`'\"<>]*)", re.I)
_MODULE = re.compile(rf"\b(?:MavenModule|Maven module|module|service)\s*:\s*({_NAME})(?![\w.-])", re.I)
_LABEL = re.compile(r"(?<![\w./@-])[A-Za-z][A-Za-z0-9_.]*(?:-[A-Za-z0-9_.]+)+(?![\w./@-])")
_URI = re.compile(r"\b[A-Za-z][A-Za-z0-9+.-]*://[^\s<>]+")
_LINK_OPEN = re.compile(r"\]\(")
_LINK_METADATA = re.compile(
    r"""\s*(?:<[^<>\\\r\n]*>|[^\s<>()'"\\]+)?(?:\s+(?:"[^"\\\r\n]*"|'[^'\\\r\n]*'|\([^()\\\r\n]*\)))?\s*\)"""
)
_TAG = re.compile(r"</?[A-Za-z][^<>]*>")


def _tokens(text):
    return tuple(_WORDS.findall(text.casefold()))


def _references(text, *, include_provenance=False):
    visible = []
    end = 0
    for opening in _LINK_OPEN.finditer(text):
        if opening.start() < end:
            continue
        metadata = _LINK_METADATA.match(text, opening.end())
        if metadata is None:
            return None
        visible.append(text[end:opening.end() - 1])
        end = metadata.end()
    visible.append(text[end:])
    text = " ".join(visible)
    refs = {}
    for opaque in (_URI, _TAG):
        text = opaque.sub(" ", text)

    def add(kind, label, explicit=False):
        if kind == "MavenModule":
            label = label.rstrip(".")
        key = label if kind == "APIEndpoint" else label.casefold()
        record = refs.setdefault((kind, key), {"kind": kind, "label": label})
        if include_provenance:
            record["explicit"] = record.get("explicit", False) or explicit

    # Own URL tokens so a dash inside a path cannot become a module reference.
    for match in reversed(list(_HTTP.finditer(text))):
        method, path = match.groups()
        add("APIEndpoint", method.upper() + " " + path)
        text = text[:match.start()] + " " + text[match.end():]
    for match in _MODULE.finditer(text):
        add("MavenModule", match[1], explicit=True)
    for match in _LABEL.finditer(text):
        add("MavenModule", match[0])
    return list(refs.values())


def host_step(request, action, arguments):
    binding = {key: request[key] for key in ("task", "sessionId", "requestId", "binding")}
    return _encode({**binding, "schemaVersion": STEP_SCHEMA, "action": action, "arguments": arguments})


class HostAttachmentTask(AttachmentTask):
    strict_passage_limits = True
    tools = {**AttachmentTask.tools,
             "find_passages": Action("Find paragraphs in the exact matched section.", {}, {"section": "text"}),
             "find_nodes": Action("Find exact graph labels within one kind.",
                                  AttachmentTask.tools["find_nodes"].required, {"label": "text"})}

    def __init__(self, *args):
        super().__init__(*args)
        self.binding["treatment"] = TREATMENT
        self.scope = {}

    def _find_passages(self, args, session):
        section = args.get("section")
        matches = [(key, passage) for key, passage in self.passages.items()
                   if section is None or passage["sectionId"] == section]
        return self._passage_results(matches, session)

    def _find_nodes(self, args, session):
        return super()._find_nodes(args, session, exact=True)

    def _passage_scope(self, objective):
        words = _tokens(objective or "")
        matched = []
        for section in self.markdown["nodes"].values():
            title = _tokens(section["name"]) if section["kind"] == "Section" else ()
            if title and any(words[index:index + len(title)] == title for index in range(len(words))):
                matched.append(section)
        self.scope["headingMatches"] = [{"id": item["id"], "name": item["name"]} for item in matched[:8]]
        self.scope["headingMatchCount"] = len(matched)
        if len(matched) == 1:
            return {"section": matched[0]["id"]}
        return {}

    def action(self, request):
        """Return a host action or signal an eligible, inspected terminal offer."""
        history = request["history"]
        if not history:
            section = self._passage_scope(request["objective"])
            if self.scope["headingMatchCount"] > 1:
                return self._stop("HEADING_AMBIGUOUS", "clarify", decision="which_passage")
            self.scope["selectionBasis"] = "objective-heading" if section else "unique-eligible-passage"
            return "find_passages", section
        found = history[-1]["result"]
        if len(history) == 1:
            if found["status"] == "incomplete":
                return self._stop("PASSAGE_SEARCH_INCOMPLETE", "abstain", reason="incomplete_evidence")
            if not found["count"]:
                return self._stop("PASSAGE_NOT_FOUND", "abstain", reason="no_match")
            if found["count"] != 1:
                return self._stop("PASSAGE_AMBIGUOUS", "clarify", decision="which_passage")
            return "inspect_passage", {"passage": found["passages"][0]["handle"]}
        if len(history) == 2:
            self.scope["passage"] = self.passages[self._resolve(found["passage"], "passage")]
            references = _references(found["text"])
            if references is None:
                return self._stop("REFERENCE_METADATA_UNCERTAIN", "abstain", reason="incomplete_evidence")
            self.scope.update(referenceCount=len(references), references=references[:8])
            if not references:
                return self._stop("REFERENCE_NOT_FOUND", "abstain", reason="no_match")
            if len(references) != 1:
                return self._stop("REFERENCE_AMBIGUOUS", "clarify", decision="which_graph_node")
            if len(references[0]["label"]) > 96:
                return self._stop("REFERENCE_LIMIT", "abstain", reason="incomplete_evidence")
            return "find_nodes", references[0]
        if len(history) == 3:
            self.scope["lookup"] = {"status": found["status"], "count": found["count"], "match": "exact-label",
                                    "nodes": [{**row, "id": self._resolve(row["handle"], "node")}
                                              for row in found["nodes"]]}
            if found["status"] == "ambiguous":
                return self._stop("GRAPH_LABEL_AMBIGUOUS", "clarify", decision="ambiguous_target")
            if found["status"] == "no_match":
                return self._stop("GRAPH_LABEL_NOT_FOUND", "abstain", reason="no_match")
            if found["status"] != "matched":
                return self._stop("GRAPH_LOOKUP_INCOMPLETE", "abstain", reason="incomplete_evidence")
            node = found["nodes"][0]
            if node["kind"] != "MavenModule":
                return self._stop("TARGET_KIND_UNSUPPORTED", "abstain", reason="unsupported_scope")
            return "inspect_node", {"node": node["handle"]}
        if found["status"] != "matched" or not found.get("evidence"):
            return self._stop("NODE_INSPECTION_INCOMPLETE", "abstain", reason="incomplete_evidence")
        self.scope["targetEvidence"] = [self._resolve(item["handle"], "citation") for item in found["evidence"]]
        return None

    def _stop(self, code, action, **arguments):
        self.scope["reason"] = code
        return action, arguments
