"""Typed local interpretation and canonical projection for named interactions."""

from dataclasses import dataclass
import re
from typing import Callable

from kge_v5.evidence import EvidenceRegistry, Locator, reject_sensitive_intake
from kge_v5.registry import RegistryError, _authorize, _digest


SEMANTIC_VERSION = "1.1"
ASSETS = {"interface": "InterfaceContract", "operation": "InterfaceOperation",
          "schema": "DataContract", "channel": "MessageChannel", "reference": "ExternalReference"}
NEW_KINDS = frozenset({"InterfaceContract", "InterfaceOperation", "DataContract", "MessageChannel",
                       "MessageInteraction"})
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")
_KEY = frozenset({"namespace", "name", "version"})
_REFERENCE = _KEY | {"protocol", "serviceKey"}
_FIELDS = {
    "interface": (_KEY, frozenset()), "schema": (_KEY, frozenset()), "channel": (_KEY, frozenset()),
    "operation": (_KEY | {"operation"}, {"request", "response"}),
    "implementation": (_KEY | {"operation", "symbol"}, frozenset()),
    "reference": (_REFERENCE, {"operation"}),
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
        if field in {"request", "response"}:
            if (not isinstance(value, dict) or value.keys() != {"name", "version"}
                    or not valid_name(value["name"]) or (value["version"] != "" and not valid_name(value["version"]))):
                raise RegistryError("INVALID_SEMANTIC_ATTRIBUTES")
        elif not (field == "version" and value == "") and not valid_name(value):
            raise RegistryError("INVALID_SEMANTIC_ATTRIBUTES")
    if "protocol" in required:
        protocols = {"rpc", "message"} if kind == "reference" else (
            {"rpc"} if kind == "invoke" else {"message"})
        if values["protocol"] not in protocols or ("operation" in values) != (values["protocol"] == "rpc"):
            raise RegistryError("INVALID_SEMANTIC_ATTRIBUTES")
    return values


@dataclass(frozen=True)
class SemanticVerifier:
    """Trusted host decoder of typed witnesses from authorized source documents."""

    identity: str
    version: str
    inspect: Callable


def review_semantics(reader, extraction, drafts, *, producer, verifier, ledger, actor, policy):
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
        if kind in {"implementation", "invoke", "publish", "subscribe"} and evidence[anchor]["startLine"] is None:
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
        EvidenceRegistry().verify(reader, record)
        text = reader.read(Locator(record["path"], record["startLine"], record["endLine"]))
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
    review = {"semanticSchema": 1, "repositoryId": scope.repository_id, "snapshotId": reader.snapshot_id,
              "extractionReceiptId": extraction["receiptId"], "producer": producer,
              "verifier": verifier.identity, "verifierVersion": verifier.version,
              "candidates": candidates, "evidence": evidence}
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
    proto = "rpc" if concept["kind"] == "InterfaceOperation" else "message"
    return reference_key({**attrs, "protocol": proto})


def _select(attributes, fields):
    return {key: attributes[key] for key in fields if key in attributes}


def project_review(review, make_assertion):
    """Project verified local declarations and optionally linked local occurrences."""
    repository = review["repositoryId"]
    candidates = [row for row in review["candidates"] if row["outcome"] == "supported"]
    nodes, edges = {}, {}
    gaps = {"SEMANTIC_WITNESS_INSUFFICIENT"} if len(candidates) != len(review["candidates"]) else set()

    def node(identity, kind, owner, props, proof):
        previous = nodes.get(identity)
        if previous and (previous["properties"] != props or previous["ownerId"] != owner):
            raise RegistryError("CONFLICTING_SEMANTIC_CANDIDATE")
        citations = sorted(set(proof) | set(previous["evidenceIds"] if previous else ()))
        nodes[identity] = {"id": identity, "kind": kind, "ownerId": owner, "contributionId": repository,
                           "name": props.get("operation", props.get("name", props.get("symbol", kind))),
                           "properties": props, "semanticSchema": 1, "evidenceIds": citations}

    def edge(left, relation, right, proof, **extra):
        item = make_assertion(left, relation, right, contributionId=repository, semanticSchema=1,
                              evidenceIds=proof, **extra)
        item["evidenceIds"] = sorted(set(proof) | set(edges.get(item["id"], {}).get("evidenceIds", ())))
        edges[item["id"]] = item

    for row in candidates:
        kind, attrs = row["kind"], row["attributes"]
        if kind in {"interface", "schema", "channel", "reference"}:
            identifier = asset_id(kind, repository, attrs)
            node(identifier, ASSETS[kind], repository, attrs, row["evidenceIds"])
            if kind != "reference":
                edge(repository, "CONTAINS", identifier, row["evidenceIds"])
    for row in candidates:
        if row["kind"] != "operation":
            continue
        attrs, proof = row["attributes"], row["evidenceIds"]
        owner = asset_id("interface", repository, attrs)
        if owner not in nodes:
            gaps.add("INTERFACE_DECLARATION_REQUIRED")
            continue
        identity = asset_id("operation", repository, attrs)
        node(identity, "InterfaceOperation", owner, _select(attrs, _KEY | {"operation"}), proof)
        edge(owner, "DECLARES_OPERATION", identity, proof)
        for field, relation in (("request", "REQUEST_SCHEMA"), ("response", "RESPONSE_SCHEMA")):
            if schema := attrs.get(field):
                target = asset_id("schema", repository, {**schema, "namespace": attrs["namespace"]})
                if target in nodes:
                    edge(identity, relation, target, proof)
                else:
                    gaps.add("DATA_CONTRACT_DECLARATION_REQUIRED")
    for row in candidates:
        kind, attrs, proof = row["kind"], row["attributes"], row["evidenceIds"]
        if kind not in {"implementation", "invoke", "publish", "subscribe"}:
            continue
        target_kind = "operation" if kind == "implementation" else "reference"
        target = asset_id(target_kind, repository, attrs)
        if target not in nodes:
            gaps.add("SEMANTIC_TARGET_DECLARATION_REQUIRED")
            continue
        position = review["evidence"][row["anchorEvidenceId"]]
        symbol = _id("semantic-symbol", repository, position["path"], attrs["symbol"])
        node(symbol, "CodeSymbol", repository, {"symbol": attrs["symbol"]}, proof)
        edge(repository, "CONTAINS", symbol, proof)
        if kind == "implementation":
            edge(symbol, "IMPLEMENTS_OPERATION", target, proof)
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
