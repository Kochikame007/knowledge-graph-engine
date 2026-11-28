"""Host-selected verification of typed adaptive candidates against static source registrations."""

from copy import copy
from dataclasses import dataclass
from hashlib import sha256
import json
import re
from types import MappingProxyType

from kge_v5.evidence import Locator, reject_sensitive_intake
from kge_v5.investigation import investigation_producer
from kge_v5.observations import captured_fragment
from kge_v5.registry import RegistryError, _digest
from kge_v5.semantic import SemanticVerifier, _FIELDS, _attributes, review_semantics


STATIC_REGISTRATION = "kge-static-registration/1"
_DECLARATIONS = frozenset({"interface", "operation", "reference", "schema", "channel"})
_REGISTRATIONS = frozenset({"implementation", "invoke", "publish", "subscribe"})
_REQUIREMENT_KINDS = {
    "api": _DECLARATIONS | {"implementation"},
    "call": {"reference", "invoke", "publish", "subscribe"},
    "resolution": _DECLARATIONS | _REGISTRATIONS,
    "verification": _DECLARATIONS | _REGISTRATIONS,
}
_CONTRACT_KEY = ("namespace", "name", "version")
_SITE_FIELDS = ("path", "startLine", "endLine", "contentDigest")


def _strict_pairs(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def _registration_document(document):
    if document["startLine"] is not None or not document["path"].endswith(".json"):
        return None
    try:
        data = json.loads(document["text"], object_pairs_hook=_strict_pairs)
    except (ValueError, RecursionError):
        return None
    if (not isinstance(data, dict) or data.get("format") != STATIC_REGISTRATION
            or data.keys() - {"format", "declarations", "registrations"}):
        return None
    for field in ("declarations", "registrations"):
        rows = data.get(field, [])
        if not isinstance(rows, list) or len(rows) > 64:
            return None
    return data


def _declaration_key(kind, properties):
    required = _CONTRACT_KEY if kind != "reference" else (*_CONTRACT_KEY, "protocol", "serviceKey")
    return kind, tuple(properties[key] for key in required), properties.get("operation")


def _target_key(kind, properties):
    if kind == "implementation" and "serviceKey" not in properties:
        return _declaration_key("operation", properties)
    protocol = "rpc" if kind in {"implementation", "invoke"} else "message"
    return _declaration_key("reference", {**properties, "protocol": protocol})


def _site_key(site):
    if not isinstance(site, dict) or site.keys() != set(_SITE_FIELDS):
        return None
    try:
        locator = Locator(site["path"], site["startLine"], site["endLine"])
    except RegistryError:
        return None
    digest = site["contentDigest"]
    if (locator.start_line is None or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
        return None
    return tuple(site[key] for key in _SITE_FIELDS)


def _static_witnesses(documents):
    """Read explicit declarations and joins from committed registration data without candidate input."""
    sites = {(item["path"], item["startLine"], item["endLine"], sha256(item["text"].encode("utf-8")).hexdigest()):
             item["evidenceId"] for item in documents if item["startLine"] is not None}
    witnesses = []
    for document in documents:
        if (manifest := _registration_document(document)) is None:
            continue
        declaration_fields = {"kind", "attributes"}
        declarations = {}
        for row in manifest.get("declarations", []):
            if (not isinstance(row, dict) or row.keys() != declaration_fields
                    or not isinstance(row["kind"], str) or row["kind"] not in _DECLARATIONS):
                continue
            try:
                attrs = _attributes(row["kind"], row["attributes"])
            except RegistryError:
                continue
            declarations.setdefault(_declaration_key(row["kind"], attrs), []).append(row)
        manifest_id = document["evidenceId"]
        available = {key: rows[0] for key, rows in declarations.items() if all(row == rows[0] for row in rows)}
        for key, row in available.items():
            if row["kind"] == "operation" and ("interface", key[1], None) not in available:
                continue
            witnesses.append({**row, "evidenceIds": [manifest_id], "anchorEvidenceId": manifest_id, "occurrence": 0})
        for row in manifest.get("registrations", []):
            if (not isinstance(row, dict) or row.keys() != declaration_fields | {"site"}
                    or not isinstance(row["kind"], str) or row["kind"] not in _REGISTRATIONS):
                continue
            try:
                attrs = _attributes(row["kind"], row["attributes"])
            except RegistryError:
                continue
            anchor = sites.get(_site_key(row["site"]))
            target = _target_key(row["kind"], attrs)
            if (anchor is None or target not in available or
                    target[0] == "operation" and ("interface", target[1], None) not in available):
                continue
            witnesses.append({"kind": row["kind"], "attributes": attrs, "evidenceIds": [manifest_id, anchor],
                              "anchorEvidenceId": anchor, "occurrence": 0})
    return witnesses[:128]


@dataclass(frozen=True)
class _Registration:
    verifier: SemanticVerifier
    capabilities: frozenset


_STATIC = _Registration(SemanticVerifier("static-registration", "1", _static_witnesses), _DECLARATIONS | _REGISTRATIONS)
_VERIFIERS = MappingProxyType({_STATIC.verifier.identity: _STATIC})


def verifier_contract():
    """Declare capabilities from the same allow-list that supplies executable verification."""
    return {name: {"version": item.verifier.version, "kinds": sorted(item.capabilities),
                   "sourceFormat": STATIC_REGISTRATION, "assertionMode": "STATIC_DECLARATION"}
            for name, item in _VERIFIERS.items()}


def supported_kinds(category):
    return {kind: {"required": sorted(required), "optional": sorted(optional)}
            for kind in sorted(_REQUIREMENT_KINDS.get(category, ()))
            for required, optional in [_FIELDS[kind]]}


def _observations(reader, result):
    observations = {}
    for step in result["results"]:
        data = step["result"]
        for item in data.get("matches", [data]):
            if item.get("kind") == "UNTRUSTED_SOURCE":
                citation = item["evidence"]
                identity, record = captured_fragment(reader, citation, investigation_producer())
                if identity != item["observationId"]:
                    raise RegistryError("VERIFICATION_MISMATCH")
                observations[identity] = (record, {citation["id"]: citation})
            elif item.get("kind") == "UNTRUSTED_OBSERVATION":
                observations[item["id"]] = (item["record"], {key["id"]: key for key in item["evidence"]})
    return observations


def _candidate(reader, draft, observed, capabilities):
    required = {"kind", "attributes", "observationIds"}
    if not isinstance(draft, dict) or not required <= draft.keys() <= required | {"anchorObservationId"}:
        raise RegistryError("INVALID_SEMANTIC_CANDIDATE")
    kind = draft["kind"]
    if not isinstance(kind, str) or kind not in capabilities:
        raise RegistryError("UNSUPPORTED_SEMANTIC_CANDIDATE")
    _attributes(kind, draft["attributes"])
    reject_sensitive_intake(draft["attributes"], reader._protected_values)
    ids = draft["observationIds"]
    if (not isinstance(ids, list) or not 1 <= len(ids) <= 16 or
            any(not isinstance(key, str) or key not in observed for key in ids)):
        raise RegistryError("SEMANTIC_OBSERVATION_UNAVAILABLE")
    keys = sorted(set(ids))
    anchor = draft.get("anchorObservationId", keys[0] if len(keys) == 1 else None)
    if not isinstance(anchor, str) or anchor not in keys:
        raise RegistryError("INVALID_SEMANTIC_ANCHOR")
    evidence = {}
    for key in keys:
        record, citations = observed[key]
        if record["state"] != "OBSERVED" or not record["kind"].startswith("source."):
            raise RegistryError("UNRESOLVED_SEMANTIC_OBSERVATION")
        evidence.update(citations)
    anchored = observed[anchor][0]["anchorEvidenceId"]
    if kind in _REGISTRATIONS and evidence[anchored]["startLine"] is None:
        raise RegistryError("INVALID_SEMANTIC_ANCHOR")
    if not 1 <= len(evidence) <= 16:
        raise RegistryError("SEMANTIC_EVIDENCE_BUDGET")
    identity = _digest({"kind": kind, "attributes": draft["attributes"], "observationIds": keys,
                        "anchorEvidenceId": anchored, "occurrence": observed[anchor][0]["occurrence"],
                        "evidenceIds": sorted(evidence)})
    return "semantic-candidate:" + identity, keys, evidence


def review_adaptive(reader, extraction, investigations, *, producer, ledger, actor, policy,
                    verifier_id="static-registration", max_reads=64, max_bytes=4 * 1024 * 1024):
    """Use a host allow-list and the semantic ledger to review candidates from executed tools."""
    registration = _VERIFIERS.get(verifier_id)
    if registration is None or producer in _VERIFIERS:
        raise RegistryError("INDEPENDENT_VERIFICATION_REQUIRED")
    scope = reader._scope
    if ledger.enterprise != scope.enterprise:
        raise RegistryError("VERIFICATION_MISMATCH")
    receipt = ledger.check_extraction(extraction, scope.repository_id)
    if (scope.commit, scope.registry_revision, reader.snapshot_id) != (
            receipt["commit"], receipt["registryRevision"], receipt["snapshotId"]):
        raise RegistryError("VERIFICATION_MISMATCH")
    reader.authorize()
    scalar = {"sourceReads": 0, "sourceBytes": 0}
    drafts, records, evidence, assessments = {}, {}, {}, []
    for requirement, result in investigations:
        assessment = {"requirementId": requirement["requirementId"], "scope": requirement["scope"],
                      "submissions": [], "rejections": []}
        assessments.append(assessment)
        observed = _observations(reader, result)
        capabilities = registration.capabilities & _REQUIREMENT_KINDS.get(requirement["category"], set())
        for index, draft in enumerate(result["candidates"]):
            try:
                identity, keys, citations = _candidate(reader, draft, observed, capabilities)
                if (len(drafts) >= 64 and identity not in drafts or len(evidence.keys() | citations.keys()) > 64
                        or len(records.keys() | set(keys)) > 256):
                    raise RegistryError("SEMANTIC_EVIDENCE_BUDGET")
                if any(registration.verifier.identity == origin["id"] for key in keys
                       for origin in observed[key][0]["producers"]):
                    raise RegistryError("INDEPENDENT_VERIFICATION_REQUIRED")
            except RegistryError as error:
                assessment["rejections"].append({"index": index, "reason": error.code})
                continue
            for key in keys:
                records[key] = observed[key][0]
            evidence.update(citations)
            drafts[identity] = draft
            assessment["submissions"].append(identity)
    if not drafts:
        return extraction, None, assessments, scalar
    sizes = {item["path"]: item["bytes"] for item in reader.inventory["files"]}
    # Count bytes moved from Git, including repeated ranges within the same blob.
    if len(evidence) > max_reads or sum(sizes.get(item["path"], 0) for item in evidence.values()) > max_bytes:
        for assessment in assessments:
            if assessment["submissions"]:
                assessment["rejections"].append({"reason": "SEMANTIC_EVIDENCE_BUDGET"})
                assessment["submissions"] = []
        return extraction, None, assessments, scalar
    bounded = copy(reader)

    def read(locator):
        scalar["sourceReads"] += 1
        scalar["sourceBytes"] += sizes.get(locator.path, 0)
        return reader.read(locator)

    bounded.read = read
    audit = extraction["acquisitionObservations"]
    remaining = dict([(key, value) for key, value in audit["records"].items()
                      if key not in records][:256 - len(records)])
    retained = {**remaining, **records}
    all_evidence = {**audit["evidence"], **evidence}
    used = {key for item in retained.values() for key in item["evidenceIds"]}
    links = {key: item for key, item in audit["candidateLinks"].items()
             if all(ref in retained for ref in item["observationIds"])}
    enriched = {key: value for key, value in extraction.items() if key not in {"receiptId", "observationReplay"}}
    enriched["acquisitionObservations"] = {
        **audit, "records": retained, "evidence": {key: all_evidence[key] for key in sorted(used & all_evidence.keys())},
        "candidateLinks": links, "omittedRecords": audit["omittedRecords"] + len(audit["records"].keys() - retained.keys()),
        "omittedCandidateLinks": audit["omittedCandidateLinks"] + len(audit["candidateLinks"]) - len(links),
    }
    enriched["receiptId"] = ledger._attest_extraction(enriched, scope)
    reviewed = review_semantics(bounded, enriched, list(drafts.values()), producer=producer,
                                verifier=registration.verifier, ledger=ledger, actor=actor, policy=policy)
    return enriched, reviewed, assessments, scalar
