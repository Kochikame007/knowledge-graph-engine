"""Bounded repository correlation over authorized declaration observations."""

from collections import Counter
from copy import deepcopy

from kge_v5.acquisition.mechanisms import CorrelationResult, CoverageGap
from kge_v5.acquisition.observations import producer, source_observation
from kge_v5.sources.registry import RegistryError, _digest


def _validate(result, mechanism, eligible, evidence, coverage_by_source):
    if (any(type(index) is not int or index not in eligible for index in result.processed)
            or len(set(result.processed)) != len(result.processed)):
        raise RegistryError("INVALID_CORRELATION")
    for fact in result.candidates:
        if (not isinstance(fact, dict) or not isinstance(fact.get("kind"), str)
                or mechanism.produces and fact["kind"] not in mechanism.produces):
            raise RegistryError("INVALID_CORRELATION")
        if (not fact.get("evidenceIds") or any(
                not isinstance(citations, (list, tuple))
                or any(not isinstance(key, str) or key not in evidence for key in citations)
                for field, citations in fact.items() if field == "evidenceIds" or field.endswith("EvidenceIds"))):
            raise RegistryError("INVALID_CORRELATION_EVIDENCE")
    for gap in result.gaps:
        if (not isinstance(gap, CoverageGap) or type(gap.unresolved) is not int or gap.unresolved < 1
                or not all(isinstance(value, str) and value for value in (gap.adapter_id, gap.path, gap.reason))):
            raise RegistryError("INVALID_CORRELATION")
        row = coverage_by_source.get((gap.adapter_id, gap.path))
        if row is None or row["state"] not in {"INSPECTED", "PARTIAL"}:
            raise RegistryError("INVALID_CORRELATION")


def _run(mechanism, inputs, eligible, evidence, coverage_by_source, succeeded, remaining):
    if not mechanism.available:
        return "UNAVAILABLE", None
    if not succeeded.issuperset(mechanism.requires) or not set(mechanism.inputs) <= {fact["kind"] for fact in inputs}:
        return "MISSING_PREREQUISITE", None
    if (mechanism.consumes or mechanism.consumes_prefixes) and not eligible:
        return "NOT_APPLICABLE", None
    if not remaining["runs"] or len(inputs) > remaining["units"]:
        return "DEFERRED_BUDGET", None
    remaining["runs"] -= 1
    remaining["units"] -= len(inputs)
    try:
        result = mechanism.correlate(deepcopy(inputs), deepcopy(evidence))
    except RegistryError:
        raise
    except Exception:
        # Host callbacks are trusted code, but their exception text is not safe output.
        return "FAILED", None
    if (not isinstance(result, CorrelationResult) or not isinstance(result.candidates, tuple)
            or not isinstance(result.gaps, tuple) or not isinstance(result.processed, tuple)):
        raise RegistryError("INVALID_CORRELATION")
    cost = len(result.candidates) + len(result.gaps) + len(result.processed)
    if cost > remaining["units"]:
        return "DEFERRED_BUDGET", None
    _validate(result, mechanism, eligible, evidence, coverage_by_source)
    remaining["units"] -= cost
    return ("PARTIAL" if result.gaps or len(result.processed) < len(eligible) else "EXECUTED"), result


def correlate(registration, candidates, evidence, coverage, observations, references, operational_evidence):
    """Run each declared mechanism once and account for unpublished observations."""
    declarations = [((None, index), fact) for index, fact in enumerate(candidates)]
    outputs, succeeded, processed, outcomes = {}, set(), set(), []
    pending = {}
    available_evidence = {**operational_evidence, **evidence}
    budget = registration.correlation_budget
    remaining = {"runs": budget.runs, "units": budget.units}
    coverage_by_source = {(row.get("adapter"), row["path"]): row for row in coverage if row.get("adapter")}
    for mechanism in registration.correlators:
        visible = declarations + [entry for dep in mechanism.requires for entry in outputs.get(dep, ())]
        seen = set()
        visible = [entry for entry in visible if _distinct(entry[1], references, seen)]
        inputs = [fact for _, fact in visible]
        eligible = {index for index, fact in enumerate(inputs) if mechanism.consumes_kind(fact["kind"])}
        deferred = observations.deferred_for(mechanism)
        if deferred:
            state, result = "DEFERRED_BUDGET", None
        else:
            state, result = _run(mechanism, inputs, eligible, available_evidence, coverage_by_source, succeeded, remaining)
        gap = {"reason": state, "mechanismId": mechanism.id}
        if state == "MISSING_PREREQUISITE":
            gap.update(missingKinds=sorted(set(mechanism.inputs) - {item["kind"] for item in inputs})[:16],
                       missingMechanisms=sorted(set(mechanism.requires) - succeeded)[:16])
        for index in eligible - set(result.processed if result else ()):
            key, fact = visible[index]
            if id(fact) in references:
                rows = pending.setdefault(key, [])
                if len(rows) <= 8:
                    rows.append(gap)
        if result is not None:
            processed.update(visible[index][0] for index in result.processed)
            supports = [references.get(id(inputs[index])) for index in result.processed]
            consumed_neutral = any(source_observation(inputs[index]) for index in result.processed)
            normalized = []
            for fact in result.candidates:
                typed = source_observation(fact)
                if not typed and (consumed_neutral or any(
                        citation not in evidence for field, citations in fact.items()
                        if field == "evidenceIds" or field.endswith("EvidenceIds") for citation in citations)):
                    raise RegistryError("UNSUPPORTED_OBSERVATION_INTERPRETATION")
                if typed or registration.intermediate(fact["kind"]):
                    origin = producer(mechanism.id, mechanism.version, "CORRELATION")
                    identity = observations.add(fact, available_evidence, [origin], legacy=not typed)
                    if typed:
                        if not identity:
                            continue
                        fact = observations.for_correlation(identity)
                        if fact is None:
                            raise RegistryError("CONFLICTING_OBSERVATION")
                    if identity:
                        references[id(fact)] = identity
                else:
                    observations.link(_digest(fact), supports, fact["evidenceIds"], origin="CORRELATION")
                normalized.append(fact)
            if normalized:
                succeeded.add(mechanism.id)
            outputs[mechanism.id] = [((mechanism.id, index), fact) for index, fact in enumerate(normalized)]
            for gap in result.gaps:
                row = coverage_by_source[(gap.adapter_id, gap.path)]
                row.update(state="PARTIAL", reason=gap.reason)
                row["unresolved"] += gap.unresolved
        resolved = len(result.processed) if result else 0
        outcomes.append({"id": mechanism.id, "status": state, "eligible": len(eligible),
                         "processed": resolved, "unresolved": len(eligible) - resolved,
                         **({"deferredBeforeCorrelation": deferred}
                            if any(source_observation(inputs[index]) for index in eligible) or deferred else {})})
    all_observations = declarations + [entry for entries in outputs.values() for entry in entries]
    processed_ids = {references.get(id(fact)) for key, fact in all_observations if key in processed}
    positive, unresolved = [], Counter()
    for key, fact in all_observations:
        typed = source_observation(fact)
        identity = references.get(id(fact))
        intermediate = registration.intermediate(fact["kind"])
        if not typed and not intermediate:
            positive.append(fact)
            if key[0] is None:
                observations.link(_digest(fact), [identity], fact["evidenceIds"], origin="DECLARATION")
        elif key not in processed and (intermediate or fact["kind"] == "source.unresolved"):
            if typed and identity in processed_ids:
                continue
            unresolved[fact["kind"]] += 1
            for gap in pending.get(key, [{"reason": "NO_APPLICABLE_CORRELATOR"}]):
                observations.unresolved(identity, **gap)
    report = {"outcomes": outcomes, "unresolvedObservations": dict(sorted(unresolved.items())),
              "budget": {"runs": budget.runs, "units": budget.units,
                         "runsUsed": budget.runs - remaining["runs"], "unitsUsed": budget.units - remaining["units"]}}
    return positive, report


def _distinct(fact, references, seen):
    if not source_observation(fact):
        return True
    identity = references[id(fact)]
    if identity in seen:
        return False
    seen.add(identity)
    return True
