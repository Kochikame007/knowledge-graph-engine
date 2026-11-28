"""Observation equivalence before evidence and canonical identity assignment."""

from kge_v5.registry import _digest


def _observation_identity(fact):
    if fact["kind"] in {"api.operation", "api.reference"}:
        fields = ("method", "path", "version", "serviceKey")
    elif "name" in fact:
        fields = ("name", "profile", "scope")
    else:
        return _digest(fact)
    return _digest([fact["kind"], *(fact.get(field) for field in fields)])


def conflicts(candidates):
    """Withhold disagreements between distinct producers of the same observation."""
    meanings = {}
    for key, candidate in candidates.items():
        observation = {name: value for name, value in candidate.items() if name != "adapters"}
        meanings.setdefault(_observation_identity(observation), []).append(key)
    return [group for group in meanings.values() if len(group) > 1
            and len({adapter for key in group for adapter in candidates[key]["adapters"]}) > 1]
