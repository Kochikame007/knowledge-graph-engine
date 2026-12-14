"""Connect approved local source onboarding to durable ingestion and review."""

from pathlib import PurePosixPath

from kge_v5.sources import structure
from kge_v5.acquisition.adaptive_execution import execute_adaptive_job
from kge_v5.agents import RoleBudget
from kge_v5.acquisition.declarative import execute_declarative_job
from kge_v5.sources.evidence import SnapshotReader
from kge_v5.execution import ingestion_settings, review_extraction
from kge_v5.acquisition.extraction import extract_snapshot
from kge_v5.orchestration.freshness import inspected_changes, refresh_inputs, refresh_proposal, spring_authority_refresh
from kge_v5.acquisition.ingestion_plan import DEFAULT_ASSESSMENT_BATCH_SIZE, GUIDED_REPOSITORY_LIMIT
from kge_v5.acquisition.mechanism_catalog import MECHANISMS, mechanism_fingerprint
from kge_v5.graph.reconcile import prepare_contribution, stage_contribution
from kge_v5.orchestration.direct_http_review import prepare_direct_request
from kge_v5.proof.deployment_declaration import DeploymentDeclarationProfile, prove_declaration
from kge_v5.proof.deployment_impact import prove_deployment
from kge_v5.proof.guided_http import (admit_angular_native_selection, admit_provider, prepare_angular_native_selection,
                                     record_native_request, relevance_dispatch_request)
from kge_v5.sources.registry import RegistryError, _digest, _load, independent_modules, repository_ownership


def _ownership(registry, repository_id):
    repository = next((item for item in registry["repositories"] if item["id"] == repository_id), None)
    if repository is None:
        return None
    _, apps, modules = repository_ownership(registry, repository_id)
    return (sorted(apps) if not modules else [], sorted((modules | independent_modules(registry, repository_id)).items()))


class IngestionRuntime:
    def __init__(self, onboarding, queue, store, *, adapter_factory=None, acquisition=None, protected_values=(),
                 assessment_batch_size=DEFAULT_ASSESSMENT_BATCH_SIZE, supervised_authority=None,
                 deployment_declaration=None, native_http=None, direct_native_http=None, exact_native_http=None):
        if type(assessment_batch_size) is not int or not 1 <= assessment_batch_size <= GUIDED_REPOSITORY_LIMIT:
            raise RegistryError("INVALID_BUDGET", ("assessmentBatchSize",))
        self.onboarding = onboarding
        self.queue = queue
        self.store = store
        self.adapter_factory = adapter_factory
        self.acquisition = acquisition
        self.protected_values = tuple(protected_values)
        self.assessment_batch_size = assessment_batch_size
        self.supervised_authority = supervised_authority
        if deployment_declaration is not None and not isinstance(deployment_declaration, DeploymentDeclarationProfile):
            raise RegistryError("INVALID_DEPLOYMENT_DECLARATION_PROFILE")
        self.deployment_declaration = deployment_declaration
        self.native_http = native_http
        self.direct_native_http = direct_native_http
        self.exact_native_http = exact_native_http

    def native_profile(self, name):
        return next((profile for profile in (self.native_http, self.direct_native_http, self.exact_native_http)
                     if profile is not None and profile.profile == name), None)

    def paired_native_profile(self, name):
        profile = self.native_profile(name)
        return profile if profile is not self.native_http else None

    def snapshot_reader(self, scope, binding, *, actor, policy, exact_profile=None):
        options = {}
        if exact_profile is not None:
            exact_profile.authorize(scope, actor, policy, provider=scope.repository_id == exact_profile.provider[0])
            exact_profile.check_checkout(scope, binding)
            options = {"max_entries": exact_profile.max_files, "reviewed": exact_profile.inventory_for(scope)}
        return SnapshotReader(self.onboarding.workspace, scope, binding, actor=actor, policy=policy,
                              protected_values=self.protected_values, **options)

    def prepare_native_http(self, scope, binding, context, *, actor, policy, relevance=None):
        if profile := self.paired_native_profile(context["ready"]["profile"]):
            request, _ = prepare_direct_request(self, profile, **context, actor=actor, policy=policy)
            return record_native_request(self.store.verification_ledger, request)
        registry = _load(self.onboarding.workspace, scope.enterprise)
        _, _, modules = repository_ownership(registry, scope.repository_id)
        independent = independent_modules(registry, scope.repository_id)
        reader = SnapshotReader(self.onboarding.workspace, scope, binding, actor=actor, policy=policy,
                                protected_values=self.protected_values)
        ledger = self.store.verification_ledger
        options = {"module_paths": modules.keys() | independent.keys(), "ledger": ledger,
                   "max_files": context["ready"]["limits"]["maxFiles"]}
        if relevance:
            extraction = extract_snapshot(reader, replayable=True, **options)
            request = relevance_dispatch_request(reader, extraction, ledger, relevance, **context)
            key = ledger._record("petclinic-dispatch-request", request)
            return {"id": key, "digest": key.removeprefix("petclinic-dispatch-request:"), **request}
        extraction = extract_snapshot(reader, **options)
        return prepare_angular_native_selection(reader, extraction, ledger, self.native_http, **context)

    def declaration_profile(self, scope):
        profile = self.deployment_declaration
        if profile and (scope.enterprise, scope.repository_id) == (profile.enterprise, profile.repository):
            return profile
        return None

    def create(self, approvals, *, actor, policy, mode=None, profile=None, budget=RoleBudget(),
               max_files=500, timeout=30, refresh_from=None):
        if mode in {"adaptive", "declarative"}:
            raise RegistryError("GUIDED_LIFECYCLE_REQUIRED")
        scopes = [self.onboarding.resume(item, actor=actor, policy=policy)[0] for item in approvals]
        settings = (ingestion_settings(mode, profile, budget, max_files, timeout, refresh_from)
                    if mode is not None else None)
        if settings is None and (profile is not None or refresh_from is not None or budget != RoleBudget()
                                 or max_files != 500 or timeout != 30):
            raise RegistryError("INVALID_INGESTION_MODE")
        return self.queue.create(scopes, actor=actor, policy=policy, settings=settings)

    def run_next(self, plan_id, approvals, *, actor, policy, review_source=None):
        """Run a queue step from persisted source approvals. Publication requires its own review."""
        resolved = {}
        for item in approvals:
            scope, binding = self.onboarding.resume(item, actor=actor, policy=policy)
            if scope.repository_id in resolved and resolved[scope.repository_id][0] != scope:
                raise RegistryError("JOB_CONFLICT")
            resolved[scope.repository_id] = (scope, binding)

        def work(job, registry_revision, settings, checkpoint):
            repository_id = job["repositoryId"]
            if repository_id not in resolved:
                raise RegistryError("SOURCE_SCOPE_REQUIRED")
            scope, binding = resolved[repository_id]
            if (scope.registry_revision, scope.commit) != (registry_revision, job["commit"]):
                raise RegistryError("INVALID_SCOPE")
            active, previous = self.accepted(actor=actor, policy=policy)
            staged, registry = self.stage(scope, binding, settings, previous, previous.get("contributions", {}),
                                          checkpoint, actor=actor, policy=policy, review_source=review_source)
            proposal = self.store.propose(staged["model"], scope,
                                          base_revision=active["revision"] if active else None,
                                          actor=actor, policy=policy, diff=staged["diff"],
                                          contributions=staged["contributions"], registry=registry)
            return proposal["id"]

        return self.queue.run_next(plan_id, work, actor=actor, policy=policy, checkpoint_work=True)

    def accepted(self, *, actor, policy):
        active = next(iter(self.store.history(actor=actor, policy=policy)), None)
        previous = self.store.review(active["proposalId"], actor=actor, policy=policy) if active else {}
        if active and "contributions" not in previous:
            raise RegistryError("RUNTIME_STATE_UNAVAILABLE")
        return active, previous

    def stage(self, scope, binding, settings, previous, existing, checkpoint, *,
              actor, policy, review_source=None, fingerprint=None, configuration=None, adaptive=None, declarative=None,
              native_selection=None, direct_selection=None, exact_profile=None):
        if native_selection is not None and (self.native_http is None or not settings
                                             or settings["mode"] != "deterministic" or settings["refreshFrom"]):
            raise RegistryError("GUIDED_HTTP_SCOPE_MISMATCH")
        if direct_selection is not None and (not (self.direct_native_http or self.exact_native_http)
                                            or not settings or native_selection
                                            or settings["mode"] != "deterministic" or settings["refreshFrom"]):
            raise RegistryError("GUIDED_HTTP_SCOPE_MISMATCH")
        if exact_profile is not None and (exact_profile is not self.exact_native_http or direct_selection is None):
            raise RegistryError("GUIDED_HTTP_SCOPE_MISMATCH")
        repository_id = scope.repository_id
        registry = _load(self.onboarding.workspace, scope.enterprise)
        explicit, apps, modules = repository_ownership(registry, repository_id)
        independent = independent_modules(registry, repository_id)
        explicit = explicit or bool(independent)
        if not modules and (len(apps) > 1 or not explicit and not apps):
            raise RegistryError("NEEDS_INPUT", ("moduleApplications",))
        if settings is not None and review_source is not None:
            raise RegistryError("INVALID_INGESTION_MODE")
        adaptive_mode = bool(settings and settings["mode"] == "adaptive")
        declarative_mode = bool(settings and settings["mode"] == "declarative")
        if adaptive_mode != (adaptive is not None) or declarative_mode != (declarative is not None):
            raise RegistryError("GUIDED_LIFECYCLE_REQUIRED")
        reader = self.snapshot_reader(scope, binding, actor=actor, policy=policy, exact_profile=exact_profile)
        ledger = self.store.verification_ledger
        if settings is not None:
            checkpoint({"snapshotId": reader.snapshot_id})
        paths = retired = None
        handler_retired = set()
        incomplete_changes = False
        source_base = settings["refreshFrom"].get(repository_id) if settings is not None else None
        prior = existing.get(repository_id)
        http_provider = (self.adapter_factory.guided_http_provider(scope)
                         if direct_selection is None and self.adapter_factory and settings
                         and settings["mode"] == "deterministic" else None)
        if http_provider:
            http_provider.authorize(scope, actor, policy, provider=True)
        same_mechanisms = bool(prior and prior.get("mechanismFingerprint") == mechanism_fingerprint())
        reusable = (settings is not None and settings["mode"] == "deterministic" and source_base is None
                    and native_selection is None and direct_selection is None
                    and prior is not None and prior["snapshotId"] == reader.snapshot_id
                    and http_provider is None and not prior.get("guidedHttpProof")
                    and fingerprint is None and "coverageReport" in prior and previous.get("registry")
                    and same_mechanisms
                    and previous["registry"]["revision"] != registry["revision"]
                    and _ownership(previous["registry"], repository_id) == _ownership(registry, repository_id))
        if source_base is not None:
            baseline = existing.get(repository_id, {}).get("snapshotId")
            expected = "snap:" + _digest({"enterprise": scope.enterprise, "repository": repository_id,
                                           "commit": source_base})
            if baseline != expected:
                raise RegistryError("REFRESH_BASE_MISMATCH")
            change = refresh_proposal(self.onboarding.workspace, previous["graph"], scope, binding, source_base,
                                      actor=actor, policy=policy)
            paths, modified, retired = refresh_inputs(reader, change)
            handler_retired = retired.copy()
            cross_file_facts = [fact for fact in prior["engineeringCandidates"] if MECHANISMS.has_correlated_output(fact)]
            if authority_paths := spring_authority_refresh(prior, change):
                paths = None
                retired.update(authority_paths)
            manifests = [PurePosixPath(item["path"]) for item in reader.inventory["files"]]
            cross_file_change = any(MECHANISMS.has_correlation_input(path) for path in manifests)
            if not same_mechanisms:
                paths = None
            if (change["changes"] or change["truncated"] and cross_file_facts) and (
                    cross_file_facts or cross_file_change or adaptive_mode or declarative_mode):
                # A source addition or rename can change an existing cross-file join.
                paths = None
                retired.update(prior["evidence"][key]["path"]
                               for fact in cross_file_facts for key in fact["evidenceIds"])
            if paths is not None and settings["mode"] == "combined":
                graph = previous["graph"]
                linked = {citation for item in change["impacted"]
                          for citation in graph[item["kind"]][item["id"]].get("evidenceIds", [])}
                paths = set(paths) | {graph["evidence"][key]["path"] for key in linked
                                      if graph["evidence"][key]["repositoryId"] == repository_id}
                paths -= retired - modified
            retired.update(modified)
            incomplete_changes = change["truncated"]
        if prior and not same_mechanisms:
            retired = (retired or set()) | {record["path"] for record in prior["evidence"].values()}
        if reusable:
            contribution = prior
            report = contribution["coverageReport"]
            checkpoint({"coverage": {key: report[key] for key in ("state", "inventory", "totals", "reasons")},
                        "correlationCoverage": contribution["correlationCoverage"],
                        "extractorVersions": report["adapterVersions"], "operation": "reuse"})
        else:
            if direct_selection is None:
                extracted = extract_snapshot(reader, module_paths=modules.keys() | independent.keys(), paths=paths,
                                             ledger=ledger, max_files=settings["limits"]["maxFiles"] if settings else 500,
                                             replayable=adaptive_mode)
            else:
                extracted, direct_review = direct_selection
                if ledger.check_extraction(extracted, repository_id)["snapshotId"] != reader.snapshot_id:
                    raise RegistryError("VERIFICATION_MISMATCH")
            if source_base is not None:
                handler_retired.update(inspected_changes(extracted, modified))
            if http_provider:
                extracted = admit_provider(reader, extracted, ledger, http_provider)
            if native_selection is not None:
                context, approval = native_selection
                extracted = admit_angular_native_selection(reader, extracted, ledger, self.native_http,
                                                          approval_id=approval, **context)
            reviewed = semantic_review = adaptive_report = declarative_report = None
            preserve = False
            if settings is not None:
                report = extracted["coverageReport"]
                checkpoint({"coverage": {key: report[key] for key in ("state", "inventory", "totals", "reasons")},
                            "correlationCoverage": extracted["correlationCoverage"],
                            "extractorVersions": extracted["adapterVersions"], "operation": "refresh"
                            if source_base is not None else "ingest"})
                if settings["mode"] == "combined":
                    reviewed = review_extraction(reader, extracted, settings, self.adapter_factory, ledger,
                                                 checkpoint, actor=actor, policy=policy)
                elif adaptive_mode:
                    extracted, semantic_review, preserve, adaptive_report = execute_adaptive_job(
                        reader, extracted, factory=self.adapter_factory, settings=settings, previous=previous,
                        prior=prior, ledger=ledger, actor=actor, policy=policy, **adaptive)
                    checkpoint({"adaptive": adaptive_report})
                elif declarative_mode:
                    extracted, semantic_review, declarative_report = execute_declarative_job(
                        reader, extracted, declarative, settings, self.acquisition, ledger=ledger, actor=actor, policy=policy)
                    if prior and prior["snapshotId"] == reader.snapshot_id and prior.get("semanticReview"):
                        supported = {item["id"] for item in (semantic_review or {}).get("candidates", ())
                                     if item["outcome"] == "supported"}
                        established = {item["id"] for item in prior["semanticReview"]["candidates"]
                                       if item["outcome"] == "supported"}
                        if established - supported:
                            preserve = True
                            reason = "EXISTING_REVIEW_REQUIRES_COMPATIBLE_EXTENSION"
                            declarative_report["status"] = "DEFERRED"
                            declarative_report["diagnostics"][reason] = 1
                            for row in declarative_report["requirements"]:
                                row.update(status="DEFERRED", supported=0,
                                           rejections=[*row["rejections"], {"reason": reason}])
                    checkpoint({"declarative": declarative_report})
            elif review_source is not None:
                reviewed = review_source(reader)
            contribution = prior if preserve else prepare_contribution(
                repository_id, None if modules else next(iter(apps), None), extracted,
                reviewed=reviewed, module_applications=modules, ledger=ledger, repository_scope=explicit,
                semantic_review=semantic_review, registry=registry if semantic_review else None)
            if adaptive_report:
                contribution = ledger._seal_contribution({**contribution, "adaptiveAssessment": adaptive_report})
            if declarative_report:
                contribution = ledger._seal_contribution({**contribution, "declarativeAssessment": declarative_report})
            if direct_selection is not None:
                contribution = ledger._seal_contribution({**contribution, "directNativeReview": direct_review})
        structural, witnesses, diagnostics = ({}, {}, []) if exact_profile else structure.contribution_evidence(reader, registry)
        if structural:
            report = contribution.get("coverageReport", {})
            contribution = ledger._seal_contribution({
                **contribution, "structuralEvidence": structural,
                "evidence": {**contribution["evidence"], **witnesses},
                **({"coverageReport": {**report, "diagnostics": sorted(set(report.get("diagnostics", [])) | set(diagnostics))}}
                   if report and diagnostics else {}),
            })
        if not exact_profile and contribution["snapshotId"] == reader.snapshot_id:
            declaration = (self.declaration_profile(scope) if fingerprint is not None and settings
                           and settings["mode"] == "deterministic" else None)
            deployment, proof_evidence = (prove_declaration(reader, declaration, actor, policy) if declaration else
                                          prove_deployment(reader, contribution, registry))
            if deployment is not None:
                report = contribution.get("coverageReport")
                if report and deployment["gaps"]:
                    report = {**report, "diagnostics": sorted(set(report.get("diagnostics", ()))
                                                             | set(deployment["gaps"]))}
                contribution = ledger._seal_contribution({
                    **contribution, "deploymentProof": deployment,
                    "evidence": {**contribution["evidence"], **proof_evidence},
                    "diagnostics": sorted(set(contribution["diagnostics"]) | set(deployment["gaps"])),
                    **({"coverageReport": report} if report else {}),
                })
        if fingerprint is not None:
            contribution = ledger._seal_contribution({**contribution, "guidedFingerprint": fingerprint,
                                                     "guidedConfiguration": configuration})
        staged = stage_contribution(registry, existing, contribution, ledger=ledger, retired_paths=retired,
                                    incomplete_changes=incomplete_changes, handler_retired_paths=handler_retired)
        return staged, registry
