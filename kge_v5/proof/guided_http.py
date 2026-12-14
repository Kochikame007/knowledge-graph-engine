"""Trusted same-snapshot admission for the scoped guided HTTP qualification."""

from copy import deepcopy
from time import time

from kge_v5.acquisition.investigation import investigation_producer
from kge_v5.acquisition.java_spring import spring_post_inventory
from kge_v5.acquisition.observations import captured_fragment
from kge_v5.proof.angular_http_caller import enumerate_get_occurrences, prove_get_occurrence
from kge_v5.proof.commonjs_http_caller import prove_caller
from kge_v5.proof.commonjs_resolution import CommonJsTree
from kge_v5.providers.local_http_qualification import PetclinicRelevance, relevance_occurrences
from kge_v5.providers.local_http_prompt import DAEMON_DIGEST, MODEL_DIGEST, RUNNER_DIGEST, TEMPLATE_DIGEST
from kge_v5.sources.evidence import EvidenceRegistry, Locator, reject_sensitive_intake
from kge_v5.sources.registry import RegistryError, _authorize, _digest, _load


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


def _angular_reference(reader, extraction, registry, modules, route, call_lines):
    references = [fact for fact in extraction["candidates"] if fact.get("angularHttp") is True
                  and fact.get("method") == "GET" and fact.get("path") == route]
    if len(references) != 1:
        return None
    reference, = references
    records = [extraction["evidence"][key] for key in reference["evidenceIds"]]
    if ({row["path"] for row in records} != set(modules)
            or not any(row["path"] == modules[-1] and (row["startLine"], row["endLine"]) == call_lines
                       for row in records)):
        return None
    for row in records:
        registry.read_verified(reader, row)
    return reference


def admit_angular_caller(reader, extraction, ledger, profile, investigations, independent, *, receipts, run_binding,
                         dispatch=None):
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
        reference = _angular_reference(reader, extraction, registry, profile.modules, route, call_lines)
        if not reference:
            return extraction, "HTTP_CALLER_UNPROVED"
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
    audit = {
                                 "provider": list(profile.provider), "roles": [list(role) for role in profile.roles],
                                 "generationWitnessDigest": discovery, "verificationWitnessDigest": verification,
                                 "terminalReceipts": dict(receipts),
                                 "selectedCall": {"path": call_path, "startLine": call_lines[0], "endLine": call_lines[1],
                                                  "method": "GET", "snapshotId": reader.snapshot_id,
                                                  "route": route, "symbol": symbol}}
    audit.update(profileDigest=profile.digest, kind="angular-caller")
    if isinstance(profile, PetclinicRelevance):
        supported = [row for row in dispatch["request"]["nativeCandidates"] if
                     row["selectedCall"]["path"] == call_path and row["selectedCall"]["route"] == route
                     and row["selectedCall"]["symbol"] == symbol
                     and (row["selectedCall"]["startLine"], row["selectedCall"]["endLine"]) == call_lines
                     and row["evidenceIds"] == sorted({caller["id"], *reference["evidenceIds"]})]
        if len(supported) != 1:
            return extraction, "HTTP_CALLER_UNPROVED"
        audit.update(mode="model-relevance-qualified", selectionMapping=supported[0]["mapping"],
                     dispatchApproval=dispatch["approvalId"], dispatchRequest=dispatch["requestId"],
                     runBinding=run_binding)
    return _seal_angular_caller(reader, extraction, ledger, reference, caller, audit), None


def _seal_angular_caller(reader, extraction, ledger, reference, caller, audit):
    selected = audit["selectedCall"]
    result = deepcopy(extraction)
    result["evidence"][caller["id"]] = caller
    result["candidates"].append({"kind": "call.observed", "method": "GET", "handler": selected["symbol"],
        "serviceKey": reference["serviceKey"], "path": reference["path"], "version": reference.get("version", ""),
        "callSite": f"{selected['path']}:angular-http:{selected['startLine']}", "callerEvidenceIds": [caller["id"]],
        "referenceEvidenceIds": list(reference["evidenceIds"]),
        "evidenceIds": sorted({caller["id"], *reference["evidenceIds"]}), "angularHttpCallerProof": True})
    result["guidedHttpProof"] = audit
    result["receiptId"] = ledger._attest_extraction({key: value for key, value in result.items()
                                                     if key != "receiptId"}, reader._scope)
    return result


def _native_selection(reader, extraction, ledger, profile, *, session, ready, objective):
    """Reconstruct the selectable facts from the current trusted guided inputs."""
    scope = reader._scope
    actor, policy = reader._actor, reader._policy
    profile.authorize(scope, actor, policy)
    sealed = ledger.check_extraction(extraction, scope.repository_id)
    if (sealed["snapshotId"] != reader.snapshot_id or sealed["commit"] != scope.commit
            or sealed["registryRevision"] != scope.registry_revision or extraction.get("guidedHttpProof")):
        raise RegistryError("VERIFICATION_MISMATCH")
    jobs = ready["jobs"]
    caller_jobs = [row for row in jobs if row["repositoryId"] == scope.repository_id]
    if (len(jobs) != 2 or {(row["repositoryId"], row["commit"]) for row in jobs} != {profile.caller, profile.provider}
            or len(caller_jobs) != 1 or caller_jobs[0]["snapshotId"] != reader.snapshot_id
            or caller_jobs[0].get("guidedHttpProfile") != profile.digest
            or not isinstance(session, str) or not session
            or not isinstance(objective, str) or not objective.strip()):
        raise RegistryError("GUIDED_HTTP_SCOPE_MISMATCH")
    _authorize(actor, policy, "stage_change", (scope.enterprise, scope.repository_id, scope.commit))
    reject_sensitive_intake({"objective": objective}, reader._protected_values)
    if reader.inventory["truncated"]:
        raise RegistryError("HTTP_CALLER_UNPROVED")
    profile.check_reads(reader)
    registry = EvidenceRegistry()
    mapping_rows = _load(reader._workspace, scope.enterprise).get("providerMappings", ())
    call_path = profile.modules[-1]
    candidates, inputs = [], {}
    for route, symbol, method_lines, call_lines in enumerate_get_occurrences(call_path, reader.read(Locator(call_path))):
        if not any(location.path == call_path and location.start_line <= method_lines[0] <= method_lines[1]
                   <= location.end_line for location, _, _ in profile.reads):
            continue
        reference = _angular_reference(reader, extraction, registry, profile.modules, route, call_lines)
        if not reference:
            continue
        mappings = [row for row in mapping_rows if row["serviceKey"] == reference["serviceKey"]
                    and row.get("protocol") is None and row.get("namespace") is None]
        if (len(mappings) != 1 or mappings[0].get("repositoryId") != profile.provider[0]
                or not mappings[0].get("approvalId")):
            continue
        caller = registry.record(reader, Locator(call_path, *method_lines))
        selected = {"path": call_path, "startLine": call_lines[0], "endLine": call_lines[1],
                    "method": "GET", "snapshotId": reader.snapshot_id, "route": route, "symbol": symbol,
                    "version": reference.get("version", "")}
        records = {key: extraction["evidence"][key] for key in reference["evidenceIds"]}
        records[caller["id"]] = caller
        citations = [{field: records[key][field] for field in ("id", "path", "startLine", "endLine", "contentDigest")}
                     for key in sorted(records)]
        candidate = {"selectedCall": selected, "evidenceIds": sorted(records), "citations": citations,
                     "mapping": mappings[0]}
        key = "native-call:" + _digest(candidate)
        candidates.append({"id": key, **candidate})
        inputs[key] = (reference, caller)
    request = {"mode": "native-operator-reviewed", "operator": actor, "sessionId": session,
               "objective": objective, "planDigest": ready["planDigest"], "readyDigest": _digest(ready),
               "baseRevision": ready["baseRevision"], "extractionReceipt": extraction["receiptId"],
               "profileDigest": profile.digest, "registryRevision": scope.registry_revision,
               "pins": [[row["repositoryId"], row["commit"], row["approvalId"], row["bindingDigest"]] for row in jobs],
               "candidates": candidates}
    return request, inputs


def prepare_angular_native_selection(reader, extraction, ledger, profile, **context):
    request, _ = _native_selection(reader, extraction, ledger, profile, **context)
    return record_native_request(ledger, request)


def record_native_request(ledger, request):
    key = ledger._record("native-call-request", request)
    return {"id": key, "digest": key.removeprefix("native-call-request:"), **request}


def review_angular_native_selection(ledger, request_id, *, actor, policy):
    request = ledger._get("native-call-request", request_id)
    _authorize(actor, policy, "review_native_http_selection",
               (ledger.enterprise, request["sessionId"], request["planDigest"]))
    return {"id": request_id, "digest": request_id.removeprefix("native-call-request:"), **request}


def approve_angular_native_selection(ledger, request_id, reviewed_digest, candidate_id, *, actor, policy):
    request = ledger._get("native-call-request", request_id)
    _authorize(actor, policy, "approve_native_http_selection",
               (ledger.enterprise, request["sessionId"], request["planDigest"]))
    if actor == request["operator"]:
        raise RegistryError("SELF_APPROVAL")
    if (reviewed_digest != request_id.removeprefix("native-call-request:")
            or candidate_id not in {row["id"] for row in request["candidates"]}):
        raise RegistryError("APPROVAL_MISMATCH")
    return ledger._record("native-call-approval", {"requestId": request_id, "candidateId": candidate_id,
                                                   "reviewedBy": actor})


def admit_angular_native_selection(reader, extraction, ledger, profile, *, approval_id, **context):
    """Apply only the exact reviewed selection, re-proved against current evidence."""
    approval, stored = native_approval_records(ledger, approval_id)
    request, inputs = _native_selection(reader, extraction, ledger, profile, **context)
    selected = check_native_request(ledger, approval, stored, request, policy=reader._policy)
    reference, caller = inputs[selected["id"]]
    audit = {"kind": "angular-caller", "mode": request["mode"], "provider": list(profile.provider),
             "profileDigest": profile.digest, "selectedCall": selected["selectedCall"],
             "selectionMapping": selected["mapping"],
             "selectionRequest": approval["requestId"], "selectionApproval": approval_id}
    return _seal_angular_caller(reader, extraction, ledger, reference, caller, audit)


def native_approval_records(ledger, approval_id):
    approval = ledger._get("native-call-approval", approval_id)
    return approval, ledger._get("native-call-request", approval["requestId"])


def check_native_request(ledger, approval, stored, request, *, policy):
    metadata = {"schemaVersion": stored["schemaVersion"], "enterpriseId": ledger.enterprise}
    selected = next((row for row in request["candidates"] if row["id"] == approval["candidateId"]), None)
    if stored != {**metadata, **request} or selected is None or approval["reviewedBy"] == request["operator"]:
        raise RegistryError("APPROVAL_MISMATCH")
    _authorize(approval["reviewedBy"], policy, "approve_native_http_selection",
               (ledger.enterprise, request["sessionId"], request["planDigest"]))
    return selected


def adaptive_job_binding(reader, extraction, job, objective):
    return _digest((job, objective, extraction["receiptId"], reader._scope.registry_revision,
                    sorted(set(reader._protected_values))))


def relevance_dispatch_request(reader, extraction, ledger, profile, *, session, ready, objective):
    if not isinstance(profile, PetclinicRelevance) or session != profile.session_id or time() >= profile.expires:
        raise RegistryError("PETCLINIC_DISPATCH_STALE")
    native, _ = _native_selection(reader, extraction, ledger, profile, session=session, ready=ready, objective=objective)
    job, = [row for row in ready["jobs"] if row.get("petclinicRelevance")]
    anchor, = [location for location, _, _ in profile.reads if location.path == profile.caller_path]
    choices = relevance_occurrences(anchor.path, reader.read(anchor))
    offered = [{"route": route, "path": anchor.path, "method": "GET",
                "startLine": anchor.start_line + first - 1, "endLine": anchor.start_line + last - 1}
               for (first, last), route in choices]
    if not native["candidates"] or any(not any(all(row["selectedCall"][key] == value for key, value in choice.items())
                for choice in offered) for row in native["candidates"]):
        raise RegistryError("PETCLINIC_RELEVANCE_AMBIGUOUS")
    return {**{key: value for key, value in native.items() if key not in {"mode", "candidates"}},
            "mode": "model-relevance", "nativeCandidates": native["candidates"], "offeredCalls": offered,
            "jobBinding": adaptive_job_binding(reader, extraction, job, objective), "expires": profile.expires,
            "runId": profile.run_id, "runtimeDigest": profile.runtime_digest, "deploymentDigest": profile.deployment_digest,
            "endpoint": list(profile.endpoint), "roles": [list(role) for role in profile.roles], "extents": profile.extents(),
            "provider": {"version": "0.40.16", "daemonDigest": DAEMON_DIGEST, "runnerDigest": RUNNER_DIGEST,
                         "modelDigest": MODEL_DIGEST, "templateDigest": TEMPLATE_DIGEST}}


def review_relevance_dispatch(ledger, request_id, *, actor, policy):
    request = ledger._get("petclinic-dispatch-request", request_id)
    _authorize(actor, policy, "review_petclinic_dispatch", (ledger.enterprise, request["sessionId"], request["planDigest"]))
    return {"id": request_id, "digest": request_id.removeprefix("petclinic-dispatch-request:"), **request}


def approve_relevance_dispatch(ledger, request_id, digest, *, actor, policy):
    request = ledger._get("petclinic-dispatch-request", request_id)
    _authorize(actor, policy, "approve_petclinic_dispatch", (ledger.enterprise, request["sessionId"], request["planDigest"]))
    if actor == request["operator"]:
        raise RegistryError("SELF_APPROVAL")
    if digest != request_id.removeprefix("petclinic-dispatch-request:"):
        raise RegistryError("APPROVAL_MISMATCH")
    if time() >= request["expires"]:
        raise RegistryError("PETCLINIC_DISPATCH_STALE")
    return ledger._record("petclinic-dispatch-approval", {"requestId": request_id, "reviewedBy": actor})


def check_relevance_dispatch(ledger, approval_id, *, actor, policy, session, ready, profile):
    approval = ledger._get("petclinic-dispatch-approval", approval_id)
    request = ledger._get("petclinic-dispatch-request", approval["requestId"])
    if (not isinstance(profile, PetclinicRelevance) or request["mode"] != "model-relevance"
            or request["operator"] != actor or approval["reviewedBy"] == actor or session != request["sessionId"]
            or request["readyDigest"] != _digest(ready) or request["planDigest"] != ready["planDigest"]
            or request["profileDigest"] != profile.digest or time() >= min(profile.expires, request["expires"])):
        raise RegistryError("PETCLINIC_DISPATCH_STALE")
    _authorize(approval["reviewedBy"], policy, "approve_petclinic_dispatch", (ledger.enterprise, session, ready["planDigest"]))
    return {"requestId": approval["requestId"], "approvalId": approval_id, "request": request}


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
