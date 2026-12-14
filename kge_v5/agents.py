"""Candidate-only contracts for host-provided V5 agent adapters."""

from dataclasses import dataclass
from copy import deepcopy
import json
from pathlib import PurePosixPath
import re
from typing import Callable
from uuid import uuid4

from kge_v5.sources.evidence import EvidenceRegistry, Locator, redact, reject_sensitive_intake
from kge_v5.acquisition.observations import ObservationBatch, producer
from kge_v5.sources.registry import COLLECTIONS, RegistryError, _authorize, _digest, setup
from kge_v5.proof.verification import candidate_digest, evidence_digest


@dataclass(frozen=True)
class RoleAdapter:
    identity: str
    destination: str
    run: Callable
    version: str = "1"
    adaptive_only: bool = False
    diagnostics_only: bool = False
    run_until: Callable | None = None
    fixture_only: bool = False
    adaptive_model_calls: int | None = None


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
        documents.append({"evidenceId": record["id"], "startLine": record["startLine"] or 1,
                          **reader.for_model(locator, adapter.destination)})
        _check_size(documents, budget.max_input_bytes)
    return documents


def _validated_candidates(result, repository_id, evidence, budget, protected_values):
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
        def contains_sensitive_value(value):
            if isinstance(value, str):
                return redact(value, protected_values) != value
            if isinstance(value, list):
                return any(contains_sensitive_value(item) for item in value)
            if isinstance(value, dict):
                return any(contains_sensitive_value(key) or contains_sensitive_value(item)
                           for key, item in value.items())
            return False

        if contains_sensitive_value(fact):
            raise RegistryError("INVALID_AGENT_OUTPUT")
        record = {**deepcopy(candidate), "evidenceIds": sorted(set(citations))}
        candidates["candidate:" + candidate_digest(record)] = record
    return [{"id": item_id, **record} for item_id, record in sorted(candidates.items())]


def _observations(response, documents, budget, protected_values):
    _check_size(response, budget.max_output_bytes)
    if (not isinstance(response, dict) or set(response) != {"observations"}
            or not isinstance(response["observations"], list) or len(response["observations"]) > budget.max_candidates):
        raise RegistryError("INVALID_AGENT_OUTPUT")
    documents = {item["evidenceId"]: item for item in documents}
    observations = {}
    for item in response["observations"]:
        if (not isinstance(item, dict) or set(item) != {"kind", "fact", "witnesses", "reason"}
                or not isinstance(item["kind"], str) or item["kind"] not in KINDS
                or not isinstance(item["fact"], dict) or not isinstance(item["reason"], str)
                or not item["reason"].strip() or len(item["reason"]) > 256
                or not isinstance(item["witnesses"], list) or not item["witnesses"]):
            raise RegistryError("INVALID_AGENT_OUTPUT")
        witnesses = []
        for witness in item["witnesses"]:
            if not isinstance(witness, dict) or set(witness) != {"evidenceId", "startLine", "endLine", "quote"}:
                raise RegistryError("INVALID_AGENT_OUTPUT")
            key, start, end, quote = (witness[field] for field in ("evidenceId", "startLine", "endLine", "quote"))
            source = documents.get(key) if isinstance(key, str) else None
            if source is None or type(start) is not int or type(end) is not int or not isinstance(quote, str):
                raise RegistryError("INVALID_AGENT_OUTPUT")
            lines = source["text"].splitlines()
            offset = source["startLine"]
            if not offset <= start <= end < offset + len(lines) or not quote.strip() or (
                    quote != "\n".join(lines[start - offset:end - offset + 1])):
                continue
            witnesses.append({"evidenceId": key, "startLine": start, "endLine": end,
                              "quoteDigest": _digest(quote), "quote": quote})
        if witnesses and len(witnesses) == len(item["witnesses"]):
            key = _digest((item["kind"], item["fact"], sorted({w["evidenceId"] for w in witnesses})))
            observations[key] = (witnesses, redact(item["reason"], protected_values)[:256])
    return observations


def _source_facts(path, text):
    from kge_v5.acquisition.mechanism_catalog import MECHANISMS
    from kge_v5.acquisition.mechanisms import PartialInspection

    for adapter in MECHANISMS.declarations_for(path, executable=True):
        try:
            yield from adapter.parse(path, text)
        except PartialInspection as error:
            yield from error.facts
        except (ValueError, SyntaxError):
            continue


def _route_witness(witness, documents, evidence, kind, fact, keys):
    key = witness["evidenceId"]
    document = documents[key]
    path = PurePosixPath(evidence[key]["path"])
    lines = document["text"].splitlines()
    start, end = (witness[field] - document["startLine"] for field in ("startLine", "endLine"))

    def matches(text):
        return any(item["kind"] == kind and all(item.get(field) == fact[field] for field in keys)
                   for item in _source_facts(path, text))

    return matches(document["text"]) and not matches("\n".join(lines[:start] + [""] * (end - start + 1)
                                                                  + lines[end + 1:]))


def _call_evidence(fact, witnesses, documents, evidence):
    keys = ("handler", "serviceKey", "method", "path", "callSite")
    if set(fact) - {*keys, "condition", "version"} or fact.get("version") or any(
            not isinstance(fact.get(key), str) or not fact[key] for key in keys):
        return []
    handler, separator, callee = fact["callSite"].partition(":")
    if not separator or handler != fact["handler"] or not callee.isidentifier():
        return []
    call = re.compile(r"\.\s*" + re.escape(callee) + r"\s*\(")
    reference = {"symbol": callee, **{key: fact[key] for key in ("serviceKey", "method", "path")}}
    declarations = set()
    caller = set()
    for witness in witnesses:
        quote = witness["quote"]
        if (fact["handler"] in quote and call.search(quote)
                and ("condition" not in fact or isinstance(fact["condition"], str) and fact["condition"] in quote)):
            caller.add(witness["evidenceId"])
        elif (fact["path"] in quote and callee in quote
              and _route_witness(witness, documents, evidence, "api.reference", reference, reference)):
            declarations.add(witness["evidenceId"])
        else:
            return []
    return sorted(caller) if caller and declarations else []


def _supports(candidate, witnesses, documents, evidence):
    kind, fact = candidate["kind"], candidate["fact"]
    if kind in {"api.operation", "api.reference"}:
        field = "handler" if kind == "api.operation" else "symbol"
        keys = ("method", "path", field) if kind == "api.operation" else ("method", "path", field, "serviceKey")
        if set(fact) - {*keys, "version"} or fact.get("version") or any(
                not isinstance(fact.get(key), str) or not fact[key] for key in keys):
            return False
        return all(fact[field] in witness["quote"] and fact["path"] in witness["quote"]
                   and _route_witness(witness, documents, evidence, kind, fact, keys) for witness in witnesses)
    fields = {
        "fallback.observed": ("handler", "fallback"),
        "condition.observed": ("handler", "outcome"),
        "test.declared": ("symbol",),
        "configuration.binding": ("name",),
    }
    keys = fields.get(kind, ())
    return bool(keys) and all(isinstance(fact.get(key), str) and fact[key].strip()
                              and any(fact[key] in witness["quote"] for witness in witnesses) for key in keys)


def validate_roles(reader, generator, verifier, policy_version):
    validate_role_declarations(generator, verifier, policy_version, reader._protected_values)


def validate_role_declarations(generator, verifier, policy_version, protected_values):
    if generator.run is verifier.run or generator.identity == verifier.identity:
        raise RegistryError("INDEPENDENT_VERIFICATION_REQUIRED")
    for label in (generator.identity, generator.version, verifier.identity, verifier.version, policy_version):
        if not isinstance(label, str) or not label.strip() or len(label) > 128 or redact(label, protected_values) != label:
            raise RegistryError("INVALID_AGENT_OUTPUT")


def run_roles(reader, locators, generator, verifier, *, actor, policy, capability_gaps=(),
              budget=RoleBudget(), ledger=None, policy_version="1", invoke=None):
    """Run distinct candidate generation and source-based verification invocations."""
    _budget(budget)
    validate_roles(reader, generator, verifier, policy_version)
    scope = reader._scope
    if ledger is not None and ledger.enterprise != scope.enterprise:
        raise RegistryError("INVALID_SCOPE")
    job_scope = (scope.enterprise, scope.repository_id, scope.commit)
    _authorize(actor, policy, "generate_candidates", job_scope)
    _authorize(actor, policy, "verify_candidates", job_scope)
    if invoke is None:
        def invoke(adapter, request):
            return adapter.run(request)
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
        invoke(generator, generate_request), scope.repository_id, evidence, budget, reader._protected_values,
    )
    acquisition = ObservationBatch(scope, reader.snapshot_id, reader._protected_values)
    capture = producer("evidence-registry", "1", "SOURCE_CAPTURE")
    fragments = {}
    for candidate in candidates:
        for key in candidate["evidenceIds"]:
            if key not in fragments:
                fragments[key] = acquisition.add({"kind": "source.fragment", "subject": "cited-fragment",
                                                  "attributes": {}, "evidenceIds": [key]}, evidence, [capture])
        acquisition.link(candidate["id"], (fragments[key] for key in candidate["evidenceIds"]),
                         candidate["evidenceIds"], origin="MODEL_ASSISTED")

    verifiable = any(candidate["kind"] != "test.executed" for candidate in candidates)
    documents = _source_documents(reader, evidence, verifier, budget) if verifiable else []
    source_request = {"role": "verification", "repositoryId": scope.repository_id, "source": documents}
    _check_size(source_request, budget.max_input_bytes)
    observations = (_observations(invoke(verifier, source_request), documents, budget, reader._protected_values)
                    if verifiable else {})
    by_id = {item["evidenceId"]: item for item in documents}
    verification = []
    for candidate in candidates:
        digest = candidate_digest(candidate)
        key = _digest((candidate["kind"], candidate["fact"], candidate["evidenceIds"]))
        witnesses, reason = observations.get(key, ([], "NO_SUPPORTING_OBSERVATION"))
        caller = []
        if candidate["kind"] == "test.executed":
            witnesses, reason = [], "EXECUTION_EVIDENCE_REQUIRED"
        elif witnesses and candidate["kind"] == "call.observed":
            caller = _call_evidence(candidate["fact"], witnesses, by_id, evidence)
            if not caller:
                witnesses, reason = [], "SOURCE_CHECK_INSUFFICIENT"
        elif witnesses and not _supports(candidate, witnesses, by_id, evidence):
            witnesses, reason = [], "SOURCE_CHECK_INSUFFICIENT"
        verification.append({
            "candidateId": candidate["id"], "candidateDigest": digest,
            "evidenceSetDigest": evidence_digest(candidate, evidence, scope.repository_id, reader.snapshot_id),
            "outcome": "supported" if witnesses else "insufficient", "reason": reason,
            "witnesses": [{key: value for key, value in witness.items() if key != "quote"} for witness in witnesses],
            **({"callerEvidenceIds": caller} if caller else {}),
        })
    reviewed = {
        "repositoryId": scope.repository_id, "snapshotId": reader.snapshot_id,
        "candidates": candidates, "evidence": evidence, "verification": verification,
        "acquisitionObservations": acquisition.export(),
    }
    if ledger is not None:
        reviewed["receiptId"] = ledger._record("review", {
            "executionId": uuid4().hex, "reviewDigest": _digest(reviewed),
            "repositoryId": scope.repository_id, "snapshotId": reader.snapshot_id,
            "commit": scope.commit, "registryRevision": scope.registry_revision,
            "actor": actor, "policyVersion": policy_version,
            "generatorIdentity": generator.identity, "generatorVersion": generator.version,
            "verifierIdentity": verifier.identity, "verifierVersion": verifier.version,
            "results": verification,
        })
    return reviewed


def propose_context(workspace, request, adapter=None, *, actor, policy, approved_context_egress=None,
                    budget=RoleBudget(), protected_values=()):
    """Run the optional context adapter or use the deterministic onboarding form."""
    reject_sensitive_intake(request, protected_values)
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
    reject_sensitive_intake(response, protected_values)
    if (not isinstance(response, dict) or response.keys() - allowed
            or response.get("enterpriseId") != request["enterpriseId"]):
        raise RegistryError("INVALID_AGENT_OUTPUT")
    return setup(workspace, response, actor=actor, policy=policy)
