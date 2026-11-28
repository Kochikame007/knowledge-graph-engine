"""Trusted declaration and repository-correlation contracts."""

from dataclasses import dataclass
import re
from typing import Callable

from kge_v5.evidence import Locator
from kge_v5.registry import RegistryError


@dataclass(frozen=True)
class Adapter:
    id: str
    version: str
    matches: Callable
    parse: Callable
    categories: tuple[str, ...] = ("extension",)
    outbound_references: bool = False
    available: bool = True
    evidence_requests: Callable | None = None
    limitations: tuple[str, ...] = ()


class PartialInspection(ValueError):
    def __init__(self, facts, reason, unresolved=1):
        super().__init__(reason)
        self.facts = facts
        self.reason = reason
        self.unresolved = unresolved


@dataclass(frozen=True)
class CoverageGap:
    adapter_id: str
    path: str
    reason: str
    unresolved: int = 1


@dataclass(frozen=True)
class CorrelationResult:
    candidates: tuple = ()
    gaps: tuple[CoverageGap, ...] = ()


@dataclass(frozen=True)
class Correlator:
    id: str
    version: str
    order: int
    correlate: Callable
    categories: tuple[str, ...]
    consumes: tuple[str, ...] = ()
    consumes_prefixes: tuple[str, ...] = ()
    refresh_matches: Callable | None = None
    output_matches: Callable | None = None
    available: bool = True
    limitations: tuple[str, ...] = ()
    recognizes: Callable | None = None

    def consumes_kind(self, kind):
        return kind in self.consumes or kind.startswith(self.consumes_prefixes)


def local_ranges(path, fact):
    """Translate parser-local ranges to locator requests for central validation."""
    spans = fact.get("sourceSpans", ((None, None),))
    if not isinstance(spans, (tuple, list)) or not spans or any(
            not isinstance(span, (tuple, list)) or len(span) != 2 for span in spans):
        raise RegistryError("INVALID_LOCATOR")
    return tuple(Locator(path, start, end) for start, end in spans)


def _labels(values):
    return isinstance(values, tuple) and all(isinstance(value, str) and value for value in values)


@dataclass(frozen=True)
class MechanismRegistry:
    declarations: tuple[Adapter, ...]
    correlators: tuple[Correlator, ...] = ()

    def __post_init__(self):
        if (not isinstance(self.declarations, tuple) or not isinstance(self.correlators, tuple)
                or any(not isinstance(item, Adapter) for item in self.declarations) or any(
                    not isinstance(item, Correlator) for item in self.correlators)):
            raise RegistryError("INVALID_MECHANISM")
        ids = set()
        for item in (*self.declarations, *self.correlators):
            if (not isinstance(item.id, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", item.id)
                    or not isinstance(item.version, str) or not item.version.strip()
                    or type(item.available) is not bool or not item.categories or not _labels(item.categories)
                    or not _labels(item.limitations)):
                raise RegistryError("INVALID_MECHANISM")
            if item.id in ids:
                raise RegistryError("DUPLICATE_ADAPTER" if isinstance(item, Adapter) else "DUPLICATE_MECHANISM")
            ids.add(item.id)
        for item in self.declarations:
            if (not callable(item.matches) or not callable(item.parse) or type(item.outbound_references) is not bool
                    or item.evidence_requests is not None and not callable(item.evidence_requests)):
                raise RegistryError("INVALID_MECHANISM")
        for item in self.correlators:
            if (type(item.order) is not int or not callable(item.correlate) or not _labels(item.consumes)
                    or not _labels(item.consumes_prefixes) or any(
                        callback is not None and not callable(callback)
                        for callback in (item.refresh_matches, item.output_matches, item.recognizes))):
                raise RegistryError("INVALID_MECHANISM")
        object.__setattr__(self, "declarations", tuple(sorted(self.declarations, key=lambda item: item.id)))
        object.__setattr__(self, "correlators", tuple(sorted(self.correlators, key=lambda item: (item.order, item.id))))

    def declarations_for(self, path, *, executable=False):
        return [item for item in self.declarations if (item.available or not executable) and item.matches(path)]

    def correlation_signature(self):
        return tuple((item.id, item.version, item.order, item.available) for item in self.correlators)

    def has_correlated_output(self, fact):
        return any(item.output_matches and item.output_matches(fact) for item in self.correlators)

    def has_correlation_input(self, path):
        return any(item.refresh_matches and item.refresh_matches(path) for item in self.correlators)
