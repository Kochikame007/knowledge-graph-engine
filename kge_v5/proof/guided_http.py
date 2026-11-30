"""Trusted same-snapshot admission for the scoped guided HTTP qualification."""

from copy import deepcopy

from kge_v5.acquisition.investigation import investigation_producer
from kge_v5.acquisition.java_spring import spring_post_inventory
from kge_v5.observations import captured_fragment
from kge_v5.proof.angular_http_caller import prove_get_occurrence
from kge_v5.proof.commonjs_http_caller import prove_caller
from kge_v5.proof.commonjs_resolution import CommonJsTree
from kge_v5.sources.evidence import EvidenceRegistry, Locator
from kge_v5.sources.registry import RegistryError, _digest


def _role_witness(reader, result, profile, *, kind, attributes, path, lines):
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
            or claim["kind"] != kind or claim["attributes"] != attributes
            or not isinstance(claim["observationIds"], list)
            or not all(isinstance(key, str) for key in claim["observationIds"])
            or len(claim["observationIds"]) != len(approved)
            or set(claim["observationIds"]) != set(seen) or set(seen.values()) != set(approved)
            or not isinstance(claim["anchorObservationId"], str)):
        return None
    anchor = seen.get(claim["anchorObservationId"])
    if not anchor or anchor.path != path or not anchor.start_line <= lines[0] <= lines[1] <= anchor.end_line:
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
        witness = {"kind": "http-call", "attributes": {"method": "POST", "path": proof.target_path,
                   "serviceKey": proof.service}, "path": profile.modules[2], "lines": (proof.call_line, proof.call_line)}
        discovery = _role_witness(reader, generation, profile, **witness)
        verification = _role_witness(reader, verifier, profile, **witness)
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


def _angular_selection(result, path):
    claims = result.get("candidates", ())
    if result.get("status") != "AWAITING_VERIFICATION" or len(claims) != 1 or not isinstance(claims[0], dict):
        return None
    claim, = claims
    attrs = claim.get("attributes")
    if (not isinstance(attrs, dict) or set(attrs) != {"method", "firstLine", "lastLine"} or attrs["method"] != "GET"
            or type(attrs["firstLine"]) is not int or type(attrs["lastLine"]) is not int):
        return None
    anchors = [step["result"]["evidence"] for step in result["results"]
               if step["result"].get("observationId") == claim.get("anchorObservationId")
               and step["result"].get("kind") == "UNTRUSTED_SOURCE"]
    if len(anchors) != 1:
        return None
    anchor, = anchors
    if (anchor["path"] != path or not 1 <= attrs["firstLine"] <= attrs["lastLine"]
            <= anchor["endLine"] - anchor["startLine"] + 1):
        return None
    return attrs, (anchor["startLine"] + attrs["firstLine"] - 1, anchor["startLine"] + attrs["lastLine"] - 1)


def admit_angular_caller(reader, extraction, ledger, profile, investigations, independent, *, receipts, run_binding):
    """Seal one caller relation only when both roles independently cite the trusted call."""
    ledger.check_extraction(extraction, reader._scope.repository_id)
    reason = "INDEPENDENT_HTTP_WITNESS_REQUIRED"
    if len(investigations) != 1 or len(independent) != 1:
        return extraction, reason
    request, generation = investigations[0]
    verifier = independent.get((request["requirementId"], request["scope"]), {})
    call_path = profile.caller_path
    selection = _angular_selection(generation, call_path)
    if not selection or selection != _angular_selection(verifier, call_path):
        return extraction, reason
    attributes, selected_lines = selection
    for _, _, destination in profile.roles:
        reader.authorize(destination)
    if reader.inventory["truncated"]:
        return extraction, "HTTP_CALLER_UNPROVED"
    registry = EvidenceRegistry()
    try:
        proof = prove_get_occurrence(call_path, reader.read(Locator(call_path)), selected_lines)
        if not proof:
            return extraction, "HTTP_CALLER_UNPROVED"
        route, symbol, method_lines, call_lines = proof
        references = [fact for fact in extraction["candidates"] if fact.get("angularHttp") is True
                      and fact.get("method") == "GET" and fact.get("path") == route]
        if len(references) != 1:
            return extraction, "HTTP_CALLER_UNPROVED"
        reference, = references
        records = [extraction["evidence"][key] for key in reference["evidenceIds"]]
        if ({row["path"] for row in records} != set(profile.modules)
                or not any(row["path"] == call_path and (row["startLine"], row["endLine"]) == call_lines for row in records)):
            return extraction, "HTTP_CALLER_UNPROVED"
        for row in records:
            registry.read_verified(reader, row)
        witness = {"kind": "angular-http-call", "attributes": attributes, "path": call_path, "lines": method_lines}
        discovery = _role_witness(reader, generation, profile, **witness)
        verification = _role_witness(reader, verifier, profile, **witness)
        if not discovery or not verification:
            return extraction, reason
        for role, state in (("generation", generation), ("verification", verifier)):
            sealed = ledger._get("local-http-terminal", receipts.get(role))
            terminal = _digest((state["status"], state["reason"], state["candidates"]))
            if (sealed["runBinding"] != run_binding or sealed["role"] != role
                    or sealed["checkpointBinding"] != state["binding"] or sealed["terminalDigest"] != terminal):
                raise RegistryError("VERIFICATION_MISMATCH")
        caller = registry.record(reader, Locator(call_path, *method_lines))
    except RegistryError as error:
        if error.code not in {"EVIDENCE_CHANGED", "EVIDENCE_MISSING", "INVALID_LOCATOR", "UNSAFE_PATH"}:
            raise
        return extraction, "GUIDED_HTTP_EVIDENCE_MISMATCH"
    result = deepcopy(extraction)
    result["evidence"][caller["id"]] = caller
    result["candidates"].append({"kind": "call.observed", "method": "GET", "handler": symbol,
        "serviceKey": reference["serviceKey"], "path": reference["path"], "version": reference.get("version", ""),
        "callSite": f"{call_path}:angular-http:{call_lines[0]}", "callerEvidenceIds": [caller["id"]],
        "referenceEvidenceIds": list(reference["evidenceIds"]),
        "evidenceIds": sorted({caller["id"], *reference["evidenceIds"]}), "angularHttpCallerProof": True})
    result["guidedHttpProof"] = {"profileDigest": profile.digest, "kind": "angular-caller",
                                 "provider": list(profile.provider), "roles": [list(role) for role in profile.roles],
                                 "generationWitnessDigest": discovery, "verificationWitnessDigest": verification,
                                 "terminalReceipts": dict(receipts),
                                 "selectedCall": {"path": call_path, "startLine": call_lines[0], "endLine": call_lines[1],
                                                  "method": "GET", "snapshotId": reader.snapshot_id,
                                                  "route": route, "symbol": symbol}}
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
