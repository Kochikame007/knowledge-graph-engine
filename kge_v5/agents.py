"""Candidate-only contracts for host-provided V5 agent adapters."""

from dataclasses import dataclass
import json
from typing import Callable

from kge_v5.evidence import EvidenceRegistry, Locator
from kge_v5.registry import COLLECTIONS, RegistryError, _authorize, _digest, setup


@dataclass(frozen=True)
class RoleAdapter:
    identity: str
    destination: str
    run: Callable


@dataclass(frozen=True)
class RoleBudget:
    max_documents: int = 12
    max_input_bytes: int = 64 * 1024
    max_output_bytes: int = 32 * 1024
    max_candidates: int = 64


KINDS = {
    "api.operation", "api.reference", "call.observed", "condition.observed",
    "fallback.observed", "test.declared", "test.executed", "configuration.binding",
}
_VERDICTS = {"supported", "contradicted", "insufficient"}


def _check_size(data, limit):
    try:
        payload = json.dumps(data, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError, RecursionError):
        raise RegistryError("INVALID_AGENT_OUTPUT") from None
    if len(payload) > limit:
        raise RegistryError("BUDGET_EXCEEDED")


def _budget(value):
    limits = (value.max_documents, value.max_input_bytes, value.max_output_bytes, value.max_candidates)
    if any(type(limit) is not int or not 1 <= limit <= 1024 * 1024 for limit in limits):
        raise RegistryError("INVALID_BUDGET")


def _source_documents(reader, evidence, adapter, budget):
    if len(evidence) > budget.max_documents:
        raise RegistryError("BUDGET_EXCEEDED")
    documents = []
    for record in evidence.values():
        locator = Locator(record["path"], record["startLine"], record["endLine"])
        documents.append({"evidenceId": record["id"], **reader.for_model(locator, adapter.destination)})
        _check_size(documents, budget.max_input_bytes)
    return documents


def _validated_candidates(result, repository_id, evidence, budget):
    _check_size(result, budget.max_output_bytes)
    if not isinstance(result, list) or len(result) > budget.max_candidates:
        raise RegistryError("INVALID_AGENT_OUTPUT")
    candidates = {}
    for candidate in result:
        allowed = {"kind", "repositoryId", "fact", "evidenceIds"}
        if not isinstance(candidate, dict) or set(candidate) != allowed:
            raise RegistryError("INVALID_AGENT_OUTPUT")
        if candidate["repositoryId"] != repository_id:
            raise RegistryError("INVALID_SCOPE")
        kind, fact, citations = candidate["kind"], candidate["fact"], candidate["evidenceIds"]
        if (not isinstance(kind, str) or kind not in KINDS or not isinstance(fact, dict)
                or not isinstance(citations, list) or not citations
                or any(not isinstance(item, str) or item not in evidence for item in citations)):
            raise RegistryError("INVALID_AGENT_OUTPUT")
        record = {**candidate, "evidenceIds": sorted(set(citations))}
        candidates["candidate:" + _digest(record)] = record
    return [{"id": item_id, **record} for item_id, record in sorted(candidates.items())]


def run_roles(reader, locators, generator, verifier, *, actor, policy, capability_gaps=(),
              budget=RoleBudget()):
    """Run distinct candidate generation and source-based verification invocations."""
    _budget(budget)
    if generator is verifier or generator.identity == verifier.identity:
        raise RegistryError("INDEPENDENT_VERIFICATION_REQUIRED")
    scope = reader._scope
    job_scope = (scope.enterprise, scope.repository_id, scope.commit)
    _authorize(actor, policy, "generate_candidates", job_scope)
    _authorize(actor, policy, "verify_candidates", job_scope)
    records = EvidenceRegistry()
    evidence = {}
    for index, locator in enumerate(locators):
        if index >= budget.max_documents:
            raise RegistryError("BUDGET_EXCEEDED")
        record = records.record(reader, locator)
        evidence[record["id"]] = record
    generate_request = {
        "role": "generation",
        "repositoryId": scope.repository_id,
        "capabilityGaps": list(capability_gaps),
        "source": _source_documents(reader, evidence, generator, budget),
    }
    _check_size(generate_request, budget.max_input_bytes)
    candidates = _validated_candidates(
        generator.run(generate_request), scope.repository_id, evidence, budget,
    )

    verification = []
    for candidate in candidates:
        # Source inspection proves declaration, not successful test execution.
        if candidate["kind"] == "test.executed":
            verification.append({
                "candidateId": candidate["id"], "outcome": "insufficient",
                "reason": "EXECUTION_EVIDENCE_REQUIRED",
            })
            continue
        cited = {item_id: evidence[item_id] for item_id in candidate["evidenceIds"]}
        verify_request = {
            "role": "verification",
            "candidate": candidate,
            "source": _source_documents(reader, cited, verifier, budget),
        }
        _check_size(verify_request, budget.max_input_bytes)
        response = verifier.run(verify_request)
        _check_size(response, budget.max_output_bytes)
        if (not isinstance(response, dict) or set(response) != {"outcome"}
                or not isinstance(response["outcome"], str) or response["outcome"] not in _VERDICTS):
            raise RegistryError("INVALID_AGENT_OUTPUT")
        verification.append({"candidateId": candidate["id"], "outcome": response["outcome"]})
    return {
        "repositoryId": scope.repository_id, "snapshotId": reader.snapshot_id,
        "candidates": candidates, "evidence": evidence, "verification": verification,
    }


def propose_context(workspace, request, adapter=None, *, actor, policy, approved_context_egress=None,
                    budget=RoleBudget()):
    """Run the optional context adapter or use the deterministic onboarding form."""
    if adapter is None:
        return setup(workspace, request, actor=actor, policy=policy)
    _budget(budget)
    if not isinstance(request, dict) or not isinstance(request.get("enterpriseId"), str):
        raise RegistryError("NEEDS_INPUT", ("enterpriseId",))
    _authorize(actor, policy, "propose_registry", request["enterpriseId"])
    if approved_context_egress is None:
        raise RegistryError("ACCESS_DENIED")
    _authorize(actor, approved_context_egress, "context_egress",
               (request["enterpriseId"], adapter.destination))
    allowed = {"enterpriseId", "schemaVersion", *COLLECTIONS}
    form = {key: value for key, value in request.items() if key in allowed}
    _check_size(form, budget.max_input_bytes)
    response = adapter.run({"role": "enterprise-context", "form": form})
    _check_size(response, budget.max_output_bytes)
    if (not isinstance(response, dict) or response.keys() - allowed
            or response.get("enterpriseId") != request["enterpriseId"]):
        raise RegistryError("INVALID_AGENT_OUTPUT")
    return setup(workspace, response, actor=actor, policy=policy)
