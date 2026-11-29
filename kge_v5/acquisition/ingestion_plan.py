"""Deterministic ingestion records and advisory acquisition requirements."""

from pathlib import PurePosixPath
import re

from kge_v5.sources import structure
from kge_v5.graph.ontology import binding_target
from kge_v5.sources.registry import RegistryError, _authorize, _digest, _load, _valid_id
from kge_v5.sources.source import SourceScope


def plan_ingestion(workspace, enterprise, scopes, *, actor, policy, settings=None):
    """Preview one job per approved repository at the current registry revision."""
    _authorize(actor, policy, "plan_ingestion", enterprise)
    registry = _load(workspace, enterprise)
    revision = registry["revision"]
    known = {entry["id"] for entry in registry["repositories"]}
    by_repository = {}
    for scope in scopes:
        if not isinstance(scope, SourceScope):
            raise RegistryError("SOURCE_SCOPE_REQUIRED")
        if (scope.enterprise != enterprise or scope.registry_revision != revision
                or scope.repository_id not in known):
            raise RegistryError("INVALID_SCOPE")
        _authorize(actor, policy, "queue_approved_source",
                   (enterprise, scope.repository_id, scope.commit))
        if by_repository.setdefault(scope.repository_id, scope.commit) != scope.commit:
            raise RegistryError("JOB_CONFLICT")
    jobs = [
        {"repositoryId": repository, "commit": commit}
        for repository, commit in sorted(by_repository.items())
    ]
    payload = {"enterpriseId": enterprise, "registryRevision": revision, "jobs": jobs}
    if settings is not None:
        if settings["refreshFrom"].keys() - by_repository.keys():
            raise RegistryError("INVALID_SCOPE")
        payload["settings"] = settings
    return {"id": "plan:" + _digest(payload), **payload,
            "jobs": [{**job, "state": "QUEUED", "attempt": 0} for job in jobs]}


_REQUEST_CATEGORIES = {"api", "call", "resolution", "verification", "runtime",
                       "structure", "build", "configuration", "delivery"}
_SCOPE_LIMIT = 64
_ARCHITECTURE_PROFILE = ("structure", "api", "resolution", "build", "configuration", "delivery")
DEFAULT_ASSESSMENT_BATCH_SIZE = 16
GUIDED_REPOSITORY_LIMIT = 100
_EXPLICIT_REQUIREMENTS_PER_REPOSITORY = 16
_IRRELEVANT_API_SUFFIXES = {".md", ".rst", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".css"}


def interpret_objective(intake, reviewed=None):
    """Bind reviewed intent to the complete requested scope."""
    objective = intake.get("objective")
    if not isinstance(objective, str) or not objective.strip() or intake["operation"] == "EXPLORE":
        if reviewed is not None:
            raise RegistryError("OBJECTIVE_REVIEW_MISMATCH")
        return None, ()
    normalized = " ".join(objective.casefold().split()) if len(objective) <= 512 else None
    objective_id = "objective:" + _digest(normalized if normalized is not None else objective)
    assessment = {"id": objective_id}
    repos = sorted(item["repositoryId"] for item in intake.get("sources", ()))
    if "knowledgeRequirements" in intake:
        if reviewed is not None:
            raise RegistryError("OBJECTIVE_REVIEW_MISMATCH")
        rows = intake["knowledgeRequirements"]
        return {**assessment, "status": "EXPLICIT", "repositoryIds": repos,
                "intentDigest": _digest((objective_id, repos, rows))}, rows
    if normalized not in {"repository architecture", "describe repository architecture",
                          "document repository architecture"}:
        if reviewed is not None:
            raise RegistryError("OBJECTIVE_REVIEW_MISMATCH")
        return {**assessment, "status": "UNRESOLVED", "reason": "USE_EXPLICIT_REQUIREMENTS"}, ()
    proposal = {**assessment, "profile": "repository-architecture", "version": 1,
                "repositoryIds": repos, "categories": list(_ARCHITECTURE_PROFILE)}
    digest = _digest(proposal)
    if reviewed is not None and (not repos or reviewed != digest):
        raise RegistryError("OBJECTIVE_REVIEW_MISMATCH")
    requirements = [{"repositoryId": repo, "category": category, "required": True}
                    for repo in repos for category in _ARCHITECTURE_PROFILE] if reviewed else ()
    return {**proposal, "reviewDigest": digest, "status": "REVIEWED" if reviewed else "PROPOSED"}, requirements


def acquisition_requirements(rows, repositories):
    """Validate bounded intent. A requirement never changes authorized source scope."""
    if not isinstance(rows, list) or len(rows) > GUIDED_REPOSITORY_LIMIT * _EXPLICIT_REQUIREMENTS_PER_REPOSITORY:
        raise RegistryError("INVALID_KNOWLEDGE_REQUIREMENTS")
    normalized = {}
    counts = {}
    for row in rows:
        if (not isinstance(row, dict) or row.keys() - {"category", "repositoryId", "scopeId", "format",
                                                      "required", "deferred"}
                or not isinstance(row.get("category"), str) or row["category"] not in _REQUEST_CATEGORIES
                or any(type(row[name]) is not bool for name in ("required", "deferred") if name in row)
                or not _valid_id(row.get("repositoryId"), "repo")
                or len(row["repositoryId"]) > 160):
            raise RegistryError("INVALID_KNOWLEDGE_REQUIREMENTS")
        repo = row["repositoryId"]
        if repo not in repositories:
            raise RegistryError("OUTSIDE_REQUESTED_SCOPE")
        if "scopeId" in row and (not any(_valid_id(row["scopeId"], prefix) for prefix in
                                      ("repo", "app", "module", "structure-candidate"))
                                 or len(row["scopeId"]) > 160):
            raise RegistryError("INVALID_KNOWLEDGE_REQUIREMENTS")
        if "format" in row and (not isinstance(row["format"], str)
                                 or not re.fullmatch(r"\.[a-z0-9][a-z0-9_-]{0,15}", row["format"])):
            raise RegistryError("INVALID_KNOWLEDGE_REQUIREMENTS")
        key = requirement_id(None, row)
        if key in normalized and _disposition(row) != _disposition(normalized[key]):
            raise RegistryError("CONFLICTING_KNOWLEDGE_REQUIREMENTS")
        if key not in normalized:
            counts[repo] = counts.get(repo, 0) + 1
            if counts[repo] > _EXPLICIT_REQUIREMENTS_PER_REPOSITORY:
                raise RegistryError("INVALID_KNOWLEDGE_REQUIREMENTS")
        normalized[key] = min((row, normalized.get(key, row)), key=_digest)
    return [normalized[key] for key in sorted(normalized)]


def _disposition(requirement):
    return {"required": requirement.get("required", True), "deferred": requirement.get("deferred", False)}


def requirement_id(objective_id, requirement):
    fields = {name: requirement[name] for name in ("category", "repositoryId", "scopeId", "format")
              if name in requirement}
    if fields.get("scopeId") == fields["repositoryId"]:
        del fields["scopeId"]
    return "requirement:" + _digest((objective_id, fields))


def _acquisition_scopes(reader, registry, ownership):
    observed = structure.discover(reader, registry)
    repo = reader.inventory["repositoryId"]
    decisions = {}
    for approval in registry.get("approvals", {}).values():
        review = approval.get("structuralReview")
        if review and review["snapshotId"] == observed["snapshotId"]:
            decisions.update(review["decisions"])
    scopes = {".": {"scopeId": repo, "path": ".", "structureStatus": "REPOSITORY"}}
    targets = {repo: set()}
    for row in observed["candidates"]:
        path, candidate = row["path"], row["id"]
        module = row["ownership"].get("moduleId") if row["resolution"] == "EXISTING_MATCH" else None
        disposition = decisions.get(candidate)
        status = ("APPROVED" if module else
                  {"REJECT": "REJECTED", "DEFER": "DEFERRED"}.get(disposition, row["resolution"]))
        scope = {"scopeId": module or candidate, "candidateId": candidate, "path": path,
                 "structureStatus": status, "evidenceStatus": row["evidenceStatus"],
                 "currentStructuralProof": bool(module and row["evidenceStatus"] == "CURRENT"
                                                and (row.get("deployableDeclaration")
                                                     or row.get("independentDeclaration")))}
        scopes[path] = scope
        targets[candidate] = {path}
        if module:
            targets[module] = {path}
            if app := row["ownership"].get("applicationId"):
                targets.setdefault(app, set()).add(path)
    for row in registry["modules"]:
        if row["repositoryId"] != repo or "sourcePath" not in row:
            continue
        path = row["sourcePath"]
        existing = scopes.get(path, {})
        scopes[path] = {**existing, "scopeId": row["id"], "path": path, "structureStatus": "APPROVED"}
        targets[row["id"]] = {path}
        if app := row.get("applicationId"):
            targets.setdefault(app, set()).add(path)
    for app in ownership[0]:
        targets.setdefault(app, {"."})
    targets[repo] = set(scopes)
    return scopes, targets, observed


def _mechanisms(category, matching, roles, structure_observed):
    if category == "structure":
        return [structure_observed["mechanism"]], [], ["REGISTRY_REVIEW_REQUIRED"]
    matching = [adapter for adapter in matching if adapter.available]
    if category in {"call", "resolution"}:
        adapters = [adapter for adapter in matching if adapter.outbound_references]
        stages = ["STATIC_REFERENCE"]
        if category == "resolution":
            stages.append("APPROVED_PROVIDER_MAPPING_AND_EXACT_INTERFACE")
        reasons = ["STATIC_HTTP_SUBSET_ONLY"]
    elif category == "verification":
        adapters = [adapter for adapter in matching if "api" in adapter.categories and roles]
        stages = ["INDEPENDENT_SOURCE_REVIEW"]
        reasons = ["REVIEW_RECEIPT_REQUIRED"] if roles else ["COMBINED_MODE_REQUIRED"]
    elif category == "runtime":
        return [], [], ["NO_RUNTIME_ACQUISITION_MECHANISM"]
    else:
        adapters = [adapter for adapter in matching if category in adapter.categories]
        stages = ["STATIC_EXTRACTION"]
        reasons = ["MATCHING_PATH_DOES_NOT_ESTABLISH_A_FACT"]
    return [{"id": adapter.id, "version": adapter.version,
             **({"limitations": list(adapter.limitations)} if adapter.limitations else {})}
            for adapter in adapters], stages if adapters else [], reasons


def _relevance(units, eligible_ids, category, source_format):
    counts = dict.fromkeys(("supported", "unsupported", "unknown", "irrelevant"), 0)
    for path, matches in units:
        suffix = path.suffix.casefold()
        if any(adapter.id in eligible_ids for adapter in matches):
            outcome = "supported"
        elif (source_format or any(category in adapter.categories for adapter in matches)
              or category == "api" and suffix == ".proto"):
            outcome = "unsupported"
        elif category == "api" and (suffix in _IRRELEVANT_API_SUFFIXES or path.name.casefold() in {"readme", "license"}):
            outcome = "irrelevant"
        else:
            outcome = "unknown"
        counts[outcome] += 1
    return counts


def _correlation_options(registration, category, units):
    available, gaps = [], []
    for item in registration.correlators if registration else ():
        if (category not in item.categories or item.recognizes is None
                or not any(item.recognizes(path) for path, _ in units)):
            continue
        if not item.available:
            gaps.append({"id": item.id, "reason": "CORRELATOR_UNAVAILABLE"})
        elif not registration.prerequisites_available(item):
            gaps.append({"id": item.id, "reason": "CORRELATOR_PREREQUISITE_UNAVAILABLE"})
        else:
            available.append({"id": item.id, "version": item.version, "limitations": list(item.limitations),
                              "status": "PREREQUISITES_UNVERIFIED" if item.inputs or item.requires else "PROSPECTIVE"})
    return available, gaps


def assess_acquisition(reader, registry, requirements, *, ownership, coverage, adapters=None, mechanisms=None,
                       roles, objective_id=None, qualification_routes=None, guided_http_reads=None):
    """Assess only already-authorized units. Report possible inspection, never completeness."""
    scopes, targets, observed = _acquisition_scopes(reader, registry, ownership)
    adapters = mechanisms.declarations if mechanisms is not None else adapters
    paths_by_scope = {path: [] for path in scopes}
    for entry in reader.inventory["files"]:
        path = PurePosixPath(entry["path"])
        root = next(parent.as_posix() for parent in path.parents if parent.as_posix() in scopes)
        matches = tuple(adapter for adapter in adapters if adapter.matches(path))
        paths_by_scope[root].append((path, matches))
    assessments = []
    matched_routes = set()
    for requirement in requirements:
        subject = requirement.get("scopeId", requirement["repositoryId"])
        if subject not in targets:
            raise RegistryError("OUTSIDE_REQUESTED_SCOPE")
        paths = sorted(targets[subject])
        category = requirement["category"]
        samples = None
        if guided_http_reads is not None:
            samples = {extent["path"] for extent in guided_http_reads}
            if ("." not in paths or requirement.get("deferred")
                    or not samples <= {path.as_posix() for path, _ in paths_by_scope["."]}):
                raise RegistryError("GUIDED_HTTP_SCOPE_MISMATCH")
            paths = ["."]
        if qualification_routes is not None:
            key = (category, requirement.get("format"), subject)
            route = qualification_routes.get(key)
            if (not route or route["scope"] not in paths or scopes[route["scope"]]["scopeId"] != subject
                    or requirement.get("deferred") or not requirement.get("required", True)):
                raise RegistryError("SUPERVISED_SCOPE_MISMATCH")
            paths = [route["scope"]]
            samples = {extent["path"] for extent in route["reads"]}
            if not samples <= {path.as_posix() for path, _ in paths_by_scope[route["scope"]]}:
                raise RegistryError("SUPERVISED_SCOPE_MISMATCH")
            matched_routes.add(key)
        rows = []
        for scope_path in paths[:_SCOPE_LIMIT]:
            source_format = requirement.get("format")
            units = [(path, matches) for path, matches in paths_by_scope[scope_path]
                     if source_format is None or path.suffix.casefold() == source_format]
            matching = sorted({adapter.id: adapter for _, matches in units for adapter in matches}.values(),
                              key=lambda adapter: adapter.id)
            declarations, stages, reasons = _mechanisms(category, matching, roles, observed)
            correlations, correlation_gaps = _correlation_options(mechanisms, category, units)
            reasons.extend(sorted({gap["reason"] for gap in correlation_gaps}))
            if any(item["status"] == "PREREQUISITES_UNVERIFIED" for item in correlations):
                reasons.append("CORRELATOR_PREREQUISITES_UNVERIFIED")
            eligible_ids = {mechanism["id"] for mechanism in declarations}
            relevance = _relevance(units, eligible_ids, category, source_format)
            eligible = relevance["supported"]
            scope = scopes[scope_path]
            recorded = None if source_format else coverage.get("modules", {}).get(scope_path, {}).get(
                "categories", {}).get(category)
            if not units and category not in {"structure", "runtime"}:
                status = "NO_MATCHING_SOURCE"
            elif category == "api" and not declarations and not relevance["unsupported"]:
                status = "SOURCE_RELEVANCE_UNKNOWN" if relevance["unknown"] else "NO_MATCHING_SOURCE"
            elif not declarations:
                status = "UNSUPPORTED_CAPABILITY"
            elif category == "structure":
                status = scope["structureStatus"]
            else:
                status = "INSPECTION_RECORDED" if recorded and recorded["inspectedUnits"] else "READY_FOR_INSPECTION"
            if reader.inventory["truncated"]:
                reasons.append("INVENTORY_TRUNCATED")
            if units and category not in {"structure", "runtime"} and eligible < len(units):
                reasons.append("OBSERVED_UNITS_WITHOUT_APPLICABLE_MECHANISM")
            if relevance["unsupported"] and category not in {"structure", "runtime"}:
                reasons.append("RELEVANT_SOURCE_UNSUPPORTED")
            if relevance["unknown"] and category == "api":
                reasons.append("SOURCE_RELEVANCE_UNKNOWN")
            if (scope.get("evidenceStatus") in {"CHANGED", "MISSING"}
                    or category == "structure" and scope["structureStatus"] == "APPROVED"
                    and not scope.get("currentStructuralProof")):
                reasons.append("STRUCTURAL_EVIDENCE_REVIEW_REQUIRED")
            if status in {"UNSUPPORTED_CAPABILITY", "NO_MATCHING_SOURCE", "SOURCE_RELEVANCE_UNKNOWN"}:
                follow_up = "REQUEST_COVERAGE"
            elif ((category == "structure" or subject != requirement["repositoryId"])
                  and scope["structureStatus"] not in {"REPOSITORY", "APPROVED"}
                  or "STRUCTURAL_EVIDENCE_REVIEW_REQUIRED" in reasons):
                follow_up = "REVIEW_STRUCTURE"
            else:
                follow_up = "REVIEW_INSPECTION" if status == "INSPECTION_RECORDED" else "USE_GOVERNED_INGESTION"
            rows.append({**scope, "status": status, "followUp": follow_up, "reasons": reasons,
                         "resolutionState": "DEFERRED" if requirement.get("deferred") else status,
                         **({"requestScopeId": (scope["scopeId"] if scope["structureStatus"] == "APPROVED"
                                               else requirement["repositoryId"])}
                            if follow_up == "REQUEST_COVERAGE" else {}),
                         "observedUnits": len(units), "matchedUnits": sum(bool(matches) for _, matches in units),
                         "supportingUnits": eligible,
                         "sourceRelevance": relevance,
                         "samplePaths": [path.as_posix() for path, _ in units
                                         if samples is None or path.as_posix() in samples][:4],
                         "mechanisms": declarations,
                         **({"repositoryCorrelators": correlations} if correlations else {}),
                         **({"correlationGaps": correlation_gaps} if correlation_gaps else {}),
                         **({"reviewRoles": [{"id": role[0], "version": role[1]} for role in roles]}
                            if category == "verification" and stages else {}),
                         "stages": stages, **({"recordedCoverage": recorded} if recorded else {})})
        assessments.append({"requirement": requirement, "requirementId": requirement_id(objective_id, requirement),
                            "objectiveId": objective_id, **_disposition(requirement),
                            "scopes": rows, "scopeLimitReached": len(paths) > _SCOPE_LIMIT})
    if qualification_routes is not None and matched_routes != qualification_routes.keys():
        raise RegistryError("SUPERVISED_SCOPE_MISMATCH")
    return {"requirements": assessments, "structuralCoverageGaps": observed["coverageGaps"]}


def objective_readiness(interpretation, jobs, checks, requirements):
    """Keep operational permissions and objective feasibility separate."""
    if interpretation is None:
        return None
    reasons = set()
    if interpretation["status"] in {"PROPOSED", "UNRESOLVED"}:
        reasons.add("INTERPRETATION_REVIEW_REQUIRED")
    if any(check["check"] == "sources" for check in checks):
        reasons.add("REQUIRED_SOURCES_MISSING")
    if any(check.get("reason") in {"SOURCE_SCOPE_REQUIRED", "ACCESS_DENIED", "REGISTRY_STALE_BASE"}
           for check in checks):
        reasons.add("SOURCE_AUTHORIZATION_REQUIRED")
    if any(check.get("reason") == "VERIFICATION_EGRESS_DENIED" for check in checks):
        reasons.add("VERIFICATION_AUTHORIZATION_REQUIRED")
    if any(check.get("reason") in {"SOURCE_NOT_FOUND", "REVISION_UNAVAILABLE", "CHECKOUT_CHANGED"} for check in checks):
        reasons.add("REQUIRED_SOURCES_MISSING")
    if any(check["status"] == "PENDING_ASSESSMENT" for check in checks):
        reasons.add("REPOSITORY_ASSESSMENT_PENDING")
    if any(check["status"] != "PASS" for check in checks):
        reasons.add("OPERATIONAL_CHECKS_PENDING")
    assessed = [item for job in jobs for item in job.get("acquisition", {}).get("requirements", ())]
    if len(assessed) != len(requirements):
        reasons.add("REQUIREMENTS_UNASSESSED")
    supported = False
    for item in assessed:
        if item["deferred"]:
            if item["required"]:
                reasons.add("REQUIRED_REQUIREMENT_DEFERRED")
            continue
        for scope in item["scopes"]:
            if scope["status"] in {"UNSUPPORTED_CAPABILITY", "NO_MATCHING_SOURCE"}:
                if item["required"]:
                    reasons.add("REQUIRED_CAPABILITY_UNSUPPORTED" if scope["status"] == "UNSUPPORTED_CAPABILITY"
                                else "REQUIRED_SOURCE_UNOBSERVED")
            elif scope["status"] == "SOURCE_RELEVANCE_UNKNOWN":
                reasons.update({"REQUIRED_SOURCE_RELEVANCE_UNKNOWN"} if item["required"] else ())
            elif scope["followUp"] == "REVIEW_STRUCTURE":
                if item["required"]:
                    reasons.add("STRUCTURAL_REVIEW_REQUIRED")
            else:
                supported = True
            if item["required"] and "INVENTORY_TRUNCATED" in scope["reasons"]:
                reasons.add("REQUIRED_SCOPE_INCOMPLETE")
            if item["required"] and "RELEVANT_SOURCE_UNSUPPORTED" in scope["reasons"]:
                reasons.add("REQUIRED_CAPABILITY_UNSUPPORTED")
            if item["required"] and "SOURCE_RELEVANCE_UNKNOWN" in scope["reasons"]:
                reasons.add("REQUIRED_SOURCE_RELEVANCE_UNKNOWN")
            if item["required"] and any(reason.startswith("CORRELATOR_") for reason in scope["reasons"]):
                reasons.add("CORRELATION_CAPABILITY_UNCONFIRMED")
        if item["required"] and item["scopeLimitReached"]:
            reasons.add("REQUIRED_SCOPE_INCOMPLETE")
    status = "PARTIAL" if reasons and supported else "BLOCKED" if reasons else (
        "POTENTIALLY_ESTABLISHABLE" if supported else "UNASSESSED")
    return {"objectiveId": interpretation["id"], "status": status, "reasons": sorted(reasons),
            "supportedWorkIdentified": supported, "assessedRequirements": len(assessed)}


def _published_records(category, repo, graph, contribution, scope):
    if category == "structure":
        citations = contribution.get("structuralEvidence", {}).get(scope["scopeId"])
        concept = graph["concepts"].get(scope["scopeId"], {})
        if citations and scope.get("currentStructuralProof") and set(citations) <= set(concept.get("evidenceIds", ())):
            yield citations
    elif category == "api":
        for concept in contribution["concepts"]:
            if concept["kind"] in {"APIOperation", "InterfaceOperation"} and concept["id"] in graph["concepts"]:
                yield concept["evidenceIds"]
    elif category == "call":
        for assertion in contribution["assertions"]:
            if assertion["type"] in {"CALLS", "INVOKES"} and assertion["id"] in graph["assertions"]:
                yield assertion["evidenceIds"]
    elif category == "resolution":
        for binding in graph["bindings"].values():
            reference = graph["concepts"][binding["referenceId"]]
            target = graph["concepts"][binding_target(binding)]
            if reference.get("contributionId") == repo:
                target_citations = target.get("evidenceIds", ())
                reference_citations = reference.get("evidenceIds", ())
                if reference_citations and target_citations:
                    if target.get("contributionId") == repo:
                        yield [*reference_citations, *target_citations]
                    elif contribution.get("adaptiveAssessment") and reference.get("semanticSchema"):
                        # Reconciliation checked both sides. A scoped assessment exposes local evidence.
                        yield reference_citations
    elif category == "verification":
        typed = contribution.get("semanticReview", {})
        if typed.get("snapshotId") == contribution["snapshotId"]:
            for record in typed["candidates"]:
                if record["outcome"] == "supported":
                    yield record["evidenceIds"]
        for audit in contribution.get("verificationAudit", ()):
            if audit["snapshotId"] != contribution["snapshotId"]:
                continue
            for record in audit["verification"]:
                if record["outcome"] == "supported":
                    yield [witness["evidenceId"] for witness in record["witnesses"]]
    elif category in {"build", "configuration", "delivery"}:
        prefixes = {"build": ("build.", "dependency."), "configuration": ("config.",),
                    "delivery": ("pipeline.",)}
        for fact in graph.get("engineering", {}).get(repo, ()):
            if fact["kind"].startswith(prefixes[category]):
                yield fact["evidenceIds"]


def _scope_citations(records, evidence, job, scope, source_format, boundaries):
    citations = set()
    for record in records:
        witnesses = [evidence.get(key, {}) for key in record]
        if not witnesses or any(witness.get("snapshotId") != job["snapshotId"]
                                or witness.get("repositoryId") != job["repositoryId"]
                                or witness.get("kind") != "SOURCE_CODE"
                                or witness.get("verification") != "EVIDENCE_CHECKED" for witness in witnesses):
            continue
        for key, witness in zip(record, witnesses):
            path = PurePosixPath(witness["path"])
            if source_format and path.suffix.casefold() != source_format:
                continue
            boundary = next((parent.as_posix() for parent in path.parents if parent.as_posix() in boundaries), ".")
            if boundary == scope["path"]:
                citations.add(key)
    return sorted(citations)[:4]


def publication_assessment(job, graph, contribution):
    """Read positive witnesses from a validated, exact publication. Coverage remains bounded."""
    repo = job["repositoryId"]
    requirements = job.get("acquisition", {}).get("requirements", ())
    boundaries = {scope["path"] for item in requirements for scope in item["scopes"]}
    report = contribution.get("coverageReport", {})
    adaptive = {(row["requirementId"], row["scope"]): row
                for row in contribution.get("adaptiveAssessment", {}).get("requirements", ())}
    declarative = {(row["requirementId"], row["scope"]): row
                   for row in contribution.get("declarativeAssessment", {}).get("requirements", ())}
    evidence = graph["evidence"] if graph else {}
    rows = []
    for item in requirements:
        requirement = item["requirement"]
        category = requirement["category"]
        source_format = requirement.get("format")
        for scope in item["scopes"]:
            metrics = (report.get("modules", {}).get(scope["path"], {}).get("categories", {}).get(category)
                       if not source_format and report.get("snapshotId") == job["snapshotId"] else None)
            records = _published_records(category, repo, graph, contribution, scope) if graph else ()
            witnesses = [] if item["deferred"] else _scope_citations(
                records, evidence, job, scope, source_format, boundaries)
            observed_state = "VERIFIED_POSITIVE" if witnesses else (
                "INSPECTED" if metrics and metrics["inspectedUnits"] else "NOT_ESTABLISHED")
            limited = (item["scopeLimitReached"] or "INVENTORY_TRUNCATED" in scope["reasons"]
                       or bool(metrics and (metrics["unresolvedUnits"] or metrics["omittedUnits"]))
                       or "OBSERVED_UNITS_WITHOUT_APPLICABLE_MECHANISM" in scope["reasons"])
            if item["deferred"]:
                status = "DEFERRED"
            elif not graph:
                status = "INSPECTED" if observed_state == "INSPECTED" else "PLANNED"
            elif witnesses:
                status = "PARTIAL" if limited else "VERIFIED_POSITIVE"
            elif scope["status"] == "UNSUPPORTED_CAPABILITY":
                status = "UNSUPPORTED"
            elif (scope.get("evidenceStatus") in {"CHANGED", "MISSING"} or category in {"resolution", "structure"}
                  or scope["status"] == "NO_MATCHING_SOURCE"):
                status = "UNRESOLVED"
            else:
                status = observed_state
            key = (item["requirementId"], scope["path"])
            investigation = adaptive.get(key) or declarative.get(key)
            unresolved_references = {}
            if investigation:
                outcome = investigation["status"]
                unresolved = investigation.get("insufficient") or investigation.get("rejections")
                if graph and category == "resolution":
                    for reference in graph.get("unresolvedReferences", ()):
                        concept = graph["concepts"][reference["referenceId"]]
                        if concept.get("contributionId") == repo and _scope_citations(
                                [concept.get("evidenceIds", ())], evidence, job, scope, source_format, boundaries):
                            state = reference["state"]
                            unresolved_references[state] = unresolved_references.get(state, 0) + 1
                    unresolved = unresolved or unresolved_references
                if witnesses:
                    limited = limited or bool(unresolved) or outcome not in {
                        "ESTABLISHED", "VERIFIED_AWAITING_PUBLICATION", "DETERMINISTIC_INSPECTION"}
                    status = "PARTIAL" if limited else "VERIFIED_POSITIVE"
                elif outcome not in {"ESTABLISHED", "DETERMINISTIC_INSPECTION"}:
                    status = ("INSUFFICIENT_EVIDENCE" if graph and outcome == "VERIFIED_AWAITING_PUBLICATION"
                              else outcome)
            rows.append({"requirementId": item["requirementId"], "objectiveId": item["objectiveId"],
                         "required": item["required"], "scopeId": scope["scopeId"], "path": scope["path"],
                         "category": category, "snapshotId": job["snapshotId"], "status": status,
                         "observation": "NOT_EVALUATED" if item["deferred"] else observed_state,
                         "completeness": "PARTIAL" if limited else "UNKNOWN",
                         **({"declarative" if key in declarative else "adaptive": investigation} if investigation else {}),
                         **({"unresolvedReferences": unresolved_references} if unresolved_references else {}),
                         **({"coverageReference": {"repositoryId": repo, "path": scope["path"],
                                                   "category": category, "metrics": metrics}} if metrics else {}),
                         **({"evidenceIds": witnesses} if witnesses else {})})
    return rows


def summarize_assessment(rows, readiness):
    """Separate demonstrated knowledge from unknown or open requirements."""
    required_gaps = {row["requirementId"] for row in rows if row["required"]
                     and (row["observation"] != "VERIFIED_POSITIVE" or row["completeness"] == "PARTIAL")}
    verified = sum(row["observation"] == "VERIFIED_POSITIVE" for row in rows)
    partial = verified > 0 and (required_gaps or (readiness and readiness["reasons"]))
    return {"completeness": "PARTIAL" if partial else "UNKNOWN", "verifiedPositiveScopes": verified,
            "openRequiredRequirementIds": sorted(required_gaps)}
