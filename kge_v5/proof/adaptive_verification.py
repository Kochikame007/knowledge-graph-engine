"""Host-selected verification of typed adaptive candidates against static source registrations."""

from copy import copy
from dataclasses import dataclass
from hashlib import sha256
import json
import re
from types import MappingProxyType

from kge_v5.sources.evidence import EvidenceRegistry, Locator, reject_sensitive_intake
from kge_v5.acquisition.investigation import investigation_producer
from kge_v5.acquisition.observations import attach_review_observations, captured_fragment
from kge_v5.sources.registry import RegistryError, _digest
from kge_v5.semantic import (
    SemanticVerifier, _FIELDS, _LOCAL_SCHEMA_REFERENCE, _QUALIFIED_SCHEMA_REFERENCE, _SCHEMA_REFERENCE_SLOTS,
    _attributes, review_semantics,
)
from kge_v5.proof.source_witness import KINDS as NATIVE_KINDS, SourceProof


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
NATIVE_VERIFIER = "independent-source"
NATIVE_VERSION = "1"
_NATIVE = _Registration(SemanticVerifier(NATIVE_VERIFIER, NATIVE_VERSION, SourceProof), NATIVE_KINDS)
_VERIFIERS = MappingProxyType({item.verifier.identity: item for item in (_STATIC, _NATIVE)})


def verifier_contract():
    """Declare capabilities from the same allow-list that supplies executable verification."""
    return {name: {"version": item.verifier.version, "kinds": sorted(item.capabilities),
                   **({"sourceFormat": STATIC_REGISTRATION, "assertionMode": "STATIC_DECLARATION"}
                      if item is _STATIC else {"assertionMode": "INDEPENDENT_SOURCE_WITH_STATIC_PROOF"})}
            for name, item in _VERIFIERS.items()}


def supported_kinds(category, *, native=False, results=()):
    """Describe role attributes and expose qualified references only from observed static proof."""
    available = _REQUIREMENT_KINDS.get(category, set())
    kinds = {kind: {"required": sorted(required), "optional": sorted(optional)}
             for kind in sorted(available & NATIVE_KINDS if native else available)
             for required, optional in [_FIELDS[kind]]}
    if "operation" not in kinds:
        return kinds

    qualified = set()
    if not native:
        documents = _documents({"results": results})
        for witness in _static_witnesses(documents.values()):
            if witness["kind"] == "operation":
                attrs = witness["attributes"]
                qualified.update(slot for slot in _SCHEMA_REFERENCE_SLOTS
                                 if attrs.get(slot, {}).keys() == _QUALIFIED_SCHEMA_REFERENCE)

    references = {}
    for slot in _SCHEMA_REFERENCE_SLOTS:
        references[slot] = [{"keys": sorted(_LOCAL_SCHEMA_REFERENCE), "namespaceFrom": "operation"}]
        if slot in qualified:
            references[slot].append({"keys": sorted(_QUALIFIED_SCHEMA_REFERENCE),
                                     "proof": _STATIC.verifier.identity, "sourceFormat": STATIC_REGISTRATION})
    kinds["operation"]["references"] = references
    return kinds


def _native_rpc_evidence(reader, documents, candidates, dependencies, prior_count):
    """Derive citation ranges from full blobs already checked by the native verifier."""
    documents = {item["evidenceId"]: item for item in documents}
    supported = [row for row in candidates if row["outcome"] == "supported"]
    present = {(row["kind"], *[row["attributes"][field] for field in ("namespace", "name", "version")])
               for row in supported if row["kind"] in {"interface", "schema"}}
    result, evidence = {}, {}
    for row in supported:
        witness = {key: row[key] for key in ("kind", "attributes", "evidenceIds", "anchorEvidenceId", "occurrence")}
        locations = dependencies.get(_witness_key(witness))
        if not locations:
            continue
        attrs = row["attributes"]
        contracts = {("interface", attrs["namespace"], attrs["name"], ""),
                     *(("schema", attrs["namespace"], attrs[slot]["name"], "") for slot in _SCHEMA_REFERENCE_SLOTS)}
        if contracts <= present:
            continue
        citations, proof = {}, {}
        for role, (source_id, first, last) in locations.items():
            source = documents.get(source_id)
            if not source or source["startLine"] is not None or source_id not in row["evidenceIds"]:
                break
            lines = source["text"].split("\n")
            if source["text"].endswith("\n"):
                lines.pop()
            if not 1 <= first <= last <= len(lines):
                break
            locator = Locator(source["path"], first, last)
            record = EvidenceRegistry._record_text(reader, locator, "\n".join(lines[first - 1:last]))
            proof[record["id"]] = record
            citations[role] = {"evidenceId": record["id"], "witnessEvidenceId": source_id}
        if len(citations) == 3 and prior_count + len(evidence.keys() | proof.keys()) <= 64:
            result[row["id"]] = citations
            evidence.update(proof)
    return result, evidence


def _tool_evidence(result):
    for step in result["results"]:
        data = step["result"]
        yield from data.get("matches", [data])


def _observations(reader, result):
    observations = {}
    for item in _tool_evidence(result):
        if item.get("kind") == "UNTRUSTED_SOURCE":
            citation = item["evidence"]
            identity, record = captured_fragment(reader, citation, investigation_producer())
            if identity != item["observationId"]:
                raise RegistryError("VERIFICATION_MISMATCH")
            observations[identity] = (record, {citation["id"]: citation})
        elif item.get("kind") == "UNTRUSTED_OBSERVATION":
            observations[item["id"]] = (item["record"], {key["id"]: key for key in item["evidence"]})
    return observations


def _documents(result):
    documents = {}
    for item in _tool_evidence(result):
        if item.get("kind") == "UNTRUSTED_SOURCE":
            citation = item["evidence"]
            key = citation["id"]
            documents[key] = {"evidenceId": key, "text": item["text"], **{
                field: citation[field] for field in ("path", "startLine", "endLine")}}
    return documents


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
    witness = {"kind": kind, "attributes": draft["attributes"], "anchorEvidenceId": anchored,
               "occurrence": observed[anchor][0]["occurrence"], "evidenceIds": sorted(evidence)}
    return "semantic-candidate:" + _digest({**witness, "observationIds": keys}), keys, evidence, witness


def _witness_key(witness):
    return _digest({**witness, "evidenceIds": sorted(set(witness["evidenceIds"]))})


def _witness_subject(witness):
    return (witness["kind"], *(witness["attributes"].get(field)
                              for field in ("namespace", "name", "version", "operation", "symbol")))


def needs_independent_review(reader, requirement, result):
    """Select fallback work without using this preliminary check as a receipt."""
    static = {_witness_key(item) for item in _static_witnesses(_documents(result).values())}
    observed = _observations(reader, result)
    capabilities = _REQUIREMENT_KINDS.get(requirement["category"], set()) & NATIVE_KINDS
    for draft in result["candidates"]:
        try:
            _, _, _, witness = _candidate(reader, draft, observed, capabilities)
        except RegistryError:
            continue
        if _witness_key(witness) not in static:
            return True
    return False


def _inventory_paths(reader):
    return () if reader.inventory.get("truncated") else tuple(item["path"] for item in reader.inventory["files"])


def _independent_witnesses(reader, requirement, result):
    documents = _documents(result)
    source = _NATIVE.verifier.inspect(documents.values(), paths=_inventory_paths(reader))
    observed = _observations(reader, result)
    capabilities = NATIVE_KINDS & _REQUIREMENT_KINDS.get(requirement["category"], set())
    witnesses, rejections = {}, []
    for index, draft in enumerate(result["candidates"]):
        try:
            _, _, _, witness = _candidate(reader, draft, observed, capabilities)
        except RegistryError as error:
            rejections.append({"index": index, "reason": error.code})
            continue
        if reason := source.check(witness):
            rejections.append({"index": index, "reason": reason, "witnessDigest": _witness_key(witness)})
            continue
        witnesses[_witness_key(witness)] = witness
    return documents, witnesses, rejections


def _grpc_bindings(documents, witnesses, methods, candidate_ids):
    """Join independent approved-scope witnesses only after proving both descriptor occurrences."""
    native = [(witness, _witness_key(witness)) for witness in witnesses
              if NATIVE_VERIFIER in methods[_witness_key(witness)]]
    implementations = [(witness, key) for witness, key in native
                       if witness["kind"] == "implementation" and key in candidate_ids]
    if not implementations:
        return {}, {}
    source = SourceProof(documents)
    operations = [(witness, candidate_ids[key]) for witness, key in native
                  if witness["kind"] == "operation" and key in candidate_ids]
    bindings, gaps = {}, {}
    for witness, key in implementations:
        if local := source.grpc_implementation(witness):
            target_key = {field: value for field, value in witness["attributes"].items() if field != "symbol"}
            occurrences = {identity: operation for operation, identity in operations
                           if source.documents[operation["anchorEvidenceId"]]["path"] != local[0]
                           and all(operation["attributes"].get(field) == value for field, value in target_key.items())}
            identity = candidate_ids[key]
            if len(occurrences) == 1 and source.grpc_target(local, next(iter(occurrences.values()))):
                bindings[identity] = {"operationCandidateId": next(iter(occurrences)), "localDescriptorPath": local[0]}
            else:
                gaps[identity] = "GRPC_TARGET_AMBIGUOUS" if len(occurrences) > 1 else "GRPC_TARGET_UNPROVED"
    return bindings, gaps


def _grpc_consumer_bindings(documents, witnesses, methods, candidate_ids, paths, *, read_source):
    native = [(witness, _witness_key(witness)) for witness in witnesses
              if NATIVE_VERIFIER in methods[_witness_key(witness)] and _witness_key(witness) in candidate_ids]
    consumers = [(witness, candidate_ids[key]) for witness, key in native if witness["kind"] in {"invoke", "reference"}]
    if not consumers:
        return {}, {}
    operations = [(witness, candidate_ids[key]) for witness, key in native if witness["kind"] == "operation"]
    source = SourceProof(documents, paths=paths, read_source=read_source)
    bindings, gaps = {}, {}
    for witness, identity in consumers:
        if not (call := source.grpc_consumer(witness)):
            continue
        keys = ("namespace", "name", "version", "operation")
        matching = {operation_id: operation for operation, operation_id in operations
                    if all(operation["attributes"][key] == witness["attributes"][key] for key in keys)}
        if len(matching) == 1:
            (operation_id, operation), = matching.items()
            if source.grpc_consumer_target(call, operation):
                bindings[identity] = {"operationCandidateId": operation_id, "sourcePaths": list(call.paths)}
                continue
        gaps[identity] = "GRPC_TARGET_AMBIGUOUS" if len(matching) > 1 else "GRPC_TARGET_UNPROVED"
    return bindings, gaps


def review_adaptive(reader, extraction, investigations, *, producer, ledger, actor, policy,
                    verifier_id="static-registration", max_reads=64, max_bytes=4 * 1024 * 1024,
                    independent=None, model_role=None):
    """Use a host allow-list and the semantic ledger to review candidates from executed tools."""
    registration = _VERIFIERS.get(verifier_id)
    if (registration is not _STATIC or producer in _VERIFIERS or bool(independent) != bool(model_role)
            or model_role and (producer == model_role.identity or model_role.identity in verifier_contract())):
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
    independent = independent or {}
    native_scopes, requested = {}, {}
    for requirement, result in investigations:
        assessment = {"requirementId": requirement["requirementId"], "scope": requirement["scope"],
                      "submissions": [], "rejections": []}
        assessment["staticEvidenceObserved"] = any(_registration_document(document) is not None
                                                   for document in _documents(result).values())
        scope_key = (requirement["requirementId"], requirement["scope"])
        assessments.append(assessment)
        observed = _observations(reader, result)
        capabilities = registration.capabilities & _REQUIREMENT_KINDS.get(requirement["category"], set())
        for index, draft in enumerate(result["candidates"]):
            try:
                identity, keys, citations, witness = _candidate(reader, draft, observed, capabilities)
                if (len(drafts) >= 64 and identity not in drafts or len(evidence.keys() | citations.keys()) > 64
                        or len(records.keys() | set(keys)) > 256):
                    raise RegistryError("SEMANTIC_EVIDENCE_BUDGET")
                if any(origin["id"] in _VERIFIERS for key in keys for origin in observed[key][0]["producers"]):
                    raise RegistryError("INDEPENDENT_VERIFICATION_REQUIRED")
            except RegistryError as error:
                assessment["rejections"].append({"index": index, "reason": error.code})
                continue
            for key in keys:
                records[key] = observed[key][0]
            evidence.update(citations)
            drafts[identity] = draft
            assessment["submissions"].append(identity)
            requested.setdefault(scope_key, {})[_witness_key(witness)] = (identity, witness)
        if scope_key in independent:
            documents, witnesses, rejections = _independent_witnesses(reader, requirement, independent[scope_key])
            allowed = requested.get(scope_key, {})
            native_scopes[scope_key] = (documents.keys(), {key: item for key, item in witnesses.items() if key in allowed})
            assessment["independentWitnesses"] = {"submitted": len(independent[scope_key]["candidates"]),
                                                  "passedSourceProof": len(witnesses), "rejections": rejections}
            by_subject = {_witness_subject(item) for item in witnesses.values()}
            declined = {item["witnessDigest"]: item["reason"] for item in rejections if "witnessDigest" in item}
            assessment["unverified"] = [{"candidateId": identity, "reason": declined.get(key,
                "CONFLICTING_INDEPENDENT_INTERPRETATION" if _witness_subject(witness) in by_subject
                else "NO_INDEPENDENT_WITNESS")} for key, (identity, witness) in sorted(allowed.items())
                if key not in witnesses]
        if assessment["submissions"]:
            assessment["unsupportedByNative"] = sum(drafts[key]["kind"] not in NATIVE_KINDS
                                                    for key in set(assessment["submissions"]))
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
    enriched = attach_review_observations(extraction, records, evidence, ledger, scope)
    verifier = registration.verifier
    provenance = None
    derive_native = None
    if model_role:
        reader.authorize(model_role.destination)
        methods = {}
        source_cache = {}
        dependency_locations = {}

        def read_source(path):
            if path not in source_cache:
                if scalar["sourceReads"] >= max_reads or scalar["sourceBytes"] + sizes.get(path, 0) > max_bytes:
                    raise RegistryError("SEMANTIC_EVIDENCE_BUDGET")
                source_cache[path] = bounded.read(Locator(path))
            return source_cache[path]

        def inspect(documents):
            witnesses = registration.verifier.inspect(documents)
            for witness in witnesses:
                methods.setdefault(_witness_key(witness), set()).add(registration.verifier.identity)
            by_id = {item["evidenceId"]: item for item in documents}
            paths = _inventory_paths(reader)
            for keys, native in native_scopes.values():
                source = _NATIVE.verifier.inspect((by_id[key] for key in sorted(keys & by_id.keys())),
                                                  paths=paths, read_source=read_source)
                for key, witness in native.items():
                    if source.check(witness) is None:
                        methods.setdefault(key, set()).add(NATIVE_VERIFIER)
                        witnesses.append(witness)
                        if dependencies := source.rpc_dependencies(witness):
                            if key in dependency_locations and dependency_locations[key] != dependencies:
                                dependency_locations[key] = None
                            else:
                                dependency_locations[key] = dependencies
            admitted = witnesses[:128]
            candidate_ids = {key: identity for scope in requested.values() for key, (identity, _) in scope.items()}
            bindings, gaps = _grpc_bindings(documents, admitted, methods, candidate_ids)
            if bindings:
                provenance["grpcImplementationTargets"] = bindings
            consumer_bindings, consumer_gaps = _grpc_consumer_bindings(
                documents, admitted, methods, candidate_ids, paths, read_source=read_source)
            if consumer_bindings:
                provenance["grpcConsumerTargets"] = consumer_bindings
            gaps.update(consumer_gaps)
            if gaps:
                provenance["grpcBindingGaps"] = gaps
                admitted = [witness for witness in admitted if candidate_ids.get(_witness_key(witness)) not in gaps]
            provenance["witnessStrategies"] = {candidate_ids[key]: sorted(methods[key])
                                                for key in sorted({_witness_key(witness) for witness in admitted}
                                                                  & candidate_ids.keys())}
            return admitted

        def derive_native(documents, candidates, prior_count):
            records, discovered = _native_rpc_evidence(bounded, documents, candidates, dependency_locations, prior_count)
            if records:
                provenance["nativeRpcDependencies"] = records
                provenance["nativeRpcDependencyVersion"] = 2
            return discovered

        verifier = SemanticVerifier(_NATIVE.verifier.identity, _NATIVE.verifier.version, inspect)
        provenance = {"staticVerifier": registration.verifier.identity,
                      "independentRole": [model_role.identity, model_role.version, model_role.destination],
                      "investigations": [{"requirementId": key[0], "scope": key[1], "status": value["status"],
                                          "metrics": value.get("metrics", {}), "resultDigest": _digest(value)}
                                         for key, value in sorted(independent.items())]}
    try:
        reviewed = review_semantics(bounded, enriched, list(drafts.values()), producer=producer,
                                    verifier=verifier, ledger=ledger, actor=actor, policy=policy, provenance=provenance,
                                    native_dependencies=derive_native)
    except RegistryError as error:
        if error.code != "SEMANTIC_EVIDENCE_BUDGET":
            raise
        for assessment in assessments:
            if assessment["submissions"]:
                assessment["rejections"].append({"reason": error.code})
                assessment["submissions"] = []
        return extraction, None, assessments, scalar
    return enriched, reviewed, assessments, scalar
