"""Build and validate a pinned addendum without changing the Go bundle."""

from collections import Counter
from hashlib import sha256
import posixpath
import re

from kge_v5.local_go import bundle, declared_text
from kge_v5.sources.evidence import redact
from kge_v5.sources.registry import RegistryError


VERSION = "kge-declarations/1"
MAX_RECORDS = 20_000
MAX_LINES = 12_000
LANES = ("Docs", "Modules", "Workflows")
ENDPOINTS = {
    "DECLARES_DOCUMENT": ("File", {"Document"}),
    "HAS_HEADING": ("Document", {"Heading"}),
    "LINKS_TO": ("Document", {"File", "Heading", "Reference"}),
    "DECLARES_MODULE": ("File", {"Module"}),
    "DECLARES_GO_VERSION": ("Module", {"GoVersion"}),
    "REQUIRES": ("Module", {"ModuleVersion"}),
    "REPLACES": ("Module", {"Replacement"}),
    "DECLARES_WORKFLOW": ("File", {"Workflow"}),
    "HAS_JOB": ("Workflow", {"Job"}),
    "NEEDS": ("Job", {"Job", "Reference"}),
    "USES": ("Job", {"File", "Reference"}),
}
_ID = re.compile(r"[a-z-]+:[0-9a-f]{64}")
_REMOTE_USE = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_./-]+)?@[A-Za-z0-9_./-]+")


def vocabulary():
    """Describe supported declaration kinds independently of projected facts."""
    node_kinds = {kind for source, targets in ENDPOINTS.values() for kind in (source, *targets)}
    predicates = {
        predicate: {"sourceKind": source, "targetKinds": sorted(targets)}
        for predicate, (source, targets) in sorted(ENDPOINTS.items())
    }
    return {"schemaVersion": VERSION, "nodeKinds": sorted(node_kinds), "predicates": predicates}


def _local_path(base, target):
    if (not target or target.startswith("/") or any(char in target for char in "\\%?#:")
            or any(ord(char) <= 32 for char in target)):
        return None
    normalized = posixpath.normpath(posixpath.join(base, target))
    return None if normalized in (".", "..") or normalized.startswith("../") else normalized


class _Projection:
    def __init__(self, base, tree, inventory, inputs):
        self.base, self.tree, self.inventory, self.inputs = base, tree, inventory, inputs
        self.repository = base["snapshot"]["repositoryId"]
        self.commit = base["snapshot"]["commit"]
        self.base_files = {item["path"]: item["id"] for item in base["nodes"] if item["kind"] == "File"}
        self.nodes, self.edges, self.evidence = {}, {}, {}
        self.raw, self.rows, self.headings, self.pending = {}, {}, {}, []

    def node(self, lane, kind, path, label, identity, **properties):
        key = bundle._id("decl-node", self.repository, kind, path, identity)
        self.nodes[key] = {"id": key, "kind": kind, "path": path, "name": label, "category": lane,
                           "identity": identity, **properties}
        return key

    def file(self, path, lane):
        if path in self.base_files:
            return self.base_files[path]
        key = bundle._id("file", self.repository, path)
        self.nodes.setdefault(key, {"id": key, "kind": "File", "path": path, "category": lane})
        return key

    def edge(self, relation, source, target, path, first, last=None):
        last = first if last is None else last
        raw = self.raw[path]
        if not 1 <= first <= last <= len(raw):
            raise RegistryError("DECLARATION_EVIDENCE_MISMATCH")
        digest = sha256(b"".join(raw[first - 1:last])).hexdigest()
        file_id = self.file(path, self.rows[path]["category"])
        evidence_id = bundle._id("decl-ev", self.commit, file_id, first, last, digest)
        self.evidence[evidence_id] = {"id": evidence_id, "fileId": file_id, "startLine": first, "endLine": last,
                                     "sha256": digest, "method": "static_extraction"}
        edge_id = bundle._id("decl-edge", relation, source, target, evidence_id)
        self.edges[edge_id] = {"id": edge_id, "type": relation, "from": source, "to": target,
                               "evidenceId": evidence_id}
        if len(self.nodes) + len(self.edges) + len(self.evidence) > MAX_RECORDS:
            raise RegistryError("DECLARATION_GRAPH_BUDGET")

    def reference(self, lane, path, target, state):
        if state != "external":
            self.rows[path]["unresolved"] += 1
        else:
            self.rows[path]["external"] += 1
        return self.node(lane, "Reference", path, target, [state, target], state=state)

    def ordinary(self, path):
        return self.inventory.get(path, {}).get("ordinary") is True

    def docs(self, path, lines):
        headings, links = declared_text.markdown(lines)
        doc = self.node("Docs", "Document", path, path, None)
        self.edge("DECLARES_DOCUMENT", self.file(path, "Docs"), doc, path, 1)
        index = self.headings.setdefault(path, {})
        for name, level, anchor, first, last in headings:
            if redact(name) != name:
                self.rows[path]["unresolved"] += 1
                continue
            node = self.node("Docs", "Heading", path, name, [first, last], level=level)
            self.edge("HAS_HEADING", doc, node, path, first, last)
            if anchor:
                index.setdefault(anchor, []).append(node)
        self.pending.extend(("Docs", doc, path, first, target, None) for first, target in links)

    def modules(self, path, lines):
        (line, name), versions, requires, replacements, issues = declared_text.module(lines)
        source = self.node("Modules", "Module", path, name, None)
        self.edge("DECLARES_MODULE", self.file(path, "Modules"), source, path, line)
        for first, version in versions:
            target = self.node("Modules", "GoVersion", path, "Go " + version, version, version=version)
            self.edge("DECLARES_GO_VERSION", source, target, path, first)
        for first, dependency, version in requires:
            target = self.node("Modules", "ModuleVersion", path, dependency + " " + version, [dependency, version],
                               module=dependency, version=version)
            self.edge("REQUIRES", source, target, path, first)
        for first, old, new in replacements:
            properties = {"module": old[0], "version": old[1] if len(old) == 2 else None,
                          "scope": "exact_version" if len(old) == 2 else "all_versions",
                          "target": new[0], "targetVersion": new[1] if len(new) == 2 else None,
                          "targetKind": "module" if len(new) == 2 else "local_path"}
            target = self.node("Modules", "Replacement", path, " ".join(old) + " → " + " ".join(new),
                               [old, new], **properties)
            self.edge("REPLACES", source, target, path, first)
        self.rows[path]["issues"] = dict(issues)
        self.rows[path]["unresolved"] += sum(issues.values())

    def workflows(self, path, text):
        first, jobs, issues = declared_text.workflow(text)
        source = self.node("Workflows", "Workflow", path, posixpath.basename(path), None)
        self.edge("DECLARES_WORKFLOW", self.file(path, "Workflows"), source, path, first)
        ids = {}
        for job, (line, _) in jobs.items():
            ids[job] = self.node("Workflows", "Job", path, job, job)
            self.edge("HAS_JOB", source, ids[job], path, line)
        for job, (_, related) in jobs.items():
            for relation, target, line, form in related:
                if relation == "needs":
                    state = "dynamic" if "${{" in target else "unresolved"
                    dest = ids.get(target) or self.reference("Workflows", path, target, state)
                    self.edge("NEEDS", ids[job], dest, path, line)
                else:
                    self.pending.append(("Workflows", ids[job], path, line, target, form))
        self.rows[path]["issues"] = dict(issues)
        self.rows[path]["unresolved"] += sum(issues.values())

    def doc_target(self, path, target):
        if redact(target) != target:
            return self.reference("Docs", path, "Protected reference", "withheld")
        if re.match(r"(?i)(?:https?://|mailto:|//)", target):
            return self.reference("Docs", path, target, "external")
        location, marker, anchor = target.partition("#")
        candidate = _local_path(posixpath.dirname(path), location) if location else path
        if not candidate or not self.ordinary(candidate):
            return self.reference("Docs", path, target, "unresolved")
        if marker:
            matches = self.headings.get(candidate, {}).get(anchor, [])
            if len(matches) == 1:
                return matches[0]
            return self.reference("Docs", path, target, "ambiguous" if len(matches) > 1 else "unresolved")
        return self.file(candidate, self.rows.get(candidate, {}).get("category", "Files"))

    def action_target(self, path, target, form):
        if redact(target) != target:
            return self.reference("Workflows", path, "Protected reference", "withheld")
        if "${{" in target:
            return self.reference("Workflows", path, target, "dynamic")
        if _REMOTE_USE.fullmatch(target) or re.fullmatch(r"docker://[A-Za-z0-9_./:@-]+", target):
            return self.reference("Workflows", path, target, "external")
        if target.startswith("./") and ".." not in target.split("/"):
            candidate = _local_path("", target)
            if candidate and form == "job" and candidate in self.rows and (
                    self.rows[candidate]["category"] == "Workflows" and self.ordinary(candidate)):
                return self.file(candidate, "Workflows")
            if candidate and form == "step":
                candidates = [candidate + "/" + name for name in ("action.yml", "action.yaml")
                              if candidate + "/" + name in self.inventory]
                if len(candidates) == 1 and self.ordinary(candidates[0]):
                    return self.file(candidates[0], "Workflows")
                if len(candidates) > 1:
                    return self.reference("Workflows", path, target, "ambiguous")
        return self.reference("Workflows", path, target, "unresolved")

    def run(self):
        for path, (lane, data, reason) in self.inputs.items():
            row = self.rows[path] = {"category": lane, "outcome": reason or "parsed", "unresolved": 0, "external": 0,
                                     "parsed": False, "represented": False, "linked": 0}
            if data is None:
                continue
            raw = bundle._line_bytes(data)
            if not raw or len(raw) > MAX_LINES:
                row["outcome"] = "empty_source" if not raw else "line_budget"
                continue
            try:
                text = data.decode("utf-8")
                if "\x00" in text:
                    raise ValueError("not text")
                self.raw[path] = raw
                lines = [line.decode("utf-8").rstrip("\r\n") for line in raw]
                if lane == "Docs":
                    self.docs(path, lines)
                elif lane == "Modules":
                    self.modules(path, lines)
                else:
                    self.workflows(path, text)
                row["parsed"] = row["represented"] = True
            except RegistryError:
                raise
            except ValueError:
                row["outcome"] = "unsupported_source"
        for lane, owner, path, line, target, form in self.pending:
            if lane == "Docs":
                self.edge("LINKS_TO", owner, self.doc_target(path, target), path, line)
            else:
                self.edge("USES", owner, self.action_target(path, target, form), path, line)
        nodes = {row["id"]: row for row in self.base["nodes"]}
        nodes.update(self.nodes)
        for edge in self.edges.values():
            path = nodes[self.evidence[edge["evidenceId"]]["fileId"]]["path"]
            if edge["type"] in ("LINKS_TO", "REQUIRES", "REPLACES", "USES", "NEEDS"):
                if nodes[edge["to"]]["kind"] != "Reference":
                    self.rows[path]["linked"] += 1
        extension = {"schemaVersion": VERSION, "baseRevision": bundle.revision(self.base),
                     "snapshot": self.base["snapshot"], "tree": self.tree,
                     "nodes": sorted(self.nodes.values(), key=lambda row: row["id"]),
                     "edges": sorted(self.edges.values(), key=lambda row: row["id"]),
                     "evidence": sorted(self.evidence.values(), key=lambda row: row["id"])}
        counts = {}
        for lane in LANES:
            rows = [row for row in self.rows.values() if row["category"] == lane]
            counts[lane] = {"tracked": len(rows), **{key: sum(row[key] for row in rows)
                            for key in ("parsed", "represented", "linked", "unresolved", "external")}}
        return {**extension, "revision": "decl:" + bundle._digest(extension)}, {
            "counts": counts, "paths": self.rows, "nodeDelta": len(self.nodes), "edgeDelta": len(self.edges),
            "citationDelta": len(self.evidence)}


def build(base, tree, inventory, inputs):
    projection = _Projection(base, tree, inventory, inputs)
    extension, coverage = projection.run()
    _validate_structure(base, tree, extension, inventory, projection.raw)
    return extension, coverage


def validate(base, tree, extension, inventory, inputs):
    """Rejoin a supplied addendum to the deterministic pinned-source proof."""
    projection = _Projection(base, tree, inventory, inputs)
    expected, _ = projection.run()
    _validate_structure(base, tree, extension, inventory, projection.raw)
    if extension != expected:
        raise RegistryError("DECLARATION_SOURCE_MISMATCH")


def _validate_structure(base, tree, extension, inventory, raw):
    """Verify base binding, exact paths, typed direction and pinned citation bytes."""
    try:
        body = {key: value for key, value in extension.items() if key != "revision"}
        if (set(body) != {"schemaVersion", "baseRevision", "snapshot", "tree", "nodes", "edges", "evidence"}
                or extension["schemaVersion"] != VERSION or extension["baseRevision"] != bundle.revision(base)
                or extension["snapshot"] != base["snapshot"] or extension["tree"] != tree
                or extension["revision"] != "decl:" + bundle._digest(body)):
            raise RegistryError("DECLARATION_BASE_MISMATCH")
        groups = [extension[key] for key in ("nodes", "edges", "evidence")]
        ids = [row["id"] for group in groups for row in group]
        occupied = {row["id"] for key in ("nodes", "edges", "evidence") for row in base[key]}
        if len(set(ids)) != len(ids) or occupied.intersection(ids) or any(not _ID.fullmatch(key) for key in ids):
            raise RegistryError("INVALID_DECLARATION_GRAPH")
        nodes = {row["id"]: row for row in (*base["nodes"], *extension["nodes"])}
        snapshot = base["snapshot"]
        for row in extension["nodes"]:
            if inventory[row["path"]]["ordinary"] is not True:
                raise RegistryError("INVALID_DECLARATION_GRAPH")
            key = (bundle._id("file", snapshot["repositoryId"], row["path"]) if row["kind"] == "File" else
                   bundle._id("decl-node", snapshot["repositoryId"], row["kind"], row["path"], row["identity"]))
            if row["id"] != key or row["category"] not in {*LANES, "Files"}:
                raise RegistryError("INVALID_DECLARATION_GRAPH")
        evidence = {row["id"]: row for row in extension["evidence"]}
        for row in evidence.values():
            file = nodes[row["fileId"]]
            lines = raw[file["path"]]
            first, last = row["startLine"], row["endLine"]
            if file["kind"] != "File" or not 1 <= first <= last <= len(lines) or row["method"] != "static_extraction":
                raise RegistryError("DECLARATION_EVIDENCE_MISMATCH")
            digest = sha256(b"".join(lines[first - 1:last])).hexdigest()
            if (digest != row["sha256"] or row["id"] !=
                    bundle._id("decl-ev", snapshot["commit"], row["fileId"], first, last, digest)):
                raise RegistryError("DECLARATION_EVIDENCE_MISMATCH")
        seen = set()
        for row in extension["edges"]:
            source, target = nodes[row["from"]], nodes[row["to"]]
            citation = evidence[row["evidenceId"]]
            left_kind, right_kinds = ENDPOINTS[row["type"]]
            if (source["kind"] != left_kind or target["kind"] not in right_kinds
                    or source["path"] != nodes[citation["fileId"]]["path"]
                    or row["type"] in {"DECLARES_DOCUMENT", "HAS_HEADING", "DECLARES_MODULE", "DECLARES_GO_VERSION",
                                       "DECLARES_WORKFLOW", "HAS_JOB", "NEEDS"} and source["path"] != target["path"]
                    or row["id"] != bundle._id("decl-edge", row["type"], row["from"], row["to"], row["evidenceId"])):
                raise RegistryError("INVALID_DECLARATION_GRAPH")
            seen.add(citation["id"])
        if seen != evidence.keys():
            raise RegistryError("INVALID_DECLARATION_GRAPH")
    except RegistryError:
        raise
    except (KeyError, AttributeError, TypeError, ValueError):
        raise RegistryError("INVALID_DECLARATION_GRAPH") from None
