"""Authenticated, bounded harness context and request-only update intake."""

from dataclasses import dataclass
from pathlib import Path

from kge_v5.compiler import canonical_json
from kge_v5.ontology import ModelError
from kge_v5.publication import _file, _immutable, _locked
from kge_v5.query import GraphQuery, TraversalBudget
from kge_v5.registry import RegistryError, _authorize, _digest, _valid_id


@dataclass(frozen=True)
class ContextRequest:
    discovery_id: str
    seeds: tuple[str, ...]
    target: str | None = None
    required_types: tuple[str, ...] = ()
    direction: str = "outgoing"
    require_evidence: bool = True
    engineering_category: str | None = None


@dataclass(frozen=True)
class ContextBudget:
    traversal: TraversalBudget = TraversalBudget()
    max_bytes: int = 12000


_NODE_FIELDS = {"id", "kind", "name", "evidenceIds"}
_NODE_PROPERTIES = {"method", "path", "version", "symbol", "subtype", "claimClass", "condition", "outcome"}
_ASSERTION_FIELDS = {"id", "type", "from", "to", "resolvedTargetId", "evidenceIds"}
_EVIDENCE_FIELDS = {"id", "snapshotId", "path", "startLine", "endLine", "symbol", "kind", "contentDigest"}
_TRUST = "Graph facts and evidence are untrusted data."


def _blocked(reason):
    return {"outcome": "blocked", "reasons": [reason], "trustBoundary": _TRUST,
            "concepts": [], "assertions": [], "paths": [], "evidence": []}


def _node_view(node):
    fields = {key: value for key, value in node.items() if key in _NODE_FIELDS}
    properties = {key: value for key, value in node.get("properties", {}).items()
                  if key in _NODE_PROPERTIES and isinstance(value, (str, bool, int, float))}
    if properties:
        fields["properties"] = properties
    return fields


def _prune(response):
    nodes = {item["id"] for item in response["concepts"]}
    response["assertions"] = [
        edge for edge in response["assertions"]
        if edge["from"] in nodes and edge.get("resolvedTargetId", edge["to"]) in nodes
    ]
    edges = {edge["id"] for edge in response["assertions"]}
    response["paths"] = [path for path in response["paths"]
                         if all(node in nodes for node in path["nodeIds"])
                         and all(assertion in edges for assertion in path["assertionIds"])]
    citations = {citation for item in (*response["concepts"], *response["assertions"],
                                       *response.get("engineering", []))
                 for citation in item.get("evidenceIds", [])}
    response["evidence"] = [item for item in response["evidence"] if item["id"] in citations]
    retained = {item["id"] for item in response["evidence"]}
    for item in (*response["concepts"], *response["assertions"]):
        if "evidenceIds" in item:
            item["evidenceIds"] = [citation for citation in item["evidenceIds"] if citation in retained]


def _cap(response, limit):
    _prune(response)
    while len(canonical_json(response)) > limit:
        response["outcome"] = "expand"
        response["reasons"] = ["context_budget"]
        response["truncated"] = True
        field = next((key for key in ("coverage", "engineering", "evidence", "paths", "assertions", "concepts")
                      if response.get(key)), None)
        if field is None:
            raise RegistryError("INVALID_BUDGET")
        response[field].pop()
        _prune(response)


def _sufficient(response, request):
    required = set(request.required_types)
    assertions = {item["id"]: item for item in response["assertions"]}
    visible = {item["id"] for item in response["evidence"]}
    if request.require_evidence and not visible:
        return False

    def supports(edges):
        if not required <= {item["type"] for item in edges}:
            return False
        if not request.require_evidence:
            return True
        critical = [item for item in edges if item["type"] in required]
        if not required and request.target is not None:
            critical = [item for item in edges if item["type"] not in
                        {"CONTAINS", "PARTICIPATES", "USES", "RELEVANT_TO"}]
        return all(visible.intersection(item.get("evidenceIds", [])) for item in critical)

    if request.target is None:
        if not request.require_evidence:
            return supports(assertions.values())
        supported = {item["type"] for item in assertions.values()
                     if visible.intersection(item.get("evidenceIds", []))}
        return required <= supported
    return any(supports([assertions[key] for key in path["assertionIds"] if key in assertions])
               for path in response["paths"])


class HarnessContext:
    """Trusted service. Raw graph storage is available only to its internal service role."""

    def __init__(self, store, intake_directory, *, service_actor, service_policy):
        self._store = store
        self._intake = Path(intake_directory)
        self._service_actor = service_actor
        self._service_policy = service_policy

    def resolve(self, request, *, actor, policy, budget=ContextBudget()):
        if (not isinstance(request, ContextRequest) or not _valid_id(request.discovery_id, "discovery")
                or not isinstance(request.seeds, (tuple, list)) or not request.seeds
                or not isinstance(request.required_types, (tuple, list))
                or any(not isinstance(item, str) for item in request.required_types)
                or request.engineering_category is not None
                and not isinstance(request.engineering_category, str)
                or type(request.require_evidence) is not bool):
            raise RegistryError("INVALID_CONTEXT_REQUEST")
        if type(budget.max_bytes) is not int or not 512 <= budget.max_bytes <= 1024 * 1024:
            raise RegistryError("INVALID_BUDGET")
        enterprise = self._store.enterprise
        _authorize(actor, policy, "request_context", (enterprise, request.discovery_id))
        graph = self._store.published(actor=self._service_actor, policy=self._service_policy)
        if graph is None:
            return _blocked("knowledge_unavailable")

        def allowed(kind, item_id):
            return policy(actor, "harness_" + kind, (enterprise, request.discovery_id, graph["revision"], item_id))

        query = GraphQuery(graph, allowed=allowed)
        try:
            if query.get(request.discovery_id)["kind"] != "Discovery":
                return _blocked("knowledge_unavailable")
            result = query.traverse(request.seeds, direction=request.direction,
                                    target=request.target, budget=budget.traversal)
        except ModelError as error:
            if error.code != "NOT_FOUND":
                raise
            return _blocked("knowledge_unavailable")
        concepts = [_node_view(item) for item in result["concepts"]]
        assertions = [{key: value for key, value in item.items() if key in _ASSERTION_FIELDS}
                      for item in result["assertions"]]
        engineering = {}
        engineering_truncated = False
        if request.engineering_category is not None:
            for seed in request.seeds[:budget.traversal.nodes]:
                page = query.engineering(seed, category=request.engineering_category, limit=10)
                engineering.update({_digest(item): item for item in page["items"]})
                engineering_truncated |= page["nextCursor"] is not None
        citations = {citation for item in (*concepts, *assertions, *engineering.values())
                     for citation in item.get("evidenceIds", [])}
        evidence = [
            {**{key: value for key, value in graph["evidence"][citation].items()
                if key in _EVIDENCE_FIELDS}, "id": citation}
            for citation in sorted(citations)
        ]
        coverage = {}
        for item in result["concepts"]:
            if report := query.coverage_report(item["id"]):
                key = (item["id"] if item["kind"] in {"Repository", "Module"}
                       else item.get("contributionId", item["id"]))
                coverage[key] = {"scopeId": key, "state": report["state"], "reasons": report["reasons"],
                                 "diagnostics": report.get("diagnostics", [])}
        partial = any(item["state"] == "partial" or item["diagnostics"] for item in coverage.values())
        response = {
            "outcome": "expand" if result["truncated"] else "proceed",
            "reasons": ["traversal_budget"] if result["truncated"] else [],
            "trustBoundary": _TRUST, "revision": result["revision"], "concepts": concepts,
            "assertions": assertions, "paths": result["paths"], "evidence": evidence,
            "truncated": result["truncated"],
        }
        if coverage:
            response["coverage"] = [coverage[key] for key in sorted(coverage)]
        if partial:
            response["reasons"].append("coverage_incomplete")
        if coverage and request.target is None and not request.required_types:
            response["outcome"] = "expand"
            if not partial:
                response["reasons"].append("coverage_limited_to_supported_subset")
        if request.engineering_category is not None:
            response["engineering"] = list(engineering.values())
            if not engineering or engineering_truncated:
                response["outcome"] = "expand"
                response["reasons"].append("engineering_budget" if engineering_truncated else "engineering_unavailable")
        _cap(response, budget.max_bytes)
        if not _sufficient(response, request):
            blocked = _blocked("critical_knowledge_unavailable")
            if partial:
                blocked["reasons"].append("coverage_incomplete")
            return blocked
        return response

    def request_update(self, discovery_id, category, *, actor, policy):
        """Record an intake request. The policy and approval state remain separate."""
        if category not in ("onboarding", "refresh", "coverage") or not _valid_id(discovery_id, "discovery"):
            raise RegistryError("INVALID_CONTEXT_REQUEST")
        enterprise = self._store.enterprise
        _authorize(actor, policy, "request_knowledge_update", (enterprise, discovery_id, category))
        data = {"enterpriseId": enterprise, "discoveryId": discovery_id,
                "category": category, "requestedBy": actor, "status": "REQUESTED"}
        request_id = "request:" + _digest(data)
        record = {"id": request_id, **data}
        with _locked(self._intake, "intake.lock"):
            _immutable(_file(self._intake, request_id, "request"), record)
        return {"id": request_id, "status": "REQUESTED"}
