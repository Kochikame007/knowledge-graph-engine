"""Read exact declared topology without reopening repository sources."""

from collections import defaultdict
import re

from kge_v5.local_go import bundle, declarations, flask_topology, topology
from kge_v5.sources.registry import RegistryError


SCHEMA = "kge-topology-answer/1"
MAX_PATHS = 8
MAX_ALTERNATIVES = 4
REQUEST = "DECLARED_PAGE_REQUEST_MATCH"
HOSTING = "DECLARED_ENDPOINT_HOSTING"
UNKNOWNS = dict(effectiveRouting="unknown", authentication="unknown", runtime="unknown")
_DIGEST = re.compile(r"[0-9a-f]{64}")
_OID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
_NODE_ID = re.compile(r"topology-node:[0-9a-f]{64}")


def _require(condition, code="INVALID_TOPOLOGY_ARTIFACT"):
    if not condition:
        raise RegistryError(code)


def _index(rows):
    _require(isinstance(rows, list))
    index = {row["id"]: row for row in rows}
    _require(len(index) == len(rows))
    return index


def _refs(values, index):
    _require(isinstance(values, list) and bool(values) and len(set(values)) == len(values) and set(values) <= index.keys())
    return set(values)


def _relative(path):
    return (isinstance(path, str) and 0 < len(path) <= 1024 and not re.search(r"[\\:\x00-\x1f\x7f]", path)
            and not {"", ".", ".."}.intersection(path.split("/")))


def _label(value):
    return isinstance(value, str) and 0 < len(value) <= 512 and not re.search(r"[\x00-\x1f\x7f]", value)


class DeclaredTopology:
    def __init__(self, base, addition, graph, revision):
        try:
            self._validate(base, addition, graph, revision)
        except RegistryError:
            raise
        except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
            raise RegistryError("INVALID_TOPOLOGY_ARTIFACT") from None
        self.graph = graph
        self.outgoing, self.incoming = defaultdict(list), defaultdict(list)
        for edge in sorted(self.edges.values(), key=lambda row: row["id"]):
            if edge["type"] in (REQUEST, HOSTING):
                self.outgoing[edge["from"]].append(edge)
                self.incoming[edge["to"]].append(edge)

    def _validate(self, base, addition, graph, revision):
        _require(isinstance(revision, str) and bool(re.fullmatch(r"topology:[0-9a-f]{64}", revision)),
                 "INVALID_TOPOLOGY_REVISION")
        _require(graph["schemaVersion"] == topology.DECLARED_VERSION, "TOPOLOGY_SCHEMA_UNSUPPORTED")
        body = {key: value for key, value in graph.items() if key != "revision"}
        _require(set(body) == {"schemaVersion", "snapshot", "tree", "baseRevision", "declarationsRevision",
                               "nodes", "edges", "evidence"})
        _require(graph["revision"] == revision == "topology:" + bundle._digest(body), "TOPOLOGY_REVISION_MISMATCH")
        _require(sum(len(graph[key]) for key in ("nodes", "edges", "evidence")) <= topology.MAX_RECORDS,
                 "TOPOLOGY_ARTIFACT_LIMIT")
        bundle.validate(base)
        extra = {key: value for key, value in addition.items() if key != "revision"}
        _require(addition["schemaVersion"] == declarations.VERSION and graph["baseRevision"] == bundle.revision(base)
                 and graph["baseRevision"] == addition["baseRevision"]
                 and graph["snapshot"] == base["snapshot"] == addition["snapshot"]
                 and bool(_OID.fullmatch(graph["tree"])) and graph["tree"] == addition["tree"]
                 and graph["declarationsRevision"] == addition["revision"] == "decl:" + bundle._digest(extra),
                 "TOPOLOGY_COMPANION_MISMATCH")
        self.nodes, self.edges, self.evidence = (_index(graph[key]) for key in ("nodes", "edges", "evidence"))
        for document in (base, addition):
            _index(document["nodes"])
        self.files = {}
        repository, commit = (graph["snapshot"][key] for key in ("repositoryId", "commit"))
        for document in (base, addition, graph):
            for row in document["nodes"]:
                if row["kind"] == "File":
                    path = row["path"]
                    _require(_relative(path) and row["id"] == bundle._id("file", repository, path)
                             and row["id"] not in self.files)
                    self.files[row["id"]] = path
        for row in self.evidence.values():
            first, last = row["startLine"], row["endLine"]
            _require(set(row) == {"id", "fileId", "startLine", "endLine", "sha256", "method"}
                     and row["fileId"] in self.files and type(first) is int and type(last) is int
                     and 1 <= first <= last <= topology.MAX_LINES and bool(_DIGEST.fullmatch(row["sha256"]))
                     and row["method"] == "static_extraction" and row["id"] == bundle._id(
                         "topology-ev", commit, row["fileId"], first, last, row["sha256"]))
        used = set()
        for row in self.nodes.values():
            kind = row["kind"]
            if kind == "File":
                _require(set(row) == {"id", "path", "category", "kind"} and row["category"] == "Application")
                continue
            _require(bool(_NODE_ID.fullmatch(row["id"])) and row["category"] == "Application"
                     and _label(row["name"]) and _relative(row["path"]))
            refs = _refs(row["evidenceIds"], self.evidence)
            _require(any(self.location(id_) == row["path"] for id_ in refs))
            used.update(refs)
            fields = {"id", "path", "category", "kind", "name", "evidenceIds"}
            if kind == "Service":
                optional = {"effectiveRouting"} if row.get("effectiveRouting") == "unknown" else set()
                _require(set(row) == fields | {"entryPoint", "buildContext"} | optional
                         and _label(row["entryPoint"]) and re.fullmatch(r"[\w.]+:[A-Za-z_]\w*", row["entryPoint"])
                         and (row["buildContext"] == "." or _relative(row["buildContext"])))
            else:
                _require(kind in {"UIPage", "APIEndpoint"} and row["method"] in flask_topology.METHODS
                         and flask_topology.route(row["route"]) and _label(row["handler"]))
                fields.update(("method", "route", "handler"))
                if kind == "UIPage":
                    _require(row["method"] == "GET" and row["name"] == row["route"] and _relative(row["template"])
                             and any(self.location(id_) == row["template"] for id_ in refs))
                    fields.add("template")
                else:
                    _require(row["name"] == row["method"] + " " + row["route"])
                _require(set(row) == fields)
        kinds = topology.ENDPOINTS | topology.DECLARED_ENDPOINTS
        for row in self.edges.values():
            left, right = self.nodes[row["from"]], self.nodes[row["to"]]
            _require((left["kind"], right["kind"]) == kinds[row["type"]]
                     and row["id"] == bundle._id("topology-edge", repository, row["type"], row["from"], row["to"]))
            refs = _refs(row["evidenceIds"], self.evidence)
            used.update(refs)
            fields = {"id", "type", "from", "to", "evidenceIds"}
            if row["type"] in topology.DECLARED_ENDPOINTS:
                fields.update(("basis", "effectiveRouting", "authorityGaps"))
                _require(row["basis"] == "explicit_declarations" and row["effectiveRouting"] == "unknown"
                         and isinstance(row["authorityGaps"], list) and len(row["authorityGaps"]) > 0)
                for gap in row["authorityGaps"]:
                    _require(set(gap) == {"kind", "evidenceIds"} and _label(gap["kind"])
                             and _refs(gap["evidenceIds"], self.evidence) <= refs)
                if row["type"] == HOSTING:
                    _require(right.get("effectiveRouting") == "unknown")
            left_refs = {key for key in left["evidenceIds"] if left["kind"] != "UIPage"
                         or self.location(key) != left["template"]}
            _require(set(row) == fields and left_refs <= refs and set(right["evidenceIds"]) <= refs)
        _require(used == self.evidence.keys())

    def location(self, evidence_id):
        return self.files[self.evidence[evidence_id]["fileId"]]

    def _primary(self, request, hosting):
        page, endpoint, service = (self.nodes[key] for key in (request["from"], request["to"], hosting["to"]))
        excluded = (set(page["evidenceIds"]) | set(endpoint["evidenceIds"]) |
                    {key for gap in request["authorityGaps"] for key in gap["evidenceIds"]})
        local = [key for key in request["evidenceIds"] if key not in excluded]
        ownership = [i for i, key in enumerate(local) if self.location(key) == page["template"]]
        primary = []
        if ownership:
            # The producer appends the owned template tag before the request
            # spans. Withhold the compact role if the residual section is mixed.
            offset = ownership[-1]
            tag, *section = local[offset:]
            if section and self.location(section[0]) != page["template"] and len({self.location(i) for i in section}) == 1:
                following = request["evidenceIds"][request["evidenceIds"].index(tag) + 1:]
                if following and self.location(following[0]) == self.location(section[0]):
                    primary.extend(((request, "ownedScriptTag", tag), (request, "literalRequest", following[0])))
        if handler := self._handler(endpoint):
            primary.append((request, "registeredHandler", handler))
        launch = [gap["evidenceIds"] for gap in hosting["authorityGaps"] if gap["kind"] == "declared_launch_effects_unknown"]
        if len(launch) == 1 and len(launch[0]) >= 3:
            root, named_service = launch[0][:2]
            entry = launch[0][-1]
            # The manifest proof starts with the services map and then its
            # selected child key. The launch gap ends with the WSGI assignment.
            if (self.location(root) == self.location(named_service) == service["path"]
                    and self.location(entry) != service["path"]
                    and {named_service, entry} <= set(service["evidenceIds"])):
                primary.extend(((hosting, "serviceDeclaration", named_service), (hosting, "serviceEntry", entry)))
        gaps = [gap for gap in hosting["authorityGaps"] if gap["kind"] == "opaque_application_initializer"]
        if not gaps:
            gaps = [gap for gap in hosting["authorityGaps"] if gap["kind"] == "declared_launch_effects_unknown"]
        if gaps:
            primary.append((hosting, "authorityGap", gaps[0]["evidenceIds"][-1]))
        return [{"role": role, "edgeId": edge["id"], "evidenceId": key} for edge, role, key in primary]

    def _handler(self, endpoint):
        local = [key for key in endpoint["evidenceIds"] if self.location(key) == endpoint["path"]]
        if local:
            last = self.evidence[local[-1]]
            if last["startLine"] == last["endLine"]:
                return local[-1]

    def _unlinked(self, alternatives, method, route):
        services = {path["nodeIds"][-1] for path in alternatives}
        if len(services) != 1:
            return []
        service, = services
        matches = [edge for edge in self.incoming[service] if edge["type"] == HOSTING
                   and self.nodes[edge["from"]]["method"] == method and self.nodes[edge["from"]]["route"] == route]
        if len(matches) != 1:
            return []
        edge, = matches
        endpoint = self.nodes[edge["from"]]
        locator = self._handler(endpoint)
        cites = [{"role": "unlinkedRegisteredHandler", "edgeId": edge["id"], "evidenceId": locator}] if locator else []
        return [{"endpointId": endpoint["id"], "serviceId": service, "hostingEdgeId": edge["id"],
                 "pageLink": "absent_within_scope", "primaryCitations": cites}]

    def project(self, mode, *, seed=None, target=None, direction="outgoing", method=None, route=None, limit=MAX_PATHS):
        _require(mode in {"path", "request", "runtime"} and direction in {"outgoing", "incoming"}
                 and type(limit) is int and 1 <= limit <= MAX_PATHS
                 and (mode == "path" or target is None) and (mode == "request" or method is None and route is None),
                 "INVALID_TOPOLOGY_QUERY")
        query = {"mode": mode}
        if mode != "runtime" or seed is not None:
            query.update(seed=seed, direction=direction)
        if target is not None:
            query["target"] = target
        if mode == "request":
            query.update(method=method, route=route)
        result = {"schemaVersion": SCHEMA, "revision": self.graph["revision"], "snapshot": self.graph["snapshot"],
                  "tree": self.graph["tree"], "query": query, "unknowns": dict(UNKNOWNS),
                  "primaryCitationBasis": "ordered_producer_evidence",
                  "coverage": {"scope": "declared_topology_only", "completeWithinScope": False, "pathLimit": limit,
                               "alternativeLimit": MAX_ALTERNATIVES},
                  "paths": [], "alternatives": [], "unlinkedDeclarations": [], "nodes": [], "edges": [], "evidence": []}
        if mode == "request" and (method not in flask_topology.METHODS or not isinstance(route, str)
                                  or not flask_topology.route(route) or direction != "outgoing"):
            return {**result, "status": "unsupported", "reason": "request_scope_unsupported"}
        if mode == "runtime" and seed is None:
            return {**result, "status": "unknown", "reason": "runtime_evidence_unavailable"}
        if any(key not in self.nodes for key in (seed, target) if key is not None) or seed is None:
            return {**result, "status": "missing", "reason": "node_not_in_graph"}
        schema = ("UIPage", "Service") if direction == "outgoing" else ("Service", "UIPage")
        if self.nodes[seed]["kind"] != schema[0] or target is not None and self.nodes[target]["kind"] != schema[1]:
            return {**result, "status": "unsupported", "reason": "unsupported_seed_or_target_kind"}
        index = self.outgoing if direction == "outgoing" else self.incoming
        take = "to" if direction == "outgoing" else "from"
        first_kind, last_kind = (REQUEST, HOSTING) if direction == "outgoing" else (HOSTING, REQUEST)
        paths, alternatives, incomplete = [], [], False
        for first in index[seed]:
            if first["type"] != first_kind:
                continue
            endpoint = self.nodes[first[take]]
            if mode == "request" and endpoint["route"] != route:
                continue
            other_method = mode == "request" and endpoint["method"] != method
            next_steps = [edge for edge in index[first[take]] if edge["type"] == last_kind]
            if direction == "outgoing" and not next_steps and not other_method:
                incomplete = True
            for second in next_steps:
                if target is not None and second[take] != target:
                    continue
                rows, cap = (alternatives, MAX_ALTERNATIVES) if other_method else (paths, limit)
                if len(rows) == cap:
                    incomplete = True
                    continue
                request, hosting = (first, second) if direction == "outgoing" else (second, first)
                rows.append({"nodeIds": [request["from"], request["to"], hosting["to"]],
                             "edgeIds": [request["id"], hosting["id"]],
                             "primaryCitations": self._primary(request, hosting)})
        result["coverage"]["completeWithinScope"] = not incomplete
        result.update(paths=paths, alternatives=alternatives)
        if mode == "request" and not paths and not incomplete:
            result["unlinkedDeclarations"] = self._unlinked(alternatives, method, route)
        self._include_records(result, (seed, target), (*paths, *alternatives))
        if mode == "runtime":
            return {**result, "status": "unknown", "reason": "runtime_evidence_unavailable"}
        if incomplete:
            return {**result, "status": "incomplete", "reason": "partial_path_or_query_limit"}
        return {**result, "status": "supported" if paths else "no_match"}

    def _include_records(self, result, scope, paths):
        node_ids = {key for path in paths for key in path["nodeIds"]} | {key for key in scope if key is not None}
        edge_ids = {key for path in paths for key in path["edgeIds"]}
        for row in result["unlinkedDeclarations"]:
            node_ids.update((row["endpointId"], row["serviceId"]))
            edge_ids.add(row["hostingEdgeId"])
        result["nodes"] = [self.nodes[key] for key in sorted(node_ids)]
        result["edges"] = [self.edges[key] for key in sorted(edge_ids)]
        evidence_ids = {key for row in (*result["nodes"], *result["edges"]) for key in row.get("evidenceIds", ())}
        result["evidence"] = [{"path": self.location(key), **self.evidence[key]} for key in sorted(evidence_ids)]
