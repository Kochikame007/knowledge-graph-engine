"""Prepare and revalidate one reviewed direct HTTP occurrence."""

from kge_v5.acquisition.extraction import extract_snapshot
from kge_v5.graph.conditional_http import LITERAL_GET_RULE
from kge_v5.graph.reconcile import prepare_contribution, reconcile
from kge_v5.proof.direct_http_admission import admit_direct_angular_get, admit_spring_get_slots
from kge_v5.proof.guided_http import check_native_request, native_approval_records
from kge_v5.sources.evidence import reject_sensitive_intake
from kge_v5.sources.registry import RegistryError, _authorize, _digest, _load, independent_modules, repository_ownership


def prepare_direct_request(runtime, profile, session, ready, objective, *, actor, policy):
    ledger = runtime.store.verification_ledger
    registry = _load(runtime.onboarding.workspace, profile.enterprise)
    if (session != ready["sessionId"] or objective != profile.objective or not ready["readyForGeneration"]
            or ready["limits"] != {"maxFiles": profile.max_files, "timeout": profile.timeout}
            or {(job["repositoryId"], job["commit"]) for job in ready["jobs"]} != {profile.caller, profile.provider}
            or len(ready["jobs"]) != 2 or registry["revision"] != ready["registryRevision"]):
        raise RegistryError("PLAN_STALE")
    reject_sensitive_intake(objective, runtime.protected_values)
    exact = profile if profile is runtime.exact_native_http else None
    inputs = {}
    for job in ready["jobs"]:
        repo = job["repositoryId"]
        scope, binding = runtime.onboarding.resume(job["approvalId"], actor=actor, policy=policy)
        provider = repo == profile.provider[0]
        profile.authorize(scope, actor, policy, provider=provider)
        _authorize(actor, policy, "stage_change", (profile.enterprise, repo, scope.commit))
        if not exact:
            profile.check_checkout(scope, binding)
        reader = runtime.snapshot_reader(scope, binding, actor=actor, policy=policy, exact_profile=exact)
        explicit, apps, modules = repository_ownership(registry, repo)
        if (not explicit or apps or modules or independent_modules(registry, repo)
                or reader.snapshot_id != job["snapshotId"]
                or job.get("guidedHttpProfile") != profile.digest
                or exact and job.get("reviewedInventoryDigest") != exact.inventory_digest
                or _digest((str(binding.root.resolve()), binding.expected_origin)) != job["bindingDigest"]
                or len(reader.inventory["files"]) > profile.max_files or reader.inventory["truncated"]):
            raise RegistryError("GUIDED_HTTP_SCOPE_MISMATCH")
        inputs[repo] = reader, provider, exact.inventory_for(scope).content if exact else None

    extracts, contributions, usage = {}, {}, {}
    for repo, (reader, provider, paths) in inputs.items():
        baseline = extract_snapshot(reader, ledger=ledger, max_files=profile.max_files, paths=paths)
        proven = (admit_spring_get_slots(reader, baseline, ledger) if provider else
                  admit_direct_angular_get(reader, baseline, ledger, profile.caller_path))
        extracts[repo] = proven
        if exact:
            usage[repo] = reader.reviewed_usage()
        contributions[repo] = prepare_contribution(repo, None, proven, repository_scope=True, ledger=ledger)

    model = reconcile(registry, contributions, ledger=ledger)
    candidates = []
    for binding in model["bindings"].values():
        if binding.get("ruleVersion") != LITERAL_GET_RULE:
            continue
        reference = model["concepts"][binding["referenceId"]]
        if reference["properties"]["serviceKey"] != profile.service_key:
            continue
        operation = model["concepts"][binding["apiId"]]
        call = model["assertions"][binding["assertionId"]]
        if (call["contributionId"], operation["contributionId"]) != (profile.caller[0], profile.provider[0]):
            continue
        handlers = [row for row in model["assertions"].values()
                    if row["type"] == "HANDLED_BY" and row["from"] == operation["id"]]
        if len(handlers) != 1:
            raise RegistryError("HTTP_CALLER_UNPROVED")
        handler, = handlers
        citations = [{field: model["evidence"][key][field] for field in (
            "id", "repositoryId", "snapshotId", "path", "startLine", "endLine", "contentDigest")}
            for key in binding["evidenceIds"]]
        row = {"binding": binding, "callerRoute": reference["properties"]["path"],
               "providerRoute": operation["properties"]["path"],
               "caller": model["concepts"][call["from"]]["properties"]["symbol"],
               "handler": model["concepts"][handler["to"]]["properties"]["symbol"], "citations": citations}
        candidates.append({"id": "native-call:" + _digest(row), **row})
    if len(candidates) != 1:
        raise RegistryError("HTTP_CALLER_UNPROVED")
    request = {"mode": "native-operator-reviewed", "proofKind": profile.profile, "operator": actor, "sessionId": session,
               "objective": objective, "planDigest": ready["planDigest"], "readyDigest": _digest(ready),
               "baseRevision": ready["baseRevision"], "registryRevision": ready["registryRevision"],
               "profileDigest": profile.digest,
               "pins": [[job[key] for key in ("repositoryId", "commit", "approvalId", "bindingDigest", "snapshotId")]
                        for job in ready["jobs"]],
               "extractions": {repo: item["receiptId"] for repo, item in extracts.items()}, "candidates": candidates,
               **({"reviewedInventoryDigest": exact.inventory_digest, "contentUsage": usage} if exact else {})}
    return request, extracts


def check_direct_request(runtime, profile, current, approval_id, *, actor, policy):
    ledger = runtime.store.verification_ledger
    ready = current["readiness"]
    approval, stored = native_approval_records(ledger, approval_id)
    if (current.get("directNativeApproval", approval_id) != approval_id
            or stored.get("proofKind") != profile.profile or stored["sessionId"] != current["id"]
            or stored["planDigest"] != ready["planDigest"] or stored["profileDigest"] != profile.digest):
        raise RegistryError("APPROVAL_MISMATCH")
    _authorize(approval["reviewedBy"], policy, "approve_native_http_selection",
               (ledger.enterprise, stored["sessionId"], stored["planDigest"]))
    request, extracts = prepare_direct_request(runtime, profile, current["id"], ready, current["intake"]["objective"],
                                               actor=actor, policy=policy)
    candidate = check_native_request(ledger, approval, stored, request, policy=policy)
    audit = {"approvalId": approval_id, "requestId": approval["requestId"], "candidateId": candidate["id"]}
    for repo, row in current.get("completed", {}).items():
        contribution = row["contribution"]
        ledger.check_contribution(contribution)
        if (repo not in extracts or contribution.get("directNativeReview") != audit
                or extracts[repo]["receiptId"] not in contribution["extractionReceipts"]):
            raise RegistryError("VERIFICATION_MISMATCH")
    return audit, extracts, candidate["binding"]
