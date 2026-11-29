"""Source observations and their operational links to interpreted candidates."""

from copy import deepcopy
import json

from kge_v5.sources.evidence import Locator, reject_sensitive_intake
from kge_v5.sources.registry import RegistryError, _digest


OBSERVATION_SCHEMA = 1
SOURCE_KINDS = frozenset({"source.callable", "source.invocation", "source.fragment", "source.unresolved"})
DECLARATION_STRATEGIES = frozenset({"DETERMINISTIC", "GENERIC_SOURCE", "DECLARATIVE_PATTERN"})
_MAX_RECORDS = 256
_MAX_CITATIONS = 16
_MAX_PRODUCERS = 8
_MAX_ATTRIBUTES_BYTES = 2048


def source_observation(fact):
    if not isinstance(fact, dict) or not isinstance(fact.get("kind"), str):
        raise RegistryError("INVALID_OBSERVATION")
    return fact["kind"].startswith("source.")


def _json_attributes(value, depth=0):
    if depth > 5:
        return False
    if isinstance(value, dict):
        return len(value) <= 16 and all(isinstance(key, str) and 0 < len(key) <= 64
                                        and _json_attributes(item, depth + 1) for key, item in value.items())
    if isinstance(value, list):
        return len(value) <= 16 and all(_json_attributes(item, depth + 1) for item in value)
    if isinstance(value, str):
        return len(value) <= 1024
    return value is None or isinstance(value, (bool, int, float))


def _validate_typed(fact, protected_values):
    subject, attributes, ordinal = fact.get("subject"), fact.get("attributes"), fact.get("occurrence", 0)
    if (fact["kind"] not in SOURCE_KINDS or not isinstance(subject, str) or not subject.strip()
            or len(subject) > 256 or any(ord(char) < 32 for char in subject)
            or type(ordinal) is not int or not 0 <= ordinal <= 65535 or not isinstance(attributes, dict)):
        raise RegistryError("INVALID_OBSERVATION")
    if not _json_attributes(attributes):
        raise RegistryError("OBSERVATION_BUDGET_EXCEEDED")
    try:
        encoded = json.dumps(attributes, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    except (ValueError, OverflowError):
        raise RegistryError("INVALID_OBSERVATION") from None
    if len(encoded) > _MAX_ATTRIBUTES_BYTES:
        raise RegistryError("OBSERVATION_BUDGET_EXCEEDED")
    reject_sensitive_intake({"subject": subject, "attributes": attributes}, protected_values)
    return subject, attributes, ordinal


def declaration_locator(path, fact, protected_values):
    """Neutral declarations supply one exact range in the file being inspected."""
    if fact.keys() - {"kind", "subject", "attributes", "occurrence", "sourceSpans"}:
        raise RegistryError("INVALID_OBSERVATION")
    _validate_typed(fact, protected_values)
    spans = fact.get("sourceSpans")
    if (not isinstance(spans, (list, tuple)) or len(spans) != 1
            or not isinstance(spans[0], (list, tuple)) or len(spans[0]) != 2 or spans[0][0] is None):
        raise RegistryError("INVALID_LOCATOR")
    return Locator(path, *spans[0])


def producer(identity, version, strategy):
    if (not all(isinstance(value, str) and 0 < len(value) <= 128 for value in (identity, version))
            or strategy not in DECLARATION_STRATEGIES | {"CORRELATION", "MODEL_ASSISTED", "SOURCE_CAPTURE"}):
        raise RegistryError("INVALID_MECHANISM")
    return {"id": identity, "version": version, "strategy": strategy}


def captured_fragment(reader, citation, origin):
    """Create a neutral, engine-issued observation for one exact source range."""
    batch = ObservationBatch(reader._scope, reader.snapshot_id, reader._protected_values)
    key = citation["id"]
    identity = batch.add({"kind": "source.fragment", "subject": key, "attributes": {}, "evidenceIds": [key]},
                         {key: citation}, [origin])
    return identity, batch.records[identity]


def attach_review_observations(extraction, records, evidence, ledger, scope):
    """Bind exact review inputs while retaining existing records within the audit limit."""
    if len(records) > _MAX_RECORDS:
        raise RegistryError("OBSERVATION_BUDGET_EXCEEDED")
    audit = extraction["acquisitionObservations"]
    remaining = [(key, value) for key, value in audit["records"].items() if key not in records]
    retained = {**dict(remaining[:_MAX_RECORDS - len(records)]), **records}
    all_evidence = {**audit["evidence"], **evidence}
    used = {key for item in retained.values() for key in item["evidenceIds"]}
    links = {key: item for key, item in audit["candidateLinks"].items()
             if set(item["observationIds"]) <= retained.keys()}
    enriched = {key: value for key, value in extraction.items() if key not in {"receiptId", "observationReplay"}}
    enriched["acquisitionObservations"] = {
        **audit, "records": retained, "evidence": {key: all_evidence[key] for key in sorted(used & all_evidence.keys())},
        "candidateLinks": links, "omittedRecords": audit["omittedRecords"] + len(audit["records"].keys() - retained.keys()),
        "omittedCandidateLinks": audit["omittedCandidateLinks"] + len(audit["candidateLinks"]) - len(links),
    }
    enriched["receiptId"] = ledger._attest_extraction(enriched, scope)
    return enriched


class ObservationBatch:
    """Bounded acquisition records within one host-authorized source snapshot."""

    def __init__(self, scope, snapshot_id, protected_values=(), *, working_limit=None):
        self.scope = {"enterpriseId": scope.enterprise, "repositoryId": scope.repository_id,
                      "snapshotId": snapshot_id, "registryRevision": scope.registry_revision}
        self.protected_values = protected_values
        self.records = {}
        self.links = {}
        self.omitted_records = 0
        self.omitted_links = 0
        self.working_limit = working_limit
        self.working = {}
        self.declaration_emissions = 0
        self.admitted_declarations = set()
        self.deferred_by_kind = {}
        self.replay = {}
        self.replay_truncated = False

    def _identity(self, kind, subject, position, occurrence):
        return "observation:" + _digest((OBSERVATION_SCHEMA, self.scope["snapshotId"], kind,
                                         subject, position, occurrence))

    def offer_declaration(self, fact, locator):
        """Limit live work before asking the reader to issue line evidence."""
        self.declaration_emissions += 1
        identity = self._identity(fact["kind"], fact["subject"],
                                  (locator.path, locator.start_line, locator.end_line), fact.get("occurrence", 0))
        admitted = identity in self.working or len(self.working) < self.working_limit
        if locator.path in self.replay or len(self.replay) < 64:
            entry = self.replay.setdefault(locator.path, {"path": locator.path})
            if not admitted:
                entry.setdefault("firstDeferredLine", locator.start_line)
        else:
            self.replay_truncated = True
        if admitted:
            self.admitted_declarations.add(identity)
        else:
            self.deferred_by_kind[fact["kind"]] = self.deferred_by_kind.get(fact["kind"], 0) + 1
        return admitted

    def deferred_for(self, mechanism):
        return sum(count for kind, count in self.deferred_by_kind.items()
                   if mechanism.consumes_kind(kind) or kind in mechanism.inputs
                   or not (mechanism.consumes or mechanism.consumes_prefixes or mechanism.inputs))

    def _evidence(self, key, evidence):
        record = evidence.get(key) if isinstance(key, str) else None
        if (not isinstance(record, dict) or record.get("id") != key
                or key != "ev:" + _digest({name: value for name, value in record.items() if name != "id"})
                or record.get("repositoryId") != self.scope["repositoryId"]
                or record.get("snapshotId") != self.scope["snapshotId"] or record.get("kind") != "SOURCE_CODE"
                or record.get("verification") != "EVIDENCE_CHECKED"):
            raise RegistryError("INVALID_OBSERVATION_EVIDENCE")
        return record

    def add(self, fact, evidence, origins, *, legacy=False):
        """Use an engine-issued citation to anchor a source occurrence."""
        kind = fact["kind"]
        if legacy:
            payload = {key: value for key, value in fact.items()
                       if key not in {"adapter", "adapters", "evidenceIds"} and not key.endswith("EvidenceIds")}
            subject, attributes, occurrence = _digest(payload), {}, 0
        else:
            if fact.keys() - {"kind", "subject", "attributes", "occurrence", "evidenceIds", "anchorEvidenceId"}:
                raise RegistryError("INVALID_OBSERVATION")
            subject, attributes, occurrence = _validate_typed(fact, self.protected_values)
        citations = fact.get("evidenceIds")
        if not isinstance(citations, (list, tuple)) or not citations or len(citations) > _MAX_CITATIONS:
            if legacy:
                self.omitted_records += 1
                return None
            raise RegistryError("INVALID_OBSERVATION_EVIDENCE")
        for key in citations:
            self._evidence(key, evidence)
        if not legacy and len(citations) > 1 and "anchorEvidenceId" not in fact:
            raise RegistryError("INVALID_OBSERVATION_EVIDENCE")
        anchor = fact.get("anchorEvidenceId", citations[0])
        if anchor not in citations:
            raise RegistryError("INVALID_OBSERVATION_EVIDENCE")
        proof = evidence[anchor]
        position = (proof["path"], proof["startLine"], proof["endLine"])
        if not legacy and kind != "source.fragment" and position[1] is None:
            raise RegistryError("INVALID_LOCATOR")
        identity = self._identity(kind, subject, position, occurrence)
        collection = self.working if self.working_limit is not None and not legacy else self.records
        limit = self.working_limit if collection is self.working else _MAX_RECORDS
        record = collection.get(identity)
        if record is None:
            if len(collection) >= limit:
                self.omitted_records += 1
                return None
            record = collection[identity] = {
                "kind": kind, "subject": subject, "occurrence": occurrence,
                "attributes": deepcopy(attributes), "anchorEvidenceId": anchor,
                "evidenceIds": [], "producers": [], "state": "OBSERVED", "gaps": [],
            }
            if legacy:
                record["compatibility"] = "LEGACY_FACT"
            if collection is self.working:
                if len(self.records) < _MAX_RECORDS:
                    self.records[identity] = record
                else:
                    self.omitted_records += 1
            if kind == "source.unresolved":
                self.unresolved(identity, "UNSUPPORTED_SOURCE_CONSTRUCT")
        elif record["state"] == "CONFLICTING" or record["attributes"] != attributes:
            variants = set(record.get("attributeDigests", [_digest(record["attributes"])])) | {_digest(attributes)}
            record["attributeDigests"] = sorted(variants)[:_MAX_PRODUCERS]
            record["attributes"] = {}
            record["state"] = "CONFLICTING"
            self.unresolved(identity, "PRODUCER_DISAGREEMENT")
        record["anchorEvidenceId"] = min(record["anchorEvidenceId"], anchor)
        merged = sorted(set(record["evidenceIds"]) | set(citations))
        if len(merged) > _MAX_CITATIONS:
            raise RegistryError("OBSERVATION_BUDGET_EXCEEDED")
        record["evidenceIds"] = merged
        sources = sorted({(item["id"], item["version"], item["strategy"])
                          for item in (*record["producers"], *origins)})
        record["producers"] = [producer(*fields) for fields in sources[:_MAX_PRODUCERS]]
        if len(sources) > _MAX_PRODUCERS:
            record["provenanceTruncated"] = True
        return identity

    def unresolved(self, identity, reason, **details):
        item = self.records.get(identity) or self.working.get(identity)
        if item is None:
            return
        if item["state"] != "CONFLICTING":
            item["state"] = "UNRESOLVED"
        gap = {"reason": reason, **details}
        if gap not in item["gaps"]:
            if len(item["gaps"]) < _MAX_PRODUCERS:
                item["gaps"].append(gap)
            else:
                item["gapsTruncated"] = True

    def for_correlation(self, identity):
        item = self.working.get(identity) or self.records[identity]
        if item["state"] == "CONFLICTING":
            return None
        return {key: deepcopy(item[key]) for key in
                ("kind", "subject", "occurrence", "attributes", "anchorEvidenceId", "evidenceIds")}

    def link(self, candidate_id, references, evidence_ids, *, origin=None):
        cited = set(evidence_ids)
        refs = sorted({key for key in references if key in self.records
                       and self.records[key]["state"] != "CONFLICTING"
                       and set(self.records[key]["evidenceIds"]) <= cited})
        if not refs:
            return
        if candidate_id not in self.links and len(self.links) >= _MAX_RECORDS:
            self.omitted_links += 1
            return
        self.links[candidate_id] = {"observationIds": refs[:_MAX_CITATIONS],
                                    **({"origin": origin} if origin else {}),
                                    **({"truncated": True} if len(refs) > _MAX_CITATIONS else {})}

    def export(self, operational_evidence=None):
        evidence = operational_evidence or {}
        used = {citation for item in self.records.values() for citation in item["evidenceIds"]}
        deferred = sum(self.deferred_by_kind.values())
        processing = {"declarationEmissions": self.declaration_emissions,
                      "admittedDeclarations": len(self.admitted_declarations), "deferredDeclarations": deferred,
                      "duplicateEmissions": self.declaration_emissions - len(self.admitted_declarations) - deferred,
                      "conflictingDeclarations": sum(self.working[key]["state"] == "CONFLICTING"
                                                     for key in self.admitted_declarations),
                      "workingLimit": self.working_limit,
                      "continuation": [self.replay[key] for key in sorted(self.replay)],
                      "continuationTruncated": self.replay_truncated}
        return {"schemaVersion": OBSERVATION_SCHEMA, "scope": self.scope, "records": self.records,
                "candidateLinks": self.links, "evidence": {key: evidence[key] for key in sorted(used & evidence.keys())},
                "omittedRecords": self.omitted_records, "omittedCandidateLinks": self.omitted_links,
                **({"processing": processing} if self.declaration_emissions else {})}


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
