"""Deterministic extraction of declared engineering facts from redacted snapshots."""

from copy import deepcopy
from pathlib import PurePosixPath
from xml.etree.ElementTree import ParseError

from kge_v5.evidence import EvidenceRegistry, Locator
from kge_v5.java_spring import _java  # Compatibility for existing callers.
from kge_v5.mechanism_catalog import BUILTINS, MECHANISMS, mechanism_versions
from kge_v5.mechanisms import Adapter, CorrelationResult, CoverageGap, MechanismRegistry, PartialInspection
from kge_v5.observations import conflicts
from kge_v5.registry import RegistryError, _digest


def _category(fact, adapter):
    prefix = fact["kind"].split(".", 1)[0]
    return {"api": "api", "build": "build", "dependency": "build",
            "config": "configuration", "pipeline": "delivery"}.get(prefix, adapter.categories[0])


def _coverage_item(path, state, *, adapter=None, reason=None, unresolved=0, facts=()):
    counts = {}
    for fact in facts:
        key = _category(fact, adapter)
        counts[key] = counts.get(key, 0) + 1
    return {"path": path, "state": state, "categories": sorted(set(adapter.categories) | counts.keys())
            if adapter else ["unclassified"], "recognized": counts, "unresolved": unresolved,
            **({"adapter": adapter.id} if adapter else {}), **({"reason": reason} if reason else {})}


def _coverage_totals(rows, *, exact):
    paths = {row["path"] for row in rows}
    inspected = {row["path"] for row in rows if row["state"] in {"INSPECTED", "PARTIAL"}}
    reasons = sorted({row["reason"] for row in rows if "reason" in row})
    return {
        "state": "partial" if reasons else "inspected" if inspected else "unknown",
        "eligibleUnits": len(paths) if exact and rows and all("adapter" in row for row in rows) else None,
        "knownUnits": len(paths),
        "inspectedUnits": len(inspected),
        "omittedUnits": len({row["path"] for row in rows if row["state"] == "OMITTED"}),
        "unresolvedUnits": len({row["path"] for row in rows if row["state"] in {"PARTIAL", "UNSUPPORTED", "FAILED"}}),
        "knownUnresolvedConstructs": sum(row["unresolved"] for row in rows),
        "recognizedConstructs": sum(sum(row["recognized"].values()) for row in rows),
        "reasons": reasons,
    }


def _coverage_report(inventory, rows, selected, missing, adapters, max_files, module_paths):
    exact = not inventory["truncated"]
    categories = sorted({category for adapter in adapters for category in adapter.categories}
                        | {category for row in rows for category in row["categories"]})

    def summarize(items):
        result = {}
        for category in categories:
            matching = [{**row, "recognized": {category: row["recognized"].get(category, 0)}}
                        for row in items if category in row["categories"]]
            stats = _coverage_totals(matching, exact=exact)
            if any(row["categories"] == ["unclassified"] for row in items):
                stats["eligibleUnits"] = None
            if not exact:
                stats["state"] = "partial"
                stats["reasons"] = sorted({*stats["reasons"], "INVENTORY_TRUNCATED"})
            result[category] = stats
        return result

    module_roots = {".", *module_paths, *(item["path"] for item in inventory.get("moduleCandidates", []))}
    module_rows = {root: [] for root in sorted(module_roots)}
    by_depth = sorted(module_rows, key=lambda root: (-len(PurePosixPath(root).parts), root))
    for row in rows:
        path = PurePosixPath(row["path"])
        root = next(root for root in by_depth if root == "." or PurePosixPath(root) in path.parents)
        module_rows[root].append(row)
    reasons = {row["reason"] for row in rows if "reason" in row}
    if not exact:
        reasons.add("INVENTORY_TRUNCATED")
    if selected is not None:
        reasons.add("SELECTIVE_INSPECTION")
    if missing:
        reasons.add("REQUESTED_PATH_UNAVAILABLE")
    if not rows:
        reasons.add("NO_INSPECTION_UNITS")
    return {
        "schemaVersion": 1,
        "adapterVersions": {adapter.id: adapter.version for adapter in adapters},
        "unsupportedCapabilities": [] if any(adapter.id == "helios" for adapter in adapters) else ["helios"],
        "inventory": {"state": "enumerated" if exact else "truncated",
                      "selection": "all" if selected is None else "selective",
                      "knownUnits": len(inventory["files"]), "excludedUnits": inventory.get("excludedCount", 0),
                      "unavailableRequestedUnits": len(missing), "maxFiles": max_files},
        "state": "partial" if reasons else "inspected", "reasons": sorted(reasons),
        "totals": _coverage_totals(rows, exact=exact),
        "categories": summarize(rows),
        "modules": {root: {"totals": _coverage_totals(items, exact=exact),
                           "categories": summarize(items)} for root, items in module_rows.items()},
    }


def _requests(path, candidate, contributors):
    requester = contributors[0].evidence_requests if len(contributors) == 1 else None
    try:
        requests = tuple(requester(path, candidate)) if requester else (Locator(path),)
    except TypeError:
        raise RegistryError("INVALID_LOCATOR") from None
    if not requests or any(not isinstance(locator, Locator) or locator.path != path for locator in requests):
        raise RegistryError("INVALID_LOCATOR")
    return requests


def _correlate(registration, candidates, evidence, coverage):
    joined = []
    coverage_by_source = {(row.get("adapter"), row["path"]): row for row in coverage if row.get("adapter")}
    for mechanism in registration.correlators:
        if not mechanism.available:
            continue
        result = mechanism.correlate(deepcopy(candidates), deepcopy(evidence))
        if (not isinstance(result, CorrelationResult) or not isinstance(result.candidates, tuple)
                or not isinstance(result.gaps, tuple)):
            raise RegistryError("INVALID_CORRELATION")
        for fact in result.candidates:
            if (not isinstance(fact, dict) or not isinstance(fact.get("kind"), str)
                    or not fact.get("evidenceIds")
                    or any(not isinstance(citations, (list, tuple))
                           or any(not isinstance(key, str) or key not in evidence for key in citations)
                           for field, citations in fact.items()
                           if field == "evidenceIds" or field.endswith("EvidenceIds"))):
                raise RegistryError("INVALID_CORRELATION_EVIDENCE")
            joined.append(fact)
        for gap in result.gaps:
            if (not isinstance(gap, CoverageGap) or type(gap.unresolved) is not int or gap.unresolved < 1
                    or not isinstance(gap.reason, str) or not gap.reason):
                raise RegistryError("INVALID_CORRELATION")
            row = coverage_by_source.get((gap.adapter_id, gap.path))
            if row is None or row["state"] not in {"INSPECTED", "PARTIAL"}:
                raise RegistryError("INVALID_CORRELATION")
            row.update(state="PARTIAL", reason=gap.reason)
            row["unresolved"] += gap.unresolved
    return [fact for fact in candidates if not any(mechanism.consumes_kind(fact["kind"])
                                                   for mechanism in registration.correlators)] + joined


def extract_snapshot(reader, *, adapters=None, mechanisms=None, max_files=500, paths=None, module_paths=(), ledger=None):
    """Run explicitly registered, trusted adapters and return candidate facts and coverage."""
    if type(max_files) is not int or not 1 <= max_files <= 10000:
        raise RegistryError("INVALID_BUDGET")
    if mechanisms is not None and (adapters is not None or not isinstance(mechanisms, MechanismRegistry)):
        raise RegistryError("INVALID_MECHANISM")
    registration = mechanisms or (MechanismRegistry(tuple(adapters), MECHANISMS.correlators)
                                   if adapters is not None else MECHANISMS)
    adapters = registration.declarations
    adapter_ids = [adapter.id for adapter in adapters]
    registry = EvidenceRegistry()
    evidence = {}
    candidates = []
    coverage = []
    files = reader.inventory["files"]
    selected = None if paths is None else {Locator(path).path for path in paths}
    module_paths = {"." if path == "." else Locator(path).path for path in module_paths}
    missing = set() if selected is None else selected - {item["path"] for item in files}
    attempted = 0
    for item in files:
        locator = Locator(item["path"])
        path = PurePosixPath(locator.path)
        matching = registration.declarations_for(path)
        omitted = ("OUTSIDE_SELECTION" if selected is not None and locator.path not in selected else
                   "FILE_BUDGET" if attempted >= max_files else None)
        if omitted:
            coverage.extend(_coverage_item(locator.path, "OMITTED", adapter=adapter, reason=omitted)
                            for adapter in (matching or [None]))
            continue
        attempted += 1
        if not matching:
            coverage.append(_coverage_item(locator.path, "UNSUPPORTED", reason="NO_ADAPTER"))
            continue
        coverage.extend(_coverage_item(locator.path, "UNSUPPORTED", adapter=adapter, reason="ADAPTER_UNAVAILABLE")
                        for adapter in matching if not adapter.available)
        matching = [adapter for adapter in matching if adapter.available]
        if not matching:
            continue
        try:
            text = reader.read(locator)
        except RegistryError as error:
            if error.code != "UNSUPPORTED_FORMAT":
                raise
            coverage.extend(_coverage_item(locator.path, "UNSUPPORTED", adapter=adapter,
                                           reason="UNSUPPORTED_SOURCE_FORMAT") for adapter in matching)
            continue
        file_facts = {}
        rows = []
        for adapter in matching:
            try:
                facts = list(adapter.parse(path, text))
            except PartialInspection as error:
                facts = list(error.facts)
                row = _coverage_item(locator.path, "PARTIAL", adapter=adapter,
                                     reason=error.reason, unresolved=error.unresolved)
            except (ValueError, SyntaxError, ParseError):
                rows.append(_coverage_item(locator.path, "FAILED", adapter=adapter, reason="PARSER_REJECTED_INPUT"))
                continue
            else:
                row = _coverage_item(locator.path, "INSPECTED", adapter=adapter)
            rows.append(row)
            for fact in facts:
                candidate = file_facts.setdefault(_digest(fact), {**fact, "adapters": []})
                if adapter.id not in candidate["adapters"]:
                    candidate["adapters"].append(adapter.id)
        disagreements = conflicts(file_facts)
        conflicted = {key for group in disagreements for key in group}
        by_id = {row["adapter"]: row for row in rows}
        for key, candidate in file_facts.items():
            primary = candidate["adapters"][0]
            if key in conflicted:
                for adapter in candidate["adapters"]:
                    row = by_id[adapter]
                    row.update(state="PARTIAL", conflict="ADAPTER_DISAGREEMENT")
                continue
            row = by_id[primary]
            category = _category(candidate, next(adapter for adapter in matching if adapter.id == primary))
            row["categories"] = sorted({*row["categories"], category})
            row["recognized"][category] = row["recognized"].get(category, 0) + 1
        if conflicted:
            coverage.append({"path": locator.path, "state": "PARTIAL", "recognized": {},
                             "categories": sorted({category for row in rows if row.get("conflict")
                                                   for category in row["categories"]}),
                             "reason": "ADAPTER_DISAGREEMENT", "unresolved": len(disagreements)})
        coverage.extend(rows)
        for key in conflicted:
            del file_facts[key]
        if file_facts:
            records = {}
            matching_by_id = {item.id: item for item in matching}
            for candidate in file_facts.values():
                contributors = sorted(candidate["adapters"])
                citations = []
                for request in _requests(locator.path, candidate, [matching_by_id[key] for key in contributors]):
                    if request not in records:
                        record = registry.record(reader, request)
                        records[request] = record["id"]
                        evidence[record["id"]] = record
                    citations.append(records[request])
                candidates.append({**{key: value for key, value in candidate.items() if key != "sourceSpans"},
                                   "adapter": contributors[0], "adapters": contributors, "evidenceIds": citations})
    candidates = _correlate(registration, candidates, evidence, coverage)
    report = _coverage_report(reader.inventory, coverage, selected, missing, adapters, max_files, module_paths)
    version_map = mechanism_versions(registration)
    if version_map != report["adapterVersions"]:
        report["mechanismVersions"] = version_map
    result = {
        "snapshotId": reader.snapshot_id,
        "candidates": candidates,
        "evidence": evidence,
        "engineeringSchemaVersion": 1,
        "entryGroupingVersion": 1,
        "coverage": coverage,
        "truncated": selected is not None or reader.inventory["truncated"] or len(files) > max_files,
        "coverageReport": report,
        "adapterVersions": report["adapterVersions"],
        "unsupportedCapabilities": ["helios"] if "helios" not in adapter_ids else [],
    }
    if ledger is not None:
        if ledger.enterprise != reader._scope.enterprise:
            raise RegistryError("INVALID_SCOPE")
        result["receiptId"] = ledger._attest_extraction(result, reader._scope)
    return result
