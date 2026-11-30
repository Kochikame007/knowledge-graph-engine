"""Adaptive acquisition inside a reviewed guided repository job."""

from copy import deepcopy
from dataclasses import replace
from pathlib import PurePosixPath
from time import monotonic

from kge_v5.acquisition.adaptive import (
    AdaptiveBudget, AdaptiveReply, VERSION, acquisition_strategy, run_investigation,
)
from kge_v5.proof.adaptive_verification import (
    NATIVE_VERIFIER, needs_independent_review, review_adaptive, verifier_contract,
)
from kge_v5.proof.guided_http import adaptive_job_binding, admit_angular_caller, admit_caller
from kge_v5.agents import validate_role_declarations
from kge_v5.sources.evidence import reject_sensitive_intake
from kge_v5.providers.fixture_qualification import FixtureAttempts, ReportedUsage, fixture_usage_report
from kge_v5.providers.local_http_qualification import (AngularLocalHttpQualification, BYTES_PER_PACKET, CONTEXT,
                                                       PINNED_BLOB_BYTES, LocalHttpAttempts, LocalHttpQualification,
                                                       PetclinicRelevance)
from kge_v5.acquisition.ingestion_plan import publication_assessment
from kge_v5.acquisition.investigation import InvestigationTools, TOOL_VERSION
from kge_v5.sources.registry import RegistryError, _authorize, _digest
from kge_v5.semantic import valid_name
from kge_v5.providers.supervised_exchange import (
    ROLE_CALLS, RESERVED_TOKENS, SupervisedExchange, profile_digest, roles_for,
)


_JOB_LIMITS = {"modelCalls": 12, "toolCalls": 36, "sourceReads": 96, "sourceBytes": 768 * 1024,
               "candidates": 24, "reportedTokens": 48000}
_VERIFIER_TOOLS = frozenset({"list", "read", "search", "metadata", "require-source"})


def _job_metrics():
    return dict.fromkeys((*_JOB_LIMITS, "elapsedMs", "measuredCalls", "iterations", "promptTokens",
                         "completionTokens", "splitMeasuredCalls"), 0)


def _role_job_limits(fixture, exchange, adapter, max_calls):
    if exchange:
        return {**_JOB_LIMITS, "modelCalls": exchange.role_calls,
                "reportedTokens": exchange.role_calls * RESERVED_TOKENS}
    if not fixture:
        calls = min(_JOB_LIMITS["modelCalls"], max_calls)
        if adapter.adaptive_model_calls is not None:
            calls = min(calls, adapter.adaptive_model_calls)
        return {**_JOB_LIMITS, "modelCalls": calls}
    limits = fixture.profile.limits
    return {**_JOB_LIMITS, "modelCalls": limits.role_calls, "toolCalls": limits.role_tools,
            "sourceReads": limits.role_reads, "candidates": limits.role_candidates,
            "reportedTokens": limits.role_tokens}


def _fixture_usage(response):
    if not isinstance(response, AdaptiveReply):
        return None
    if type(response.total_tokens) is not int or response.total_tokens < 0:
        raise RegistryError("INVALID_TRANSPORT_USAGE")
    if (response.prompt_tokens, response.completion_tokens,
            response.cached_input_tokens, response.reasoning_output_tokens) == (None, None, None, None):
        return None
    usage = ReportedUsage(response.prompt_tokens, response.completion_tokens,
                          response.cached_input_tokens, response.reasoning_output_tokens)
    if response.total_tokens != usage.checked():
        raise RegistryError("INVALID_TRANSPORT_USAGE")
    return usage


def _fixture_invoke(fixture, factory, name, adapter, request):
    def launch(deadline, data):
        return factory.invocation(None, 1, deadline=deadline)(adapter, data)
    return fixture.invoke(name, request, launch, _fixture_usage)


def adaptive_contract():
    return {"version": VERSION, "toolVersion": TOOL_VERSION, "verifiers": verifier_contract(),
            "limits": _JOB_LIMITS.copy(), "verificationLimits": _JOB_LIMITS.copy(),
            "verificationTools": sorted(_VERIFIER_TOOLS)}


def adaptive_role(factory, profile, protected_values, name="generation"):
    if factory is None:
        raise RegistryError("MODEL_ADAPTER_REQUIRED")
    role = factory.role(profile, name)
    if (not valid_name(role.identity) or not valid_name(role.version) or role.identity in verifier_contract()
            or not isinstance(role.destination, str) or not role.destination.strip() or len(role.destination) > 256
            or not callable(role.run)
            or role.adaptive_model_calls is not None and (
                type(role.adaptive_model_calls) is not int or role.adaptive_model_calls != 2)):
        raise RegistryError("INVALID_MODEL_ADAPTER")
    reject_sensitive_intake(role.destination, protected_values)
    return role


def adaptive_verifier_role(factory, profile, planner, protected_values):
    if not factory.has_role(profile, "verification"):
        return None
    verifier = adaptive_role(factory, profile, protected_values, "verification")
    validate_role_declarations(planner, verifier, "v1r", protected_values)
    if (planner.destination == verifier.destination or planner.run == verifier.run
            or planner.fixture_only and planner.run_until == verifier.run_until):
        raise RegistryError("INDEPENDENT_VERIFICATION_REQUIRED")
    return verifier


def verification_capabilities(verifier):
    return {"deterministic": {"id": "static-registration", "status": "REQUIRES_REGISTRATION_EVIDENCE"},
            "independent": {"id": NATIVE_VERIFIER, "status": "AVAILABLE" if verifier else "UNCONFIGURED",
                            "kinds": verifier_contract()[NATIVE_VERIFIER]["kinds"]}}


def _verified_rows(job, graph, prior, actor, policy, enterprise):
    if not graph or not prior or not policy(actor, "query_knowledge", enterprise):
        return {}
    allowed = lambda kind, key: policy(actor, "query_" + kind, (enterprise, graph["revision"], key)) is True
    if not allowed("concept", job["repositoryId"]):
        return {}
    output = {}
    for row in publication_assessment(job, graph, prior):
        citations = row.get("evidenceIds", [])
        if row["observation"] == "VERIFIED_POSITIVE" and citations and all(allowed("evidence", key) for key in citations):
            if row["scopeId"] in graph["concepts"] and allowed("concept", row["scopeId"]):
                output[(row["requirementId"], row["path"])] = row
    return output


def _carry(review, contribution):
    """Reverify previously supported observations on the same pin when extending a typed contribution."""
    captures = contribution["acquisitionObservations"]
    evidence = {**captures["evidence"], **review["evidence"]}
    candidates, observations = [], {}
    for item in review["candidates"]:
        if item["outcome"] != "supported":
            continue
        for key in item["observationIds"]:
            record = captures["records"][key]
            observations[key] = {"kind": "UNTRUSTED_OBSERVATION", "id": key, "record": record,
                                 "evidence": [evidence[citation] for citation in record["evidenceIds"]]}
        anchor = next(key for key in item["observationIds"]
                      if observations[key]["record"]["anchorEvidenceId"] == item["anchorEvidenceId"]
                      and observations[key]["record"]["occurrence"] == item["occurrence"])
        candidates.append({"kind": item["kind"], "attributes": item["attributes"],
                           "observationIds": item["observationIds"], "anchorObservationId": anchor})
    return ({"requirementId": "retained-support", "category": "verification", "scope": "."},
            {"candidates": candidates, "results": [{"result": item} for item in observations.values()]})


def _assessment(row, review, verified_ids):
    selected = review.get("submissions", ())
    supported = sorted({key for key in selected if key in verified_ids})
    rejections = review.get("rejections", [])
    row.update(supported=len(supported), insufficient=len(set(selected) - set(supported)), rejections=rejections)
    if "independentWitnesses" in review:
        row["independentWitnesses"] = review["independentWitnesses"]
        row["unverified"] = [item for item in review["unverified"] if item["candidateId"] not in verified_ids]
    if review.get("unsupportedByNative") and not review.get("staticEvidenceObserved"):
        row["unsupportedByNative"] = review["unsupportedByNative"]
    if row["status"] == "AWAITING_VERIFICATION":
        if supported:
            row["status"] = "VERIFIED_AWAITING_PUBLICATION"
        elif rejections and all(item["reason"] == "UNSUPPORTED_SEMANTIC_CANDIDATE" for item in rejections):
            row["status"] = "UNSUPPORTED_INTERPRETATION"
        elif rejections and all(item["reason"] == "SEMANTIC_EVIDENCE_BUDGET" for item in rejections):
            row["status"] = "DEFERRED"
        else:
            row["status"] = "INSUFFICIENT_EVIDENCE"


def _verify_scopes(reader, investigations, verification_role, factory, base, remaining_seconds,
                   state, checkpoint, binding, boundaries, fixture, exchange, max_calls, http=None, local=None):
    """Run a second bounded investigation with only reviewed scope and its own tool feedback."""
    saved = state.setdefault("verificationScopes", {})
    results = {}
    used = _job_metrics()
    limits = _role_job_limits(fixture, exchange, verification_role, max_calls)
    first_read = not (fixture or exchange) and verification_role.adaptive_model_calls == 2
    angular = isinstance(http, AngularLocalHttpQualification)
    invoke = None
    if fixture:
        invoke = lambda data: _fixture_invoke(fixture, factory, "verification", verification_role, data)
    elif local:
        invoke = lambda data: local.invoke("verification", data, verification_role.run, local.envelope(data))
    elif not exchange:
        invoker = factory.invocation(max(0.01, remaining_seconds - sum(
            value["metrics"]["elapsedMs"] for value in saved.values()) / 1000), limits["modelCalls"])
        invoke = lambda data: invoker(verification_role, data)
    for request, _ in investigations:
        path = request["scope"]
        scope_key = (request["requirementId"], path)
        key = _digest(scope_key)
        remaining = {name: limit - used[name] for name, limit in limits.items()}
        seconds = base.duration_seconds if local else remaining_seconds - (used["elapsedMs"] + 999) // 1000
        if min(remaining.values()) <= 0 or seconds <= 0:
            results[scope_key] = {"status": "DEFERRED", "reason": "VERIFICATION_BUDGET_EXCEEDED",
                                  "results": [], "candidates": []}
            continue
        budget = replace(base, model_calls=min(base.model_calls, remaining["modelCalls"]),
                         tool_calls=min(base.tool_calls, remaining["toolCalls"]),
                         candidates=min(base.candidates, remaining["candidates"]),
                         reported_tokens=min(base.reported_tokens, remaining["reportedTokens"] + bool(fixture or exchange)),
                         duration_seconds=seconds)
        options = (exchange.tool_options(request["scopeId"]) if exchange else
                   http.options() if http else
                   {"allowed_tools": _VERIFIER_TOOLS, "allowed_paths": fixture.profile.paths if fixture else None})
        tools = InvestigationTools(reader, destination=verification_role.destination, root=path,
                                   max_reads=4 if local else min(32, remaining["sourceReads"]),
                                   max_bytes=PINNED_BLOB_BYTES if local else min(256 * 1024, remaining["sourceBytes"]),
                                   excluded_roots=_excluded_roots(path, boundaries), **options)
        scope = {field: request[field] for field in ("requirementId", "scope", "scopeId", "category", "format")}
        if local and local.approved_objective is not None:
            scope["objective"] = local.approved_objective
        if exchange:
            scope["samplePaths"] = sorted(path for path in tools.allowed_paths if tools._visible(path))
            if exchange.routes:
                scope["readExtents"] = exchange.read_extents(request["scopeId"])
        elif first_read:
            scope["samplePaths"] = [path for path in request["samplePaths"] if tools._visible(path)]
        if http:
            scope["samplePaths"] = sorted(http.modules)
            scope["readExtents"] = http.extents()

        def persist(record):
            saved[key] = record
            checkpoint(state)

        result = run_investigation(scope, tools, invoke, budget=budget,
                                   configuration=binding, resume=saved.get(key), checkpoint=persist, verification=True,
                                   on_plan=fixture.finish_plan if fixture else None, exchange=exchange,
                                   prefer_sample_reads=first_read, http_call="angular" if angular else http is not None,
                                   local_attempts=local)
        if fixture:
            fixture.require_open()
        if local:
            local.require_open()
        if exchange:
            exchange.require_open()
            if exchange.live and result["status"] != "AWAITING_VERIFICATION":
                raise RegistryError("SUPERVISED_ROUTE_INCOMPLETE")
        results[scope_key] = result
        for name, value in result["metrics"].items():
            used[name] += value
        used["candidates"] += len(result["candidates"])
    used["witnesses"] = used.pop("candidates")
    return results, {"metrics": used, "tokenMeasurement": "COMPLETE"
                     if used["modelCalls"] == used["measuredCalls"] else "UNAVAILABLE_OR_PARTIAL"}


def _excluded_roots(path, boundaries):
    return sorted(other for other in boundaries if other != path and other != "." and (
        path == "." or PurePosixPath(path) in PurePosixPath(other).parents))


def execute_adaptive_job(reader, extraction, job, *, factory, settings, objective, previous, prior, ledger,
                         actor, policy, resume, checkpoint, supervised=None, session=None, response=None,
                         trusted_usage=None, relay_authorize=None, relay_accept=None, relay_digest=None,
                         dispatch_authority=None, ready_plan=None):
    """Execute only assessed scopes. Whole-scope preflight and publication remain in GuidedSessions."""
    qualification = None
    if supervised:
        role, verifier_role = roles_for(supervised, reader._scope, actor, policy)
    else:
        role = adaptive_role(factory, settings["profile"], reader._protected_values)
        verifier_role = adaptive_verifier_role(factory, settings["profile"], role, reader._protected_values)
        qualification = factory.fixture_profile(settings["profile"])
    verifier_identity = [verifier_role.identity, verifier_role.version, verifier_role.destination] if verifier_role else None
    http = factory.guided_http_profile(settings["profile"]) if factory and not supervised else None
    angular = isinstance(http, AngularLocalHttpQualification)
    if job.get("guidedHttpProfile") != (http.digest if http else None):
        raise RegistryError("ADAPTIVE_CHECKPOINT_STALE")
    if http:
        http.authorize(reader._scope, actor, policy)
        if verifier_role is None:
            raise RegistryError("INDEPENDENT_VERIFICATION_REQUIRED")
        http.check_reads(reader)
    if job["adaptiveContract"] != adaptive_contract() or job["adaptivePlanner"] != [role.identity, role.version,
                                                                                    role.destination] or (
            job.get("adaptiveVerifier") != verifier_identity
            or job.get("fixtureQualification") != (qualification.digest if qualification else None)
            or job.get("supervisedExchange") != (profile_digest(supervised) if supervised else None)):
        raise RegistryError("ADAPTIVE_CHECKPOINT_STALE")
    reader.authorize(role.destination)
    if verifier_role:
        reader.authorize(verifier_role.destination)
    binding = adaptive_job_binding(reader, extraction, job, objective)
    dispatch = None
    if isinstance(http, PetclinicRelevance):
        if dispatch_authority is None or ready_plan is None:
            raise RegistryError("APPROVAL_REQUIRED")
        dispatch = dispatch_authority()
        if (dispatch["request"]["jobBinding"] != binding or dispatch["request"]["objective"] != objective
                or dispatch["request"]["extractionReceipt"] != extraction["receiptId"]
                or dispatch["request"]["readyDigest"] != _digest(ready_plan)):
            raise RegistryError("PETCLINIC_DISPATCH_STALE")
        binding = _digest((binding, dispatch["approvalId"]))
    if resume is not None and resume.get("binding") != binding:
        raise RegistryError("ADAPTIVE_CHECKPOINT_STALE")
    state = deepcopy(resume) if resume is not None else {"binding": binding, "scopes": {}}
    fixture = exchange = local = None
    if isinstance(http, LocalHttpQualification):
        def authorize_local(name):
            scope = reader._scope
            if dispatch is None:
                http.authorize_run(scope, actor, policy, session, binding)
            elif dispatch_authority() != dispatch:
                raise RegistryError("PETCLINIC_DISPATCH_STALE")
            for operation in ("generate_candidates", "verify_candidates"):
                _authorize(actor, policy, operation, (scope.enterprise, scope.repository_id, scope.commit))
            reader.authorize(role.destination if name == "generation" else verifier_role.destination)

        local = LocalHttpAttempts(http, state, checkpoint, session, settings["limits"]["timeoutSeconds"],
                                  authorize_local, reader._protected_values, ledger=ledger,
                                  approved_calls=dispatch["request"]["offeredCalls"] if dispatch else None,
                                  approved_objective=dispatch["request"]["objective"] if dispatch else None)
    if supervised:
        if not set(supervised["paths"]) <= {item["path"] for item in reader.inventory["files"]}:
            raise RegistryError("SUPERVISED_SCOPE_MISMATCH")
        def authorize_exchange(name):
            scope = reader._scope
            roles_for(supervised, scope, actor, policy)
            source = (scope.enterprise, scope.repository_id, scope.commit)
            for operation in ("generate_candidates", "verify_candidates"):
                _authorize(actor, policy, operation, source)
            reader.authorize(supervised["destinations"][name])

        exchange = SupervisedExchange(supervised, state, session, reader._scope.enterprise, response, trusted_usage,
                                      authorize_exchange, reader._protected_values, relay_authorize=relay_authorize,
                                      relay_accept=relay_accept, relay_digest=relay_digest)
        exchange.require_open()
    if qualification:
        qualification.authorize(reader._scope, actor, policy)
        if not set(qualification.paths) <= {item["path"] for item in reader.inventory["files"]}:
            raise RegistryError("FIXTURE_PROFILE_SCOPE_MISMATCH")
        fixture = FixtureAttempts(qualification, state, checkpoint, settings["limits"]["timeoutSeconds"])
        fixture.require_open()
    prior_review = (prior or {}).get("semanticReview") if (prior or {}).get("snapshotId") == reader.snapshot_id else None
    if prior_review:
        ledger.check_contribution(prior)
    reuse = ({} if http or (exchange and exchange.routes) else
             _verified_rows(job, previous.get("graph"), prior, actor, policy, reader._scope.enterprise))
    requirements = job.get("acquisition", {}).get("requirements", ())
    boundaries = {path for path, _ in job["technicalOwnership"][1]}
    boundaries.update(scope["path"] for item in requirements for scope in item["scopes"])
    limits = settings["limits"]
    base = AdaptiveBudget(duration_seconds=limits["timeoutSeconds"])
    if fixture:
        base = replace(base, reported_tokens=qualification.limits.role_tokens + 1,
                       duration_seconds=min(base.duration_seconds, qualification.limits.session_seconds))
    if exchange:
        base = replace(base, reported_tokens=ROLE_CALLS * RESERVED_TOKENS + 1, model_calls=ROLE_CALLS)
    if local:
        base = replace(base, reported_tokens=local.call_limit * CONTEXT + 1, model_calls=local.call_limit,
                       input_bytes=BYTES_PER_PACKET, output_bytes=BYTES_PER_PACKET, candidates=1, tool_calls=4)
    time_started = monotonic()
    used = _job_metrics()
    summaries, investigations = [], []
    invoker = None
    job_limits = _role_job_limits(fixture, exchange, role, limits["maxCalls"])
    first_read = not (fixture or exchange) and role.adaptive_model_calls == 2
    for item in requirements:
        category = item["requirement"]["category"]
        for scope in item["scopes"]:
            path = scope["path"]
            key = _digest((item["requirementId"], path))
            established = reuse.get((item["requirementId"], path))
            strategy = acquisition_strategy(item, scope, existing=bool(
                established and established["status"] == "VERIFIED_POSITIVE"), adaptive=True)
            if angular and strategy == "DETERMINISTIC":
                # Reference extraction cannot establish the independently witnessed caller method.
                strategy = "MODEL_ASSISTED"
            row = {"requirementId": item["requirementId"], "scope": path, "scopeId": scope["scopeId"],
                   "strategy": strategy, "completeness": "UNKNOWN", "status": strategy}
            summaries.append(row)
            if strategy != "MODEL_ASSISTED":
                row["status"] = {"REUSE_VERIFIED": "ESTABLISHED", "ADDITIONAL_SOURCE": "SOURCE_NOT_OBSERVED",
                                 "DEFER": "DEFERRED", "DETERMINISTIC": "DETERMINISTIC_INSPECTION"}[strategy]
                continue
            remaining = {name: limit - used[name] for name, limit in job_limits.items()}
            available_seconds = (base.duration_seconds if local else
                                 max(0, base.duration_seconds - (used["elapsedMs"] + 999) // 1000))
            if min(remaining.values()) <= 0 or not available_seconds:
                row.update(status="DEFERRED", reason="REPOSITORY_BUDGET_LIMIT")
                continue
            budget = replace(base, model_calls=min(base.model_calls, remaining["modelCalls"]),
                             tool_calls=min(base.tool_calls, remaining["toolCalls"]),
                             candidates=min(base.candidates, remaining["candidates"]),
                             reported_tokens=min(base.reported_tokens, remaining["reportedTokens"] + bool(fixture or exchange)),
                             duration_seconds=available_seconds)
            excluded = _excluded_roots(path, boundaries)
            options = (exchange.tool_options(scope["scopeId"]) if exchange else
                       http.options() if http else
                       {"allowed_tools": _VERIFIER_TOOLS, "allowed_paths": qualification.paths}
                       if fixture else {})
            tools = InvestigationTools(reader, destination=role.destination, root=path, excluded_roots=excluded,
                                       max_reads=4 if local else min(32, remaining["sourceReads"]),
                                       max_bytes=PINNED_BLOB_BYTES if local else min(256 * 1024, remaining["sourceBytes"]),
                                       extraction=extraction,
                                       ledger=ledger, verified=[known for (_, root), known in reuse.items() if root == path],
                                       **options)
            request = {"requirementId": item["requirementId"], "scope": path, "category": category,
                       **({"objective": objective} if dispatch or not angular else {}),
                       "required": item["required"], "scopeId": scope["scopeId"],
                       "samplePaths": [sample for sample in scope["samplePaths"] if tools._visible(sample)],
                       "capabilityReasons": scope["reasons"], "format": item["requirement"].get("format")}
            if exchange and exchange.routes:
                request["readExtents"] = exchange.read_extents(scope["scopeId"])
            if http:
                request["samplePaths"] = sorted(http.modules)
                request["readExtents"] = http.extents()

            def persist(record):
                state["scopes"][key] = record
                checkpoint(state)

            if not (fixture or exchange or local) and invoker is None:
                timeout = max(0.01, base.duration_seconds - sum(
                    value["metrics"]["elapsedMs"] for value in state["scopes"].values()) / 1000
                    - (monotonic() - time_started))
                invoker = factory.invocation(timeout, job_limits["modelCalls"])
            invoke = None
            if fixture:
                invoke = lambda data: _fixture_invoke(fixture, factory, "generation", role, data)
            elif local:
                invoke = lambda data: local.invoke("generation", data, role.run, local.envelope(data))
            elif not exchange:
                invoke = lambda data: invoker(role, data)
            result = run_investigation(request, tools, invoke, budget=budget,
                                       configuration=binding, resume=state["scopes"].get(key), checkpoint=persist,
                                       on_plan=fixture.finish_plan if fixture else None, exchange=exchange,
                                       prefer_sample_reads=first_read, http_call="angular" if angular else http is not None,
                                       local_attempts=local)
            if fixture:
                fixture.require_open()
            if local:
                local.require_open()
            if exchange:
                exchange.require_open()
                if exchange.live and result["status"] != "AWAITING_VERIFICATION":
                    raise RegistryError("SUPERVISED_ROUTE_INCOMPLETE")
            row.update(status=result["status"], reason=result.get("reason"), metrics=result["metrics"])
            if result["status"] in {"SOURCE_SCOPE_REQUIRED", "SOURCE_NOT_OBSERVED"}:
                row["requestedSource"] = result["results"][-1]["result"]["path"]
            for name, value in result["metrics"].items():
                used[name] += value
            used["candidates"] += len(result["candidates"])
            if result["status"] == "AWAITING_VERIFICATION":
                investigations.append((request, result))
    preserve = prior_review is not None
    verified = None
    verification_metrics = {"sourceReads": 0, "sourceBytes": 0}
    independent, independent_metrics = {}, {}
    fallback = [(request, result) for request, result in investigations
                if http or (exchange and exchange.routes) or needs_independent_review(reader, request, result)]
    fallback_keys = {(request["requirementId"], request["scope"]) for request, _ in fallback}
    if fallback and verifier_role:
        seconds = base.duration_seconds - (used["elapsedMs"] + 999) // 1000
        independent, independent_metrics = _verify_scopes(reader, fallback, verifier_role, factory, base, seconds,
                                                         state, checkpoint, binding, boundaries, fixture, exchange,
                                                         limits["maxCalls"], http=http, local=local)
    if exchange:
        exchange.require_finished()
    if http and investigations:
        reason = "GUIDED_HTTP_EXISTING_SEMANTIC_REVIEW" if prior_review is not None else None
        if not reason:
            if angular:
                receipts = {row["role"]: row["terminalReceipt"] for row in local.report()["attempts"]
                            if row.get("terminalReceipt")}
                if dispatch is not None and dispatch_authority() != dispatch:
                    raise RegistryError("PETCLINIC_DISPATCH_STALE")
                extraction, reason = admit_angular_caller(reader, extraction, ledger, http, investigations, independent,
                                                           receipts=receipts, run_binding=local.record["binding"],
                                                           **({"dispatch": dispatch} if dispatch is not None else {}))
            else:
                extraction, reason = admit_caller(reader, extraction, ledger, http, investigations, independent)
        for row in summaries:
            if row["status"] == "AWAITING_VERIFICATION":
                row.update(status="INSUFFICIENT_EVIDENCE" if reason else "VERIFIED_AWAITING_PUBLICATION",
                           reason=reason, supported=0 if reason else 1)
    elif investigations:
        can_carry = prior_review is None or prior_review["verifierVersion"] == verifier_contract().get(
            prior_review["verifier"], {}).get("version")
        if can_carry:
            batches = ([_carry(prior_review, prior)] if prior_review else []) + investigations
            reviewed_input, candidate_review, outcomes, verification_metrics = review_adaptive(
                reader, extraction, batches, producer=role.identity, ledger=ledger, actor=actor, policy=policy,
                independent=independent, model_role=verifier_role if independent else None)
            verified_ids = {item["id"] for item in (candidate_review or {}).get("candidates", ())
                            if item["outcome"] == "supported"}
            old_ids = {item["id"] for item in (prior_review or {}).get("candidates", ())
                       if item["outcome"] == "supported"}
            if old_ids <= verified_ids:
                extraction, verified, preserve = reviewed_input, candidate_review, False
                by_scope = {(item["requirementId"], item["scope"]): item for item in outcomes}
                for row in summaries:
                    key = (row["requirementId"], row["scope"])
                    if review := by_scope.get(key):
                        _assessment(row, review, verified_ids)
                        if (not row["supported"] and row.get("unsupportedByNative")
                                and row["unsupportedByNative"] == row["insufficient"]):
                            row["status"] = "INSUFFICIENT_VERIFICATION_CAPABILITY"
                        if key in fallback_keys:
                            result = independent.get(key, {})
                            row["verificationInvestigation"] = {"status": result.get("status", "UNCONFIGURED"),
                                                                "reason": result.get("reason")}
                            if not row["supported"]:
                                if result.get("status") == "DEFERRED":
                                    row["status"] = "DEFERRED"
                                elif result.get("status") in {"AUTHORIZATION_REQUIRED", "SOURCE_SCOPE_REQUIRED",
                                                               "SOURCE_NOT_OBSERVED", "UNSUPPORTED_INTERPRETATION"}:
                                    row["status"] = result["status"]
                                elif not verifier_role and not review.get("staticEvidenceObserved"):
                                    row["status"] = "INSUFFICIENT_VERIFICATION_CAPABILITY"
        if preserve:
            for row in summaries:
                if row["status"] == "AWAITING_VERIFICATION":
                    row.update(status="DEFERRED", reason="EXISTING_REVIEW_REQUIRES_COMPATIBLE_EXTENSION")
    if exchange and exchange.live and (len(summaries) != 3 or any(
            row["status"] != "VERIFIED_AWAITING_PUBLICATION" or row["insufficient"] for row in summaries)):
        raise RegistryError("SUPERVISED_ROUTE_INCOMPLETE")
    if dispatch is not None and extraction.get("guidedHttpProof", {}).get("mode") != "model-relevance-qualified":
        raise RegistryError("PETCLINIC_RELEVANCE_UNPROVED")
    return extraction, verified, preserve, {"planner": {"identity": role.identity, "version": role.version},
            "requirements": summaries, "metrics": used, "verificationMetrics": verification_metrics,
            **({"independentVerification": {"identity": verifier_identity, **independent_metrics}} if independent else {}),
            "tokenMeasurement": "COMPLETE" if used["modelCalls"] == used["measuredCalls"] else "UNAVAILABLE_OR_PARTIAL",
            "boundedRequirements": len(summaries), "completeness": "UNKNOWN",
            **({"localHttpUsage": local.report()} if local else {}),
            **({"fixtureUsage": fixture_usage_report(fixture.record)} if fixture else {})}
