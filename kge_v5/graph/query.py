"""Read-only discovery, navigable hierarchy and bounded graph traversal."""

from collections import deque
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import hmac
import re
import secrets

from kge_v5.graph.compiler import _project_view, visible_graph
from kge_v5.graph.ontology import ModelError, deployment_endpoint
from kge_v5.sources.registry import _digest


def _objective_terms(text):
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    words = re.findall(r"[^\W_]+", text.casefold())
    return {word[:-1] if len(word) > 3 and word.endswith("s")
            and not word.endswith(("ss", "us", "is")) else word for word in words}


@dataclass(frozen=True)
class TraversalBudget:
    depth: int = 3
    nodes: int = 40
    edges: int = 80
    work: int = 500
    paths: int = 8


def _budgets(budget):
    checks = ((budget.depth, 0, 20), (budget.nodes, 1, 5000), (budget.edges, 1, 10000),
              (budget.work, 1, 50000), (budget.paths, 1, 1000))
    if any(type(value) is not int or not lower <= value <= upper for value, lower, upper in checks):
        raise ModelError("INVALID_BUDGET")


class GraphQuery:
    """Query one pinned graph through a trusted visibility callback."""

    def __init__(self, compiled, *, allowed, cursor_key=None, freshness=None):
        self.revision = compiled["revision"]
        self._compiled = compiled
        self._allowed = allowed
        self._freshness = freshness
        self._view = visible_graph(compiled, allowed, include_conditional=True)
        self._cursor_key = secrets.token_bytes(32) if cursor_key is None else cursor_key
        self._bound_incoming = {}
        for source, target in self._view["resolvedReferences"].items():
            self._bound_incoming.setdefault(target, []).extend(self._view["reverse"][source])
        visible_angular_references = {row["to"] for row in self._view["assertions"].values()
                                      if row.get("angularHttpCaller") == 1}
        self._angular_resolutions = {
            row["referenceId"]: {"bindingId": row["id"], "referenceId": row["referenceId"],
                                 "targetId": row["apiId"], "evidenceIds": row["evidenceIds"]}
            for row in compiled["bindings"].values()
            if row.get("angularHttpCaller") == 1 and row["referenceId"] in self._view["resolvedReferences"]
            and row["referenceId"] in visible_angular_references
        }
        self._conditional = self._view.get("conditionalBindings", {})
        self._hidden_http_calls = set(self._view.get("hiddenHttpCalls", ()))
        self._conditional_incoming = {}
        for edge, binding in self._conditional.items():
            self._conditional_incoming.setdefault(binding["targetId"], []).append(edge)

    def _id(self, item_id):
        if not isinstance(item_id, str):
            raise ModelError("NOT_FOUND")
        resolved = self._view["aliases"].get(item_id, item_id)
        if resolved not in self._view["concepts"]:
            raise ModelError("NOT_FOUND")
        return resolved

    def get(self, item_id):
        return deepcopy(self._view["concepts"][self._id(item_id)])

    def details(self, item_id, *, include_connections=True, evidence_limit=None, include_conditional=False):
        """Provide an entry point or concept hub with visible evidence and coverage."""
        if type(include_conditional) is not bool:
            raise ModelError("INVALID_QUERY")
        concept = self.get(item_id)
        repository = concept.get("contributionId")
        if concept["kind"] == "Repository":
            repository = concept["id"]
        module = self._compiled.get("coverageModules", {}).get(concept["id"])
        if module:
            repository = module["repositoryId"]
        coverage = "unknown"
        if repository and self._allowed("coverage", repository) is True:
            coverage = self._compiled.get("coverage", {}).get(repository, "unknown")
        freshness = "unknown"
        if repository and self._freshness is not None and self._allowed("freshness", repository) is True:
            freshness = self._freshness(repository)
            if freshness not in ("current", "stale", "unknown"):
                freshness = "unknown"
        citations = concept.get("evidenceIds", [])
        evidence = [deepcopy(self._view["evidence"][key]) for key in citations[:evidence_limit]]
        report = self.coverage_report(concept["id"])
        reference = None
        if concept["kind"] == "ExternalReference" and self._allowed("reference_state", concept["id"]) is True:
            if target := self._view["resolvedReferences"].get(concept["id"]):
                reference = {"state": "bound", "targetId": target}
            else:
                state = next((item["state"] for item in self._compiled.get("unresolvedReferences", [])
                              if item["referenceId"] == concept["id"]), "unknown")
                reference = {"state": state}
        candidates = ([{"assertionId": key, **deepcopy(self._conditional[key])}
                       for key in self._view["reverse"][concept["id"]] if key in self._conditional]
                      if include_conditional and concept["kind"] == "ExternalReference" else [])
        return {"concept": concept, "coverage": coverage, "freshness": freshness, "evidence": evidence,
                **({"coverageReport": report} if report is not None else {}),
                **({"reference": reference} if reference is not None else {}),
                **({"conditionalCandidates": candidates} if candidates else {}),
                **({"evidenceLimited": len(citations) > evidence_limit} if evidence_limit is not None else {}),
                **({"connections": self.connections(concept["id"], include_conditional=include_conditional)}
                   if include_connections else {})}

    def coverage_report(self, item_id):
        concept = self._view["concepts"][self._id(item_id)]
        module = self._compiled.get("coverageModules", {}).get(concept["id"])
        repository = (module["repositoryId"] if module else concept["id"] if concept["kind"] == "Repository"
                      else concept.get("contributionId"))
        if repository not in self._view["concepts"] or self._allowed("coverage", repository) is not True:
            return None
        report = self._compiled.get("coverageReports", {}).get(repository)
        if report is None:
            return None
        if module:
            metrics = report["modules"][module["sourcePath"]]
            return deepcopy({"schemaVersion": report["schemaVersion"], "state": metrics["totals"]["state"],
                             **metrics, "reasons": metrics["totals"]["reasons"]})
        return deepcopy({key: value for key, value in report.items() if key != "modules"})

    def _pagination(self, records, operation, scope, limit, cursor):
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ModelError("INVALID_BUDGET")
        key = _digest((self.revision, operation, scope, limit, records))

        def token(offset):
            message = f"{key}:{offset}"
            signature = hmac.new(self._cursor_key, message.encode("ascii"), hashlib.sha256).hexdigest()
            return f"{offset}.{signature}"

        offset = 0
        if cursor is not None:
            if not isinstance(cursor, str) or len(cursor) > 90 or "." not in cursor:
                raise ModelError("INVALID_CURSOR")
            start, signature = cursor.split(".", 1)
            if not start.isascii() or not start.isdecimal() or len(start) > 10 or not signature.isascii():
                raise ModelError("INVALID_CURSOR")
            offset = int(start)
            if not hmac.compare_digest(cursor, token(offset)) or offset >= len(records):
                raise ModelError("INVALID_CURSOR")
        end = offset + limit
        return {"items": records[offset:end], "nextCursor": token(end) if end < len(records) else None}

    def discover(self, text="", *, kind=None, limit=20, cursor=None):
        if not isinstance(text, str) or len(text) > 256 or (kind is not None and not isinstance(kind, str)):
            raise ModelError("INVALID_QUERY")
        needle = text.casefold().strip()
        matches = [
            self.get(item_id) for item_id, item in self._view["concepts"].items()
            if (kind is None or item["kind"] == kind)
            and (not needle or needle in item_id.casefold()
                 or needle in str(item.get("name", "")).casefold()
                 or needle in str(item.get("properties", {}).get("path", "")).casefold())
        ]
        return self._pagination(matches, "discover", (needle, kind), limit, cursor)

    def objective_scope(self, root, budget):
        """Follow visible membership and technical ownership from a selected root."""
        _budgets(budget)
        root = self._id(root)
        children = {"CONTAINS", "PARTICIPATES", "USES", "EXPOSES", "HANDLED_BY", "DECLARES_OPERATION"}
        seen, pending = {root}, deque([root])
        work = 0
        while pending:
            for edge_id, adjacent, orientation in self._steps(pending.popleft(), "both"):
                work += 1
                if work > budget.work:
                    return seen, True
                relation = self._view["assertions"][edge_id]["type"]
                if adjacent in seen:
                    continue
                if ((orientation == "outgoing" and relation in children)
                        or (orientation == "incoming" and relation == "RELEVANT_TO")):
                    seen.add(adjacent)
                    pending.append(adjacent)
        return seen, False

    def objective_choices(self, objective, scope, *, limit, cursor, budget):
        terms = _objective_terms(objective)
        entries = []
        for index, (key, item) in enumerate(self._view["concepts"].items()):
            if index >= budget.work:
                break
            properties = item.get("properties", {})
            label = item.get("name") or properties.get("symbol") or properties.get("path") or ""
            text = " ".join(map(str, (label, properties.get("method", ""),
                                      properties.get("path", ""), properties.get("symbol", ""))))
            matches = terms & _objective_terms(text)
            if matches:
                score = (len(matches), item["kind"] in {"APIOperation", "InterfaceOperation", "EntryPoint"})
                entries.append((score, key, {"id": key, "kind": item["kind"], "name": label}))
        ordered = sorted(entries, key=lambda row: (-row[0][0], -row[0][1], row[1]))
        best = ordered[0][0] if ordered else None
        records = [row[2] for row in ordered if row[0] == best]
        page = self._pagination(records, "objective", (objective, scope), limit, cursor)
        return {**page, "ambiguous": len(records) > 1, "truncated": len(self._view["concepts"]) > budget.work}

    def repository_freshness(self, item_id):
        concept = self._view["concepts"][self._id(item_id)]
        module = self._compiled.get("coverageModules", {}).get(item_id)
        repository = (module["repositoryId"] if module else item_id if concept["kind"] == "Repository"
                      else concept.get("contributionId"))
        if self._freshness and repository in self._view["concepts"] and self._allowed("freshness", repository) is True:
            return self._freshness(repository)
        return "unknown"

    def expand(self, item_id, *, expanded=(), limit=20, cursor=None, hierarchy="all", dependency_work=None):
        root = self._id(item_id)
        if not isinstance(expanded, (tuple, list, set)) or len(expanded) > 100:
            raise ModelError("INVALID_BUDGET")
        expanded = sorted({self._id(item) for item in expanded})
        if dependency_work is not None and (type(dependency_work) is not int or not 1 <= dependency_work <= 50000):
            raise ModelError("INVALID_BUDGET")
        view = _project_view(self._compiled, self._view, root, allowed=self._allowed, expanded=expanded,
                             include_engineering=False, hierarchy=hierarchy, dependency_work=dependency_work)
        children = self._pagination(view.pop("children"), "expand", (root, expanded, hierarchy), limit, cursor)
        engineering = self.engineering(root, limit=limit)
        return {**view, "children": children["items"], "nextCursor": children["nextCursor"],
                "engineering": engineering["items"], "engineeringCursor": engineering["nextCursor"]}

    def engineering(self, item_id, *, category=None, limit=20, cursor=None):
        root = self._id(item_id)
        prefixes = {"build": "build.", "configuration": "config.", "dependencies": "dependency.",
                    "delivery": "pipeline."}
        if category is not None and category not in prefixes:
            raise ModelError("INVALID_QUERY")
        records = []
        if self._allowed("engineering", root) is True:
            for repo, items in self._compiled.get("engineering", {}).items():
                if repo not in self._view["concepts"]:
                    continue
                for item in items:
                    scopes = {item.get(key) for key in ("applicationId", "moduleId")} - {None}
                    if (not scopes <= self._view["concepts"].keys() or root not in scopes | {repo}
                            or category is not None and not item["kind"].startswith(prefixes[category])
                            or not all(self._allowed("evidence", key) is True for key in item["evidenceIds"])):
                        continue
                    records.append(deepcopy(item))
        return self._pagination(records, "engineering", (root, category), limit, cursor)

    def _steps(self, item_id, direction, include_conditional=False):
        if direction in {"outgoing", "both"}:
            for assertion_id in self._view["forward"][item_id]:
                if include_conditional and assertion_id in self._hidden_http_calls:
                    continue
                edge = self._view["assertions"][assertion_id]
                if include_conditional and assertion_id in self._conditional:
                    target = self._conditional[assertion_id]["targetId"]
                else:
                    target = self._view["resolvedReferences"].get(edge["to"], edge["to"])
                yield assertion_id, target, "outgoing"
        if direction in {"incoming", "both"}:
            for assertion_id in (*self._view["reverse"][item_id], *self._bound_incoming.get(item_id, [])):
                if include_conditional and (assertion_id in self._conditional or assertion_id in self._hidden_http_calls):
                    continue
                edge = self._view["assertions"][assertion_id]
                yield assertion_id, edge["from"], "incoming"
            if include_conditional:
                for assertion_id in self._conditional_incoming.get(item_id, ()):
                    if assertion_id not in self._hidden_http_calls:
                        yield assertion_id, self._view["assertions"][assertion_id]["from"], "incoming"

    def _edge(self, assertion_id, include_conditional=False):
        edge = deepcopy(self._view["assertions"][assertion_id])
        if include_conditional and assertion_id in self._conditional:
            edge["resolution"] = deepcopy(self._conditional[assertion_id])
        if resolved := self._view["resolvedReferences"].get(edge["to"]):
            edge["resolvedTargetId"] = resolved
            if proof := self._view.get("resolvedEvidence", {}).get(edge["to"]):
                edge["evidenceIds"] = sorted(set(edge.get("evidenceIds", ())) | set(proof))
        return edge

    def _deployment_join(self, prior, next_edge):
        if not prior:
            return True
        edges = self._view["assertions"]
        before, after = edges[prior[-1]], edges[next_edge]
        if {before["type"], after["type"]} != {"CONFIGURED_TARGET", "SELECTS_WORKLOAD"}:
            return True
        return deployment_endpoint(before) == deployment_endpoint(after)

    def connections(self, item_id, *, direction="both", limit=20, cursor=None, exclude=(), include_conditional=False):
        root = self._id(item_id)
        if direction not in ("outgoing", "incoming", "both") or type(include_conditional) is not bool:
            raise ModelError("INVALID_QUERY")
        records = [{"assertion": self._edge(key, include_conditional), "neighborId": adjacent, "direction": orientation}
                   for key, adjacent, orientation in self._steps(root, direction, include_conditional)
                   if self._view["assertions"][key]["type"] not in exclude]
        scope = (root, direction, sorted(exclude)) if exclude else (root, direction)
        if include_conditional:
            scope = (*scope, "conditional")
        return self._pagination(records, "connections", scope, limit, cursor)

    def _path(self, route, steps, orientations, include_conditional):
        row = {"nodeIds": list(route), "assertionIds": list(steps), "directions": list(orientations)}
        if self._angular_resolutions:
            neighbors = set(zip(route, route[1:]))
            resolved = []
            for key, direction in zip(steps, orientations):
                edge = self._view["assertions"][key]
                if binding := self._angular_resolutions.get(edge["to"]):
                    hop = (edge["from"], binding["targetId"])
                    if (hop if direction == "outgoing" else hop[::-1]) in neighbors:
                        resolved.append({"assertionId": key, "direction": direction, **deepcopy(binding)})
            if resolved:
                row["resolvedBindings"] = resolved
        if include_conditional:
            resolutions = [{"assertionId": key, **deepcopy(self._conditional[key])}
                           for key in steps if key in self._conditional]
            if resolutions:
                row["resolutions"] = resolutions
        return row

    def traverse(self, seeds, *, direction="outgoing", edge_types=(), target=None, budget=TraversalBudget(),
                 include_conditional=False):
        """Find shortest actual graph paths and stop at explicit work and output limits."""
        _budgets(budget)
        if (direction not in ("outgoing", "incoming", "both") or type(include_conditional) is not bool
                or not isinstance(seeds, (tuple, list)) or not seeds or len(seeds) > budget.nodes
                or not isinstance(edge_types, (tuple, list, set))
                or any(not isinstance(kind, str) for kind in edge_types)):
            raise ModelError("INVALID_QUERY")
        allowed_types = set(edge_types)
        target = self._id(target) if target is not None else None
        roots = sorted({self._id(seed) for seed in seeds})
        nodes = dict.fromkeys(roots)
        service_routes = set()
        edges = {}
        paths = []
        work = 0
        truncated = False
        pending = deque((root, (root,), (), ()) for root in roots)
        while pending and work < budget.work:
            current, route, steps, orientations = pending.popleft()
            if target == current and len(paths) < budget.paths:
                paths.append(self._path(route, steps, orientations, include_conditional))
            for edge_id, adjacent, orientation in self._steps(current, direction, include_conditional):
                if work >= budget.work:
                    truncated = True
                    break
                work += 1
                edge = self._view["assertions"][edge_id]
                if (allowed_types and edge["type"] not in allowed_types
                        or not self._deployment_join(steps, edge_id)):
                    continue
                if (len(steps) == budget.depth or edge_id not in edges and len(edges) == budget.edges
                        or adjacent not in nodes and len(nodes) == budget.nodes):
                    truncated = True
                    continue
                edges.setdefault(edge_id, self._edge(edge_id, include_conditional))
                unseen = adjacent not in nodes
                nodes.setdefault(adjacent, None)
                if self._view["concepts"][adjacent]["kind"] == "KubernetesService" and adjacent not in route:
                    state = (adjacent, edge["type"], deployment_endpoint(edge))
                    unseen = state not in service_routes
                    service_routes.add(state)
                if unseen:
                    pending.append((adjacent, (*route, adjacent), (*steps, edge_id), (*orientations, orientation)))
        return {"revision": self.revision, "concepts": [self.get(node) for node in nodes],
                "assertions": list(edges.values()), "paths": paths, "truncated": truncated or bool(pending),
                "work": work}

    def paths(self, source, target, *, direction="outgoing", edge_types=(), budget=TraversalBudget(),
              include_conditional=False):
        _budgets(budget)
        root, destination = self._id(source), self._id(target)
        if (direction not in ("outgoing", "incoming", "both") or type(include_conditional) is not bool
                or not isinstance(edge_types, (tuple, list, set))
                or any(not isinstance(kind, str) for kind in edge_types)):
            raise ModelError("INVALID_QUERY")
        edge_types = set(edge_types)
        # For this independently proved reference, preserve the approved binding step
        # when a caller starts or ends a path at the raw reference itself.
        entry = self._angular_resolutions.get(root) if root != destination and direction != "incoming" else None
        exit_binding = self._angular_resolutions.get(destination) if root != destination and direction != "outgoing" else None
        entry_target = entry["targetId"] if entry else root
        exit_target = exit_binding["targetId"] if exit_binding else destination
        binding_count = bool(entry) + bool(exit_binding)
        start_route = (root, entry_target) if entry else (root,)
        queue = deque([(entry_target, start_route, (), ())])
        known_nodes = set(start_route) | ({destination} if exit_binding else set())
        if binding_count > min(budget.depth, budget.edges, budget.work) or len(known_nodes) > budget.nodes:
            return {"revision": self.revision, "paths": [], "work": 0, "truncated": True}
        known_edges = set()
        paths, work, truncated = [], 0, False
        while queue and len(paths) < budget.paths and work < budget.work:
            current, route, steps, orientations = queue.popleft()
            if current == exit_target:
                final_route = (*route, destination) if exit_binding else route
                path = self._path(final_route, steps, orientations, include_conditional)
                if entry or exit_binding:
                    path["resolvedBindings"] = ([{**deepcopy(entry), "direction": "outgoing"}] if entry else []) + (
                        path.get("resolvedBindings", []) + ([{**deepcopy(exit_binding), "direction": "incoming"}]
                                                            if exit_binding else []))
                paths.append(path)
                continue
            for edge_id, adjacent, orientation in self._steps(current, direction, include_conditional):
                if work >= budget.work:
                    truncated = True
                    break
                work += 1
                if (adjacent in route or edge_types and self._view["assertions"][edge_id]["type"] not in edge_types
                        or not self._deployment_join(steps, edge_id)):
                    continue
                if (len(steps) + binding_count >= budget.depth
                        or edge_id not in known_edges and len(known_edges) + binding_count == budget.edges
                        or adjacent not in known_nodes and len(known_nodes) == budget.nodes):
                    truncated = True
                    continue
                known_nodes.add(adjacent)
                known_edges.add(edge_id)
                queue.append((adjacent, (*route, adjacent), (*steps, edge_id), (*orientations, orientation)))
        return {"revision": self.revision, "paths": paths, "work": work, "truncated": truncated or bool(queue)}

    def impact(self, item_id, *, budget=TraversalBudget()):
        return self.traverse([item_id], direction="incoming", budget=budget)
