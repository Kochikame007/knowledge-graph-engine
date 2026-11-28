"""Bounded repository correlation over authorized declaration observations."""

from collections import Counter
from copy import deepcopy

from kge_v5.mechanisms import CorrelationResult, CoverageGap
from kge_v5.registry import RegistryError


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


def correlate(registration, candidates, evidence, coverage):
    """Run each declared mechanism once and account for unpublished observations."""
    declarations = [((None, index), fact) for index, fact in enumerate(candidates)]
    outputs, succeeded, processed, outcomes = {}, set(), set(), []
    budget = registration.correlation_budget
    remaining = {"runs": budget.runs, "units": budget.units}
    coverage_by_source = {(row.get("adapter"), row["path"]): row for row in coverage if row.get("adapter")}
    for mechanism in registration.correlators:
        visible = declarations + [entry for dep in mechanism.requires for entry in outputs.get(dep, ())]
        inputs = [fact for _, fact in visible]
        eligible = {index for index, fact in enumerate(inputs) if mechanism.consumes_kind(fact["kind"])}
        state, result = _run(mechanism, inputs, eligible, evidence, coverage_by_source, succeeded, remaining)
        if result is not None:
            if result.candidates:
                succeeded.add(mechanism.id)
            processed.update(visible[index][0] for index in result.processed)
            outputs[mechanism.id] = [((mechanism.id, index), fact) for index, fact in enumerate(result.candidates)]
            for gap in result.gaps:
                row = coverage_by_source[(gap.adapter_id, gap.path)]
                row.update(state="PARTIAL", reason=gap.reason)
                row["unresolved"] += gap.unresolved
        resolved = len(result.processed) if result else 0
        outcomes.append({"id": mechanism.id, "status": state, "eligible": len(eligible),
                         "processed": resolved, "unresolved": len(eligible) - resolved})
    all_observations = declarations + [entry for entries in outputs.values() for entry in entries]
    positive, unresolved = [], Counter()
    for key, fact in all_observations:
        if not registration.intermediate(fact["kind"]):
            positive.append(fact)
        elif key not in processed:
            unresolved[fact["kind"]] += 1
    report = {"outcomes": outcomes, "unresolvedObservations": dict(sorted(unresolved.items())),
              "budget": {"runs": budget.runs, "units": budget.units,
                         "runsUsed": budget.runs - remaining["runs"], "unitsUsed": budget.units - remaining["units"]}}
    return positive, report
