"""Typed local interpretation and canonical projection for named interactions."""

from dataclasses import dataclass
from pathlib import PurePosixPath
import re
from typing import Callable

from kge_v5.sources.evidence import EvidenceRegistry, reject_sensitive_intake
from kge_v5.sources.registry import RegistryError, _authorize, _digest


SEMANTIC_VERSION = "1.1"
SHARED_VERSION = "1.2"
ASSETS = {"interface": "InterfaceContract", "operation": "InterfaceOperation",
          "schema": "DataContract", "channel": "MessageChannel", "reference": "ExternalReference"}
NEW_KINDS = frozenset({"InterfaceContract", "InterfaceOperation", "DataContract", "MessageChannel",
                       "MessageInteraction"})
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")
_KEY = frozenset({"namespace", "name", "version"})
_REFERENCE = _KEY | {"protocol", "serviceKey"}
_SCHEMA_REFERENCE_SLOTS = ("request", "response")
_LOCAL_SCHEMA_REFERENCE = frozenset({"name", "version"})
_QUALIFIED_SCHEMA_REFERENCE = _KEY | {"serviceKey"}
_FIELDS = {
    "interface": (_KEY, frozenset()), "schema": (_KEY, frozenset()), "channel": (_KEY, frozenset()),
    "operation": (_KEY | {"operation"}, frozenset(_SCHEMA_REFERENCE_SLOTS)),
    "implementation": (_KEY | {"operation", "symbol"}, {"serviceKey"}),
    "reference": (_REFERENCE, {"operation"}),
    "representation": (_REFERENCE | {"symbol", "form"}, {"operation"}),
    "symbol-equivalence": ({"symbol", "legacySymbolId"}, frozenset()),
    "invoke": (_REFERENCE | {"symbol"}, {"operation"}),
    "publish": (_REFERENCE | {"symbol"}, frozenset()),
    "subscribe": (_REFERENCE | {"symbol"}, frozenset()),
}


def valid_name(value):
    return isinstance(value, str) and bool(_NAME.fullmatch(value))


def _attributes(kind, values):
    if not isinstance(kind, str) or kind not in _FIELDS or not isinstance(values, dict):
        raise RegistryError("UNSUPPORTED_SEMANTIC_CANDIDATE")
    required, optional = _FIELDS[kind]
    if not required <= values.keys() <= required | optional:
        raise RegistryError("INVALID_SEMANTIC_ATTRIBUTES")
    for field, value in values.items():
        if field in _SCHEMA_REFERENCE_SLOTS:
            if (not isinstance(value, dict) or value.keys() not in (_LOCAL_SCHEMA_REFERENCE, _QUALIFIED_SCHEMA_REFERENCE)
                    or any(not valid_name(item) and not (key == "version" and item == "")
                           for key, item in value.items())):
                raise RegistryError("INVALID_SEMANTIC_ATTRIBUTES")
        elif not (field == "version" and value == "") and not valid_name(value):
            raise RegistryError("INVALID_SEMANTIC_ATTRIBUTES")
    if "protocol" in required:
        protocols = {"rpc", "message", "schema"} if kind in {"reference", "representation"} else (
            {"rpc"} if kind == "invoke" else {"message"})
        if values["protocol"] not in protocols or ("operation" in values) != (values["protocol"] == "rpc"):
            raise RegistryError("INVALID_SEMANTIC_ATTRIBUTES")
    if kind == "representation" and values["form"] not in {"imported", "generated"}:
        raise RegistryError("INVALID_SEMANTIC_ATTRIBUTES")
    return values


@dataclass(frozen=True)
class SemanticVerifier:
    """Trusted host decoder of typed witnesses from authorized source documents."""

    identity: str
    version: str
    inspect: Callable


def review_semantics(reader, extraction, drafts, *, producer, verifier, ledger, actor, policy, provenance=None,
                     context_evidence=(), native_dependencies=None):
    """Bind typed candidates to independent witnesses and the existing extraction receipt."""
    scope = reader._scope
    target = (scope.enterprise, scope.repository_id, scope.commit)
    _authorize(actor, policy, "read_local_source", (*target, reader._binding.root))
    for permission in ("generate_candidates", "verify_candidates"):
        _authorize(actor, policy, permission, target)
    if (ledger.enterprise != scope.enterprise or not isinstance(verifier, SemanticVerifier)
            or not callable(verifier.inspect) or not all(valid_name(value) for value in
                                                         (producer, verifier.identity, verifier.version))
            or producer == verifier.identity):
        raise RegistryError("INDEPENDENT_VERIFICATION_REQUIRED")
    receipt = ledger.check_extraction(extraction, scope.repository_id)
    if (receipt["registryRevision"] != scope.registry_revision or receipt["commit"] != scope.commit
            or receipt["snapshotId"] != reader.snapshot_id):
        raise RegistryError("VERIFICATION_MISMATCH")
    if not isinstance(drafts, (list, tuple)) or len(drafts) > 64:
        raise RegistryError("INVALID_SEMANTIC_CANDIDATES")
    captured = extraction["acquisitionObservations"]
    records = captured["records"]
    proof = {**captured["evidence"], **extraction["evidence"]}
    credentials = reader._protected_values
    requested, evidence = {}, {}
    if not isinstance(context_evidence, (list, tuple)) or len(context_evidence) > 64:
        raise RegistryError("SEMANTIC_EVIDENCE_BUDGET")
    for key in context_evidence:
        if not isinstance(key, str) or key not in proof:
            raise RegistryError("SEMANTIC_OBSERVATION_UNAVAILABLE")
        evidence[key] = proof[key]
    for draft in drafts:
        if (not isinstance(draft, dict) or set(draft) not in ({"kind", "attributes", "observationIds"},
                {"kind", "attributes", "observationIds", "anchorObservationId"})):
            raise RegistryError("INVALID_SEMANTIC_CANDIDATE")
        kind = draft["kind"]
        attributes = _attributes(kind, draft["attributes"])
        reject_sensitive_intake(attributes, credentials)
        ids = draft["observationIds"]
        if (not isinstance(ids, list) or not 1 <= len(ids) <= 16
                or any(not isinstance(key, str) or key not in records for key in ids)):
            raise RegistryError("SEMANTIC_OBSERVATION_UNAVAILABLE")
        observation_ids = sorted(set(ids))
        anchor_id = draft.get("anchorObservationId", observation_ids[0] if len(observation_ids) == 1 else None)
        if anchor_id not in observation_ids:
            raise RegistryError("INVALID_SEMANTIC_ANCHOR")
        observations = [records[key] for key in observation_ids]
        if any(item["state"] != "OBSERVED" or not item["kind"].startswith("source.") for item in observations):
            raise RegistryError("UNRESOLVED_SEMANTIC_OBSERVATION")
        if any(origin["id"] == verifier.identity for item in observations for origin in item["producers"]):
            raise RegistryError("INDEPENDENT_VERIFICATION_REQUIRED")
        citations = sorted({key for item in observations for key in item["evidenceIds"]})
        if not citations or len(citations) > 16:
            raise RegistryError("SEMANTIC_EVIDENCE_BUDGET")
        for key in citations:
            evidence[key] = proof[key]
        anchor = records[anchor_id]["anchorEvidenceId"]
        if kind in {"implementation", "invoke", "publish", "subscribe", "representation", "symbol-equivalence"
                    } and evidence[anchor]["startLine"] is None:
            raise RegistryError("INVALID_SEMANTIC_ANCHOR")
        content = {"kind": kind, "attributes": attributes, "observationIds": observation_ids,
                   "anchorEvidenceId": anchor,
                   "occurrence": records[anchor_id]["occurrence"], "evidenceIds": citations}
        requested["semantic-candidate:" + _digest(content)] = content
    if len(evidence) > 64:
        raise RegistryError("SEMANTIC_EVIDENCE_BUDGET")
    documents = []
    size = 0
    for key, record in sorted(evidence.items()):
        text = EvidenceRegistry().read_verified(reader, record)
        size += len(text.encode("utf-8"))
        if size > 64 * 1024:
            raise RegistryError("SEMANTIC_EVIDENCE_BUDGET")
        documents.append({"evidenceId": key, "path": record["path"], "startLine": record["startLine"],
                          "endLine": record["endLine"], "text": text})
    witnessed = verifier.inspect(tuple(documents)) if documents else ()
    if not isinstance(witnessed, (list, tuple)) or len(witnessed) > 128:
        raise RegistryError("INVALID_SEMANTIC_WITNESS")
    witnesses = set()
    for item in witnessed:
        if not isinstance(item, dict) or item.keys() != {
                "kind", "attributes", "evidenceIds", "anchorEvidenceId", "occurrence"}:
            raise RegistryError("INVALID_SEMANTIC_WITNESS")
        citations = item["evidenceIds"]
        if (not isinstance(citations, (list, tuple)) or not 1 <= len(citations) <= 16
                or any(not isinstance(key, str) or key not in evidence for key in citations)
                or item["anchorEvidenceId"] not in citations or type(item["occurrence"]) is not int
                or not 0 <= item["occurrence"] <= 65535):
            raise RegistryError("INVALID_SEMANTIC_WITNESS")
        attributes = _attributes(item["kind"], item["attributes"])
        reject_sensitive_intake(attributes, credentials)
        witnesses.add(_digest((item["kind"], attributes, sorted(set(citations)),
                               item["anchorEvidenceId"], item["occurrence"])))
    candidates = []
    for identity, item in sorted(requested.items()):
        key = _digest((item["kind"], item["attributes"], item["evidenceIds"],
                       item["anchorEvidenceId"], item["occurrence"]))
        candidates.append({"id": identity, **item,
                           "outcome": "supported" if key in witnesses else "insufficient"})
    if native_dependencies is not None:
        evidence.update(native_dependencies(tuple(documents), candidates, len(evidence)))
    review = {"semanticSchema": 1, "repositoryId": scope.repository_id, "snapshotId": reader.snapshot_id,
              "extractionReceiptId": extraction["receiptId"], "producer": producer,
              "verifier": verifier.identity, "verifierVersion": verifier.version,
              "candidates": candidates, "evidence": evidence}
    if provenance is not None:
        review["verificationProvenance"] = provenance
    return {**review, "receiptId": ledger._record("semantic-review", {
        "repositoryId": scope.repository_id, "snapshotId": reader.snapshot_id,
        "extractionReceiptId": extraction["receiptId"], "reviewDigest": _digest(review),
    })}


def _id(prefix, *fields):
    return prefix + ":" + _digest(fields)


def asset_id(kind, repo, attributes):
    key = tuple(attributes[field] for field in ("namespace", "name", "version"))
    if kind == "operation":
        key = (*key, attributes["operation"])
    elif kind == "reference":
        key = (attributes["protocol"], attributes["serviceKey"], *key, attributes.get("operation", ""))
    return _id("semantic-" + kind, repo, *key)


def reference_key(values):
    return (values["protocol"], values["namespace"], values["name"], values["version"], values.get("operation", ""))


def target_key(concept):
    attrs = concept["properties"]
    proto = {"InterfaceOperation": "rpc", "MessageChannel": "message", "DataContract": "schema"}[concept["kind"]]
    return reference_key({**attrs, "protocol": proto})


def _select(attributes, fields):
    return {key: attributes[key] for key in fields if key in attributes}


def _shared_candidate(row):
    kind, attrs = row["kind"], row["attributes"]
    return (kind in {"representation", "symbol-equivalence"} or attrs.get("protocol") == "schema"
            or kind == "implementation" and "serviceKey" in attrs
            or any("serviceKey" in attrs.get(role, {}) for role in ("request", "response")))


def _position(record):
    return record["path"], record["startLine"], record["endLine"]


def project_review(review, make_assertion, *, module_owners=None, registered_modules=None,
                   legacy_symbols=None, legacy_evidence=None):
    """Project verified ownership and local assertions, with references for approved global binding."""
    repository = review["repositoryId"]
    candidates = [row for row in review["candidates"] if row["outcome"] == "supported"]
    provenance = review.get("verificationProvenance", {})
    grpc_targets = provenance.get("grpcImplementationTargets", {})
    consumer_targets = provenance.get("grpcConsumerTargets", {})
    schema_version = 2 if (module_owners or grpc_targets or consumer_targets
                           or any(_shared_candidate(row) for row in candidates)) else 1
    modules = sorted((module_owners or {}).items(), key=lambda row: (-len(PurePosixPath(row[0]).parts), row[0]))
    registered = sorted((registered_modules or {}).items(),
                        key=lambda row: (-len(PurePosixPath(row[0]).parts), row[0]))
    legacy_symbols, legacy_evidence = legacy_symbols or {}, legacy_evidence or {}
    nodes, edges = {}, {}
    gaps = {"SEMANTIC_WITNESS_INSUFFICIENT"} if len(candidates) != len(review["candidates"]) else set()
    gaps.update(provenance.get("grpcBindingGaps", {}).values())

    def anchor(row):
        return review["evidence"][row["anchorEvidenceId"]]

    def path_owner(path, owners):
        path = PurePosixPath(path)
        return next((module for scope, module in owners if scope == "." or PurePosixPath(scope) in path.parents),
                    repository)

    def top_owner(row):
        return path_owner(anchor(row)["path"], modules)

    approved_operations = {row["id"]: row for row in candidates if row["kind"] == "operation"}

    def consumer_proof(row):
        binding = consumer_targets[row["id"]]
        owner = path_owner(anchor(row)["path"], registered)
        target = approved_operations.get(binding["operationCandidateId"])
        if (target is None or owner == repository
                or any(path_owner(path, registered) != owner for path in binding["sourcePaths"])
                or path_owner(anchor(target)["path"], registered) != repository):
            gaps.add("GRPC_CONSUMER_OWNERSHIP_UNPROVED")
            return None
        return owner, sorted(set(row["evidenceIds"]) | set(target["evidenceIds"]))

    equivalences = {}
    for row in candidates:
        if row["kind"] == "symbol-equivalence":
            key = (*_position(anchor(row)), row["occurrence"], row["attributes"]["symbol"])
            equivalences.setdefault(key, {}).setdefault(row["attributes"]["legacySymbolId"], set()).update(
                row["evidenceIds"])

    def existing_symbol(row):
        record, label = anchor(row), row["attributes"]["symbol"]
        choices = equivalences.get((*_position(record), row["occurrence"], label), {})
        if len(choices) == 1:
            identity, = choices
            previous = legacy_symbols.get(identity, {})
            locations = [legacy_evidence.get(key, {}) for key in previous.get("evidenceIds", ())]
            if (previous.get("kind") == "CodeSymbol" and previous.get("ownerId") == top_owner(row)
                    and previous.get("properties", {}).get("symbol") == label
                    and locations and all(item.get("repositoryId") == repository
                                          and item.get("snapshotId") == review["snapshotId"]
                                          and item.get("path") == record["path"] for item in locations)
                    and any(item["startLine"] is None or
                            item["startLine"] <= record["startLine"] <= record["endLine"] <= item["endLine"]
                            for item in locations)):
                return identity, choices[identity]
        if choices:
            gaps.add("SYMBOL_EQUIVALENCE_UNRESOLVED")
        return None, ()

    def node(identity, kind, owner, props, proof, *, native=False):
        previous = nodes.get(identity)
        if previous and (previous["properties"] != props or previous["ownerId"] != owner):
            raise RegistryError("CONFLICTING_SEMANTIC_CANDIDATE")
        citations = sorted(set(proof) | set(previous["evidenceIds"] if previous else ()))
        nodes[identity] = {"id": identity, "kind": kind, "ownerId": owner, "contributionId": repository,
                           "name": props.get("operation", props.get("name", props.get("symbol", kind))),
                           "properties": props, "semanticSchema": schema_version, "evidenceIds": citations}
        if native or previous and previous.get("nativeRpcDependency") == 1:
            nodes[identity]["nativeRpcDependency"] = 1

    def edge(left, relation, right, proof, **extra):
        item = make_assertion(left, relation, right, contributionId=repository, semanticSchema=schema_version,
                              evidenceIds=proof, **extra)
        item["evidenceIds"] = sorted(set(proof) | set(edges.get(item["id"], {}).get("evidenceIds", ())))
        edges[item["id"]] = item

    def local_rpc_dependencies(row):
        locations = provenance.get("nativeRpcDependencies", {}).get(row["id"])
        if not locations:
            return ()
        attrs = row["attributes"]
        if (review["verifier"] != "independent-source"
                or "independent-source" not in provenance.get("witnessStrategies", {}).get(row["id"], ())
                or row["occurrence"] != 0 or attrs["version"] != ""
                or set(locations) != {"interface", "request", "response"}
                or any(attrs.get(slot, {}).keys() != _LOCAL_SCHEMA_REFERENCE
                       or attrs[slot]["version"] != "" for slot in _SCHEMA_REFERENCE_SLOTS)):
            raise RegistryError("VERIFICATION_MISMATCH")
        caller = anchor(row)
        owner = path_owner(caller["path"], registered)
        result = []
        for role, keys in locations.items():
            exact = review["evidence"].get(keys["evidenceId"], {})
            whole = review["evidence"].get(keys["witnessEvidenceId"], {})
            if (keys["witnessEvidenceId"] not in row["evidenceIds"]
                    or exact.get("path") != whole.get("path") or whole.get("startLine") is not None
                    or type(exact.get("startLine")) is not int or type(exact.get("endLine")) is not int
                    or not 1 <= exact["startLine"] <= exact["endLine"]
                    or any(record.get("snapshotId") != review["snapshotId"] or record.get("repositoryId") != repository
                           or record.get("kind") != "SOURCE_CODE" or record.get("verification") != "EVIDENCE_CHECKED"
                           for record in (exact, whole))
                    or role == "interface" and keys["witnessEvidenceId"] != row["anchorEvidenceId"]):
                raise RegistryError("VERIFICATION_MISMATCH")
            if (path_owner(exact["path"], registered) != owner
                    or path_owner(exact["path"], modules) != top_owner(row)):
                gaps.add("NATIVE_RPC_OWNERSHIP_UNPROVED")
                return ()
            attributes = {"namespace": attrs["namespace"], "name": attrs["name"], "version": ""}
            if role != "interface":
                attributes.update(attrs[role])
            result.append(("interface" if role == "interface" else "schema", attributes, keys["evidenceId"]))
        return result

    for row in candidates:
        kind, attrs = row["kind"], row["attributes"]
        if kind in {"interface", "schema", "channel", "reference"}:
            owner = repository if kind == "reference" else top_owner(row)
            identifier = asset_id(kind, owner, attrs)
            proof = row["evidenceIds"]
            if kind == "reference" and row["id"] in consumer_targets:
                checked = consumer_proof(row)
                if checked is None:
                    continue
                proof = checked[1]
            node(identifier, ASSETS[kind], owner, attrs, proof)
            if kind != "reference":
                edge(owner, "CONTAINS", identifier, row["evidenceIds"])

    native_v2 = provenance.get("nativeRpcDependencyVersion") == 2
    dependencies_by_operation = {}
    if native_v2:
        declarations = {}
        for row in approved_operations.values():
            technical_owner = top_owner(row)
            dependencies = {}
            for kind, attributes, citation in local_rpc_dependencies(row):
                target = asset_id(kind, technical_owner, attributes)
                dependencies[target] = citation
                declarations.setdefault(target, {})[citation] = (kind, technical_owner, attributes)
            dependencies_by_operation[row["id"]] = dependencies
        for target, choices in sorted(declarations.items()):
            if target in nodes:
                continue
            if len(choices) != 1:
                gaps.add("NATIVE_RPC_DECLARATION_AMBIGUOUS")
                continue
            (citation, (kind, technical_owner, attributes)), = choices.items()
            node(target, ASSETS[kind], technical_owner, attributes, [citation], native=True)
            edge(technical_owner, "CONTAINS", target, [citation], nativeRpcDependency=1)

    for row in candidates:
        if row["kind"] != "operation":
            continue
        attrs, proof = row["attributes"], row["evidenceIds"]
        technical_owner = top_owner(row)
        if not native_v2:
            # Historical sealed reviews retain their original projection.
            for kind, attributes, citation in local_rpc_dependencies(row):
                target = asset_id(kind, technical_owner, attributes)
                if target not in nodes:
                    dependency_proof = sorted({citation, *proof})
                    node(target, ASSETS[kind], technical_owner, attributes, dependency_proof, native=True)
                    edge(technical_owner, "CONTAINS", target, dependency_proof, nativeRpcDependency=1)
        own_dependencies = dependencies_by_operation.get(row["id"], {})
        owner = asset_id("interface", technical_owner, attrs)
        if owner not in nodes or (native_v2 and nodes[owner].get("nativeRpcDependency") == 1
                                  and owner not in own_dependencies):
            gaps.add("INTERFACE_DECLARATION_REQUIRED")
            continue
        identity = asset_id("operation", technical_owner, attrs)
        declared_owner = nodes[owner]
        native = declared_owner.get("nativeRpcDependency") == 1
        if native_v2:
            native = native or any(nodes.get(target, {}).get("nativeRpcDependency") == 1
                                   for target in own_dependencies)
            operation_proof = sorted({*proof, *own_dependencies.values()}) if native else proof
        else:
            operation_proof = sorted({*proof, *declared_owner["evidenceIds"]}) if native else proof
        node(identity, "InterfaceOperation", owner, _select(attrs, _KEY | {"operation"}), operation_proof, native=native)
        edge(owner, "DECLARES_OPERATION", identity, operation_proof,
             **({"nativeRpcDependency": 1} if native else {}))
        for field, relation in (("request", "REQUEST_SCHEMA"), ("response", "RESPONSE_SCHEMA")):
            if schema := attrs.get(field):
                target = (asset_id("reference", repository, {**schema, "protocol": "schema"}) if "serviceKey" in schema
                          else asset_id("schema", technical_owner, {**schema, "namespace": attrs["namespace"]}))
                if target in nodes and (not native_v2 or nodes[target].get("nativeRpcDependency") != 1
                                        or target in own_dependencies):
                    is_native = native or nodes[target].get("nativeRpcDependency") == 1
                    schema_proof = sorted({*operation_proof, *nodes[target]["evidenceIds"]}) if is_native else proof
                    edge(identity, relation, target, schema_proof,
                         **({"nativeRpcDependency": 1} if is_native else {}))
                else:
                    gaps.add("DATA_CONTRACT_DECLARATION_REQUIRED")
    for row in candidates:
        kind, attrs, proof = row["kind"], row["attributes"], row["evidenceIds"]
        if kind not in {"implementation", "invoke", "publish", "subscribe", "representation"}:
            continue
        owner = top_owner(row)
        if kind == "implementation" and (binding := grpc_targets.get(row["id"])):
            owner = path_owner(anchor(row)["path"], registered)
            operation = approved_operations.get(binding["operationCandidateId"])
            if (operation is None or owner == repository
                    or path_owner(binding["localDescriptorPath"], registered) != owner
                    or path_owner(anchor(operation)["path"], registered) != repository):
                gaps.add("GRPC_OWNERSHIP_UNPROVED")
                continue
            target = asset_id("operation", repository, operation["attributes"])
            proof = sorted(set(proof) | set(operation["evidenceIds"]))
        elif kind == "implementation":
            target = (asset_id("reference", repository, {**attrs, "protocol": "rpc"}) if "serviceKey" in attrs
                      else asset_id("operation", owner, attrs))
        else:
            target = asset_id("reference", repository, attrs)
            if kind == "invoke" and row["id"] in consumer_targets:
                checked = consumer_proof(row)
                if checked is None:
                    continue
                owner, proof = checked
        if target not in nodes:
            gaps.add("SEMANTIC_TARGET_DECLARATION_REQUIRED")
            continue
        position = anchor(row)
        symbol, equivalence_proof = existing_symbol(row)
        proof = sorted(set(proof) | set(equivalence_proof))
        if symbol is None:
            symbol = _id("semantic-symbol", owner, position["path"], attrs["symbol"])
            node(symbol, "CodeSymbol", owner, {"symbol": attrs["symbol"]}, proof)
            edge(owner, "CONTAINS", symbol, proof)
        if kind == "implementation":
            edge(symbol, "IMPLEMENTS_OPERATION", target, proof)
            continue
        if kind == "representation":
            edge(symbol, "IMPORTS_CONTRACT" if attrs["form"] == "imported" else "GENERATED_FROM_CONTRACT", target, proof)
            continue
        occurrence = _id("semantic-site", repository, position["path"], position["startLine"],
                         position["endLine"], row["occurrence"], kind, symbol, target)
        if kind == "invoke":
            node(occurrence, "Invocation", symbol, {"protocol": "rpc"}, proof)
            edge(symbol, "HAS_INVOCATION", occurrence, proof)
            edge(occurrence, "INVOKES", target, proof, callSite=occurrence)
        else:
            node(occurrence, "MessageInteraction", symbol, {"protocol": "message", "mode": kind}, proof)
            edge(symbol, "HAS_MESSAGE_INTERACTION", occurrence, proof)
            edge(occurrence, "PUBLISHES_TO" if kind == "publish" else "SUBSCRIBES_TO", target, proof)
    used = {key for item in (*nodes.values(), *edges.values()) for key in item["evidenceIds"]}
    return nodes, edges, {key: review["evidence"][key] for key in sorted(used)}, gaps
