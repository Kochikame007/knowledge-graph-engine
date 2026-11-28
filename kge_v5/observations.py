"""Source observations and their operational links to interpreted candidates."""

from copy import deepcopy
import json

from kge_v5.evidence import Locator, reject_sensitive_intake
from kge_v5.registry import RegistryError, _digest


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


class ObservationBatch:
    """Bounded acquisition records within one host-authorized source snapshot."""

    def __init__(self, scope, snapshot_id, protected_values=()):
        self.scope = {"enterpriseId": scope.enterprise, "repositoryId": scope.repository_id,
                      "snapshotId": snapshot_id, "registryRevision": scope.registry_revision}
        self.protected_values = protected_values
        self.records = {}
        self.links = {}
        self.omitted_records = 0
        self.omitted_links = 0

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
        identity = "observation:" + _digest((OBSERVATION_SCHEMA, self.scope["snapshotId"], kind,
                                             subject, position, occurrence))
        record = self.records.get(identity)
        if record is None:
            if len(self.records) >= _MAX_RECORDS:
                self.omitted_records += 1
                return None
            record = self.records[identity] = {
                "kind": kind, "subject": subject, "occurrence": occurrence,
                "attributes": deepcopy(attributes), "anchorEvidenceId": anchor,
                "evidenceIds": [], "producers": [], "state": "OBSERVED", "gaps": [],
            }
            if legacy:
                record["compatibility"] = "LEGACY_FACT"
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
        if identity not in self.records:
            return
        item = self.records[identity]
        if item["state"] != "CONFLICTING":
            item["state"] = "UNRESOLVED"
        gap = {"reason": reason, **details}
        if gap not in item["gaps"]:
            if len(item["gaps"]) < _MAX_PRODUCERS:
                item["gaps"].append(gap)
            else:
                item["gapsTruncated"] = True

    def for_correlation(self, identity):
        item = self.records[identity]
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
        return {"schemaVersion": OBSERVATION_SCHEMA, "scope": self.scope, "records": self.records,
                "candidateLinks": self.links, "evidence": {key: evidence[key] for key in sorted(used & evidence.keys())},
                "omittedRecords": self.omitted_records, "omittedCandidateLinks": self.omitted_links}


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
