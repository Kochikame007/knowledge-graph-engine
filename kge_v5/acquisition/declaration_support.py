"""Shared helpers for trusted declaration parsers."""

import re

from kge_v5.sources.registry import _digest


def _json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


_SENSITIVE_NAME = re.compile(r"password|passwd|secret|token|api[-_.]?key|credential", re.IGNORECASE)
_SECRET_REFERENCE = re.compile(r"\$\{\{\s*secrets\.[^}]+\}\}")


def _safe_definition(value):
    return _SECRET_REFERENCE.sub("[SECRET_REFERENCE]", value)


def _unambiguous_routes(facts):
    groups = {}
    for fact in facts:
        group = groups.setdefault((fact["method"], fact["path"]), {})
        group[_digest(fact)] = fact
    return ([next(iter(group.values())) for group in groups.values() if len(group) == 1],
            sum(len(group) > 1 for group in groups.values()))
