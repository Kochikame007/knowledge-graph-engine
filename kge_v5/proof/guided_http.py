"""Trusted same-snapshot admission for the scoped guided HTTP qualification."""

from copy import deepcopy

from kge_v5.acquisition.investigation import investigation_producer
from kge_v5.acquisition.java_spring import spring_post_inventory
from kge_v5.observations import captured_fragment
from kge_v5.proof.commonjs_http_caller import prove_caller
from kge_v5.proof.commonjs_resolution import CommonJsTree
from kge_v5.sources.evidence import EvidenceRegistry, Locator
from kge_v5.sources.registry import RegistryError, _digest


def _role_witness(reader, result, profile, caller):
    if result.get("status") != "AWAITING_VERIFICATION" or len(result.get("candidates", ())) != 1:
        return None
    approved = profile.options()["approved_reads"]
    seen = {}
    registry = EvidenceRegistry()
    for step in result["results"]:
        observation = step["result"]
        if observation.get("kind") != "UNTRUSTED_SOURCE":
            continue
        record = observation["evidence"]
        location = Locator(record["path"], record["startLine"], record["endLine"])
        if approved.get(location) != (record["contentDigest"], len(observation["text"].encode())):
            return None
        identity, _ = captured_fragment(reader, record, investigation_producer())
        if observation["observationId"] != identity or registry.read_verified(reader, record) != observation["text"]:
            return None
        seen[identity] = location
    claim, = result["candidates"]
    if (not isinstance(claim, dict) or set(claim) != {"kind", "attributes", "observationIds", "anchorObservationId"}
            or claim["kind"] != "http-call"
            or claim["attributes"] != {"method": "POST", "path": caller.target_path, "serviceKey": caller.service}
            or not isinstance(claim["observationIds"], list)
            or not all(isinstance(key, str) for key in claim["observationIds"])
            or len(claim["observationIds"]) != len(approved)
            or set(claim["observationIds"]) != set(seen) or set(seen.values()) != set(approved)
            or not isinstance(claim["anchorObservationId"], str)):
        return None
    anchor = seen.get(claim["anchorObservationId"])
    if not anchor or anchor.path != profile.modules[2] or not anchor.start_line <= caller.call_line <= anchor.end_line:
        return None
    return _digest((claim, sorted(seen)))


def admit_caller(reader, extraction, ledger, profile, investigations, independent):
    if len(investigations) != 1 or len(independent) != 1:
        return extraction, "INDEPENDENT_HTTP_WITNESS_REQUIRED"
    request, generation = investigations[0]
    verifier = independent.get((request["requirementId"], request["scope"]), {})
    for _, _, destination in profile.roles:
        reader.authorize(destination)
    registry = EvidenceRegistry()
    records = [registry.record(reader, Locator(path)) for path in profile.modules]
    if reader.inventory["truncated"]:
        return extraction, "HTTP_CALLER_UNPROVED"
    documents = {record["path"]: registry.read_verified(reader, record) for record in records}
    proof = prove_caller(CommonJsTree(reader), documents, *profile.modules)
    if not proof:
        return extraction, "HTTP_CALLER_UNPROVED"
    try:
        discovery = _role_witness(reader, generation, profile, proof)
        verification = _role_witness(reader, verifier, profile, proof)
    except RegistryError as error:
        if error.code not in {"EVIDENCE_CHANGED", "EVIDENCE_MISSING", "INVALID_LOCATOR", "UNSAFE_PATH"}:
            raise
        return extraction, "GUIDED_HTTP_EVIDENCE_MISMATCH"
    if not discovery or not verification:
        return extraction, "INDEPENDENT_HTTP_WITNESS_REQUIRED"
    anchor = registry.record(reader, Locator(profile.modules[2], *proof.callback))
    records.append(anchor)
    result = deepcopy(extraction)
    result["evidence"].update({item["id"]: item for item in records})
    result["candidates"].append({
        "kind": "call.observed", "method": "POST", "handler": "POST " + proof.route, "serviceKey": proof.service,
        "path": proof.target_path, "callSite": f"{profile.modules[2]}:request-options:{proof.call_line}",
        "evidenceIds": sorted(item["id"] for item in records), "callerEvidenceIds": [anchor["id"]],
        "guidedHttpProof": True,
    })
    result["guidedHttpProof"] = {"profileDigest": profile.digest, "kind": "caller",
                                 "roles": [list(role) for role in profile.roles],
                                 "generationWitnessDigest": discovery, "verificationWitnessDigest": verification}
    result["receiptId"] = ledger._attest_extraction({key: value for key, value in result.items()
                                                     if key != "receiptId"}, reader._scope)
    return result, None


def admit_provider(reader, extraction, ledger, profile):
    candidates = [row for row in extraction["candidates"] if row.get("springPathlessPost")]
    files = [item for item in reader.inventory["files"] if item["path"].endswith(".java")]
    if (len(candidates) != 1 or reader.inventory["truncated"] or reader.inventory.get("excludedCount")
            or len(files) > 128 or sum(row["bytes"] for row in files) > 2 * 1024 * 1024):
        return extraction
    paths = []
    post = None
    for row in files:
        path = row["path"]
        inventory = spring_post_inventory(reader.read(Locator(path)))
        if inventory is None:
            return extraction
        has_mapping, post_count = inventory
        if has_mapping:
            paths.append(path)
        if post_count:
            if post_count != 1 or post is not None:
                return extraction
            post = path
    fact, = candidates
    source = {extraction["evidence"][key]["path"] for key in fact["evidenceIds"]}
    if post is None or source != {post}:
        return extraction
    registry = EvidenceRegistry()
    result = deepcopy(extraction)
    target = next(row for row in result["candidates"] if row.get("springPathlessPost"))
    target["implementationEvidenceIds"] = list(target["evidenceIds"])
    target["guidedHttpProof"] = True
    for path in sorted(set(paths) - source):
        record = registry.record(reader, Locator(path))
        result["evidence"][record["id"]] = record
        target["evidenceIds"].append(record["id"])
    target["evidenceIds"].sort()
    result["guidedHttpProof"] = {"profileDigest": profile.digest, "kind": "provider"}
    result["receiptId"] = ledger._attest_extraction({key: value for key, value in result.items()
                                                     if key != "receiptId"}, reader._scope)
    return result
