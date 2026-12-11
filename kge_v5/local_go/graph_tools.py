"""Bounded, session-scoped reads over validated local application topology."""

from collections import defaultdict
import re
from secrets import token_hex

from jsonschema import Draft202012Validator

from kge_v5.graph.compiler import canonical_json
from kge_v5.local_go.topology_reader import HOSTING, REQUEST, UNKNOWNS
from kge_v5.sources.registry import RegistryError


PAGE = 4
MAX_HANDLES = 192
MAX_RESULT_BYTES = 3500
HANDLE = r"^[necp][1-9][0-9]{0,2}-[0-9a-f]{12}$"
SCOPE = "pinned declared graph only"
_KINDS = ("UIPage", "APIEndpoint", "Service", "File")
_TYPES = (REQUEST, HOSTING)
_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS")
_TEXT = {"type": "string", "minLength": 1, "maxLength": 160, "pattern": r"^[^\x00-\x1f\x7f]+$"}
_HANDLE = {"type": "string", "pattern": HANDLE}
_DIRECTION = {"enum": ["incoming", "outgoing"]}


def _tool(name, description, props=None, required=()):
    return {"type": "function", "function": {"name": name, "description": description,
            "parameters": {"type": "object", "properties": props or {}, "required": list(required),
                           "additionalProperties": False}}}


TOOLS = (
    _tool("graph_find", "Find graph nodes by kind and optional name or path text, HTTP method, or exact route.",
          {"kind": {"enum": list(_KINDS)}, "text": _TEXT, "method": {"enum": list(_METHODS)}, "route": _TEXT}, ("kind",)),
    _tool("graph_inspect", "Inspect an offered node, edge, or citation and its first page of evidence.",
          {"handle": _HANDLE}, ("handle",)),
    _tool("graph_neighbors", "Walk one hop from an offered node; direction filters the walk, not the original edge.",
          {"node": _HANDLE, "direction": _DIRECTION, "relation": {"enum": list(_TYPES)}}, ("node", "direction")),
    _tool("graph_path", "Find a declared page-to-service path from an offered page (outgoing) or service (incoming).",
          {"node": _HANDLE, "direction": _DIRECTION, "target": _HANDLE}, ("node", "direction")),
    _tool("graph_check", "Check a page link for an exact HTTP method and route; show scoped alternatives if available.",
          {"page": _HANDLE, "method": {"enum": list(_METHODS)}, "route": _TEXT}, ("page", "method", "route")),
    _tool("graph_runtime", "Without a node, report graph-wide runtime unknown. Give an offered node to see its scoped "
          "runtime, effective-routing and authentication unknowns and an authority citation when available.",
          {"node": _HANDLE}),
    _tool("graph_more", "Get the next page of an offered cursor.", {"cursor": _HANDLE}, ("cursor",)),
)
_VALIDATORS = {row["function"]["name"]: Draft202012Validator(row["function"]["parameters"]) for row in TOOLS}
_ARG_KINDS = {"node": "n", "page": "n", "target": "n", "handle": "nec", "cursor": "p"}


class GraphTools:
    def __init__(self, reader, session=None):
        self.reader = reader
        self.session = session or token_hex(6)
        if not re.fullmatch(r"[0-9a-f]{12}", self.session):
            raise RegistryError("GRAPH_TOOL_SESSION_INVALID")
        self.offered, self.handles, self.counts = {}, {}, defaultdict(int)
        self.pages = {}

    def _handle(self, kind, key):
        pair = kind, key
        if pair not in self.handles:
            if len(self.handles) >= MAX_HANDLES:
                raise RegistryError("GRAPH_TOOL_HANDLE_LIMIT")
            self.counts[kind] += 1
            handle = f"{kind}{self.counts[kind]}-{self.session}"
            self.handles[pair] = handle
            self.offered[handle] = pair
        return self.handles[pair]

    def validate(self, name, args):
        if not isinstance(name, str) or name not in _VALIDATORS:
            raise RegistryError("GRAPH_TOOL_UNSUPPORTED")
        if not isinstance(args, dict) or not _VALIDATORS[name].is_valid(args):
            raise RegistryError("GRAPH_TOOL_ARGUMENT_INVALID")
        for key, value in args.items():
            if key in {"text", "route"} and any(ord(char) < 32 or ord(char) == 127 for char in value):
                raise RegistryError("GRAPH_TOOL_ARGUMENT_INVALID")
            if key in _ARG_KINDS:
                pair = self.offered.get(value)
                if pair is None or pair[0] not in _ARG_KINDS[key]:
                    raise RegistryError("GRAPH_TOOL_HANDLE_DENIED")
        if "page" in args and self.reader.nodes[self._key(args["page"])]["kind"] != "UIPage":
            raise RegistryError("GRAPH_TOOL_HANDLE_DENIED")

    def _key(self, handle):
        return self.offered[handle][1]

    def execute(self, name, args):
        self.validate(name, args)
        fn = {"graph_find": self._find, "graph_inspect": self._inspect, "graph_neighbors": self._neighbors,
              "graph_path": self._path, "graph_check": self._check, "graph_runtime": self._runtime,
              "graph_more": self._more}[name]
        result = {"scope": SCOPE, **fn(**args)}
        if len(canonical_json(result).encode("utf-8")) > MAX_RESULT_BYTES:
            raise RegistryError("GRAPH_TOOL_RESULT_LIMIT")
        return result

    def _node(self, key):
        row = self.reader.nodes[key]
        fields = ("kind", "name", "path", "route", "method", "handler", "template", "entryPoint")
        return {"handle": self._handle("n", key), **{field: row[field] for field in fields if field in row}}

    def _edge(self, key):
        row = self.reader.edges[key]
        return {"handle": self._handle("e", key), "type": row["type"],
                "from": self._node(row["from"]), "to": self._node(row["to"]), "basis": row["basis"]}

    def _cite(self, key):
        row = self.reader.evidence[key]
        return {"handle": self._handle("c", key), "path": self.reader.location(key),
                "startLine": row["startLine"], "endLine": row["endLine"]}

    def _page(self, kind, ids, scope, offset=0):
        items = [self._item(kind, key) for key in ids[offset:offset + PAGE]]
        result = {"status": "supported" if items else "no_match", "query": scope, "items": items,
                  "completeWithinScope": offset + PAGE >= len(ids)}
        if not result["completeWithinScope"]:
            page = kind, ids, canonical_json(scope), offset + PAGE
            key = self._handle("p", page)
            self.pages[key] = kind, ids, scope, offset + PAGE
            result.update(status="incomplete", cursor=key)
        return result

    def _item(self, kind, key):
        return {"n": self._node, "e": self._edge, "c": self._cite}[kind](key)

    def _more(self, cursor):
        return self._page(*self.pages[cursor])

    def _find(self, kind, text=None, method=None, route=None):
        query = {key: value for key, value in {"kind": kind, "text": text, "method": method, "route": route}.items()
                 if value is not None}
        if (method or route) and kind not in {"UIPage", "APIEndpoint"}:
            return {"status": "unsupported", "query": query}
        needle = text.casefold() if text else None
        nodes = (row for row in self.reader.nodes.values() if row["kind"] == kind
                 and (method is None or row.get("method") == method) and (route is None or row.get("route") == route)
                 and (needle is None or any(needle in row.get(field, "").casefold()
                                            for field in ("name", "path", "route", "handler", "entryPoint", "template"))))
        ids = tuple(row["id"] for row in sorted(nodes, key=lambda row: (row.get("name", row["path"]), row["id"])))
        return self._page("n", ids, query)

    def _inspect(self, handle):
        kind, key = self.offered[handle]
        item = self._item(kind, key)
        if kind == "c":
            return {"status": "supported", "item": item}
        row = (self.reader.nodes if kind == "n" else self.reader.edges)[key]
        proof = tuple(row.get("evidenceIds", ()))
        result = {"status": "supported", "item": item, "evidence": self._page("c", proof, {"handle": handle})}
        if kind == "e":
            result["unknowns"] = UNKNOWNS
            result["authorityKinds"] = list(dict.fromkeys(gap["kind"] for gap in row["authorityGaps"]))
        return result

    def _neighbors(self, node, direction, relation=None):
        index = self.reader.incoming if direction == "incoming" else self.reader.outgoing
        query = {"node": node, "direction": direction}
        if relation is not None:
            query["relation"] = relation
        return self._page("e", tuple(row["id"] for row in index[self._key(node)] if not relation
                                     or row["type"] == relation), query)

    def _primary(self, rows):
        return [{"role": row["role"], "edge": self._handle("e", row["edgeId"]), **self._cite(row["evidenceId"])}
                for row in rows]

    def _path_row(self, row):
        return {"nodes": [self._node(key) for key in row["nodeIds"]],
                "edges": [{"handle": self._handle("e", key), "type": self.reader.edges[key]["type"],
                           "from": self._handle("n", self.reader.edges[key]["from"]),
                           "to": self._handle("n", self.reader.edges[key]["to"])} for key in row["edgeIds"]],
                "primaryCitations": self._primary(row["primaryCitations"])}

    def _read(self, mode, args, query):
        result = self.reader.project(mode, limit=1, **args)
        out = {"status": result["status"], "query": query, "unknowns": result["unknowns"],
               "completeWithinScope": result["coverage"]["completeWithinScope"]}
        if result.get("reason"):
            out["reason"] = result["reason"]
        if result["paths"]:
            out["path"] = self._path_row(result["paths"][0])
        if result["alternatives"]:
            out["nearby"] = self._path_row(result["alternatives"][0])
            if len(result["alternatives"]) > 1:
                out.update(status="incomplete", completeWithinScope=False)
        if result["unlinkedDeclarations"]:
            row, = result["unlinkedDeclarations"]
            out["endpointWithoutPageLink"] = {
                "endpoint": self._node(row["endpointId"]), "service": self._handle("n", row["serviceId"]),
                "hosting": self._handle("e", row["hostingEdgeId"]), "pageLink": row["pageLink"],
                "primaryCitations": self._primary(row["primaryCitations"])}
        return out

    def _path(self, node, direction, target=None):
        query = {"node": node, "direction": direction}
        if target is not None:
            query["target"] = target
        return self._read("path", {"seed": self._key(node), "direction": direction,
                                   "target": self._key(target) if target else None}, query)

    def _check(self, page, method, route):
        return self._read("request", {"seed": self._key(page), "method": method, "route": route},
                          {"page": page, "method": method, "route": route})

    def _runtime(self, node=None):
        result = {"status": "unknown", "reason": "static_declarations_only", "unknowns": UNKNOWNS}
        if node is not None:
            key = self._key(node)
            result["subject"] = self._node(key)
            edges = (*self.reader.outgoing[key], *self.reader.incoming[key])
            for edge in edges:
                gap = next((gap for gap in edge["authorityGaps"]
                            if gap["kind"] in {"opaque_application_initializer", "declared_launch_effects_unknown"}), None)
                if gap:
                    result["authority"] = {"kind": gap["kind"], "edge": self._handle("e", edge["id"]),
                                           **self._cite(gap["evidenceIds"][-1])}
                    break
        return result

    def ledger(self):
        return {handle: {"kind": kind, "canonicalId": key} for handle, (kind, key) in self.offered.items()
                if kind != "p"}
