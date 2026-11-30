"""Trusted adapter profiles and bounded semantic source planning."""

from queue import Empty, Queue
import re
from threading import BoundedSemaphore, Thread
from time import monotonic

from kge_v5.agents import RoleAdapter, RoleBudget, _budget, run_roles, validate_roles
from kge_v5.acquisition.http_profile import GuidedHttpProfile
from kge_v5.sources.evidence import Locator
from kge_v5.providers.fixture_qualification import FixtureQualification, ROLES
from kge_v5.providers.local_http_qualification import (AngularLocalHttpQualification, DummyLocalHttpRole, LiveLocalHttpQualification,
                                                       LiveLocalHttpRole, LocalHttpQualification, PetclinicRelevance)
from kge_v5.sources.registry import RegistryError, _authorize


class ModelProviderError(RegistryError):
    """A sanitized failure from a trusted provider transport."""

    def __init__(self, code, fields=(), *, usage=None):
        super().__init__(code, fields)
        self.usage = usage


def diagnostic_request(role):
    from kge_v5.acquisition.adaptive import VERSION

    requirement = "diagnostic:no-source"
    kind, claims = ("adaptive-planner", "candidates") if role == "generation" else ("adaptive-verifier", "witnesses")
    return {"role": kind, "version": VERSION, "requirement": {"requirementId": requirement},
            "tools": [], "semanticKinds": [], "feedback": [], "remaining": {"modelCalls": 1, "toolCalls": 0},
            "instructions": "This is a source-free diagnostic. Return exactly the object under planFields.",
            "planFields": {"requirementId": requirement, "actions": [], "status": "DEFER", claims: []}}


class AdapterFactory:
    """Host registers adapter constructors by profile and role once."""

    def __init__(self, profiles, *, fixture_profiles=None, guided_http_profiles=None, local_http_profiles=None,
                 live_local_http_profiles=None):
        self._profiles = {name: dict(roles) for name, roles in profiles.items()}
        self._fixtures = dict(fixture_profiles or {})
        self._guided_http = dict(guided_http_profiles or {})
        local_http = dict(local_http_profiles or {})
        live_http = dict(live_local_http_profiles or {})
        if (set(local_http) & self._guided_http.keys()
                or set(live_http) & (local_http.keys() | self._guided_http.keys())
                or any(type(profile) is not LocalHttpQualification for profile in local_http.values())
                or any(type(profile) not in {LiveLocalHttpQualification, AngularLocalHttpQualification, PetclinicRelevance}
                       for profile in live_http.values())
                or any(isinstance(profile, LocalHttpQualification) for profile in self._guided_http.values())):
            raise RegistryError("INVALID_LOCAL_HTTP_PROFILE")
        self._guided_http.update(local_http)
        self._guided_http.update(live_http)
        if any(not isinstance(profile, FixtureQualification) or set(self._profiles.get(name, ())) != set(ROLES)
               for name, profile in self._fixtures.items()):
            raise RegistryError("INVALID_FIXTURE_PROFILE")
        if any(not isinstance(profile, GuidedHttpProfile) or name in self._fixtures
               or set(self._profiles.get(name, ())) != set(ROLES) for name, profile in self._guided_http.items()):
            raise RegistryError("INVALID_GUIDED_HTTP_PROFILE")
        self._slot = BoundedSemaphore(1)

    def fixture_profile(self, name):
        return self._fixtures.get(name) if isinstance(name, str) else None

    def guided_http_profile(self, name):
        return self._guided_http.get(name) if isinstance(name, str) else None

    def guided_http_provider(self, scope):
        profiles = {item.digest: item for item in self._guided_http.values()
                    if not isinstance(item, AngularLocalHttpQualification) and item.enterprise == scope.enterprise
                    and item.provider == (scope.repository_id, scope.commit)}
        return next(iter(profiles.values())) if len(profiles) == 1 else None

    def roles(self, profile):
        if self.guided_http_profile(profile):
            raise RegistryError("MODEL_ROLE_UNSUPPORTED")
        roles = tuple(self.role(profile, name) for name in ("generation", "verification"))
        if any(role.adaptive_only or role.fixture_only for role in roles):
            raise RegistryError("MODEL_ROLE_UNSUPPORTED")
        return roles

    def has_role(self, profile, name):
        return name in self._profiles.get(profile, {})

    def role(self, profile, name):
        roles = self._profiles.get(profile, {})
        if name not in roles:
            raise RegistryError("MODEL_ADAPTER_REQUIRED", (name,))
        try:
            adapter = roles[name]()
        except ModelProviderError:
            raise
        except Exception:
            raise RegistryError("MODEL_ADAPTER_UNAVAILABLE", (name,)) from None
        if not isinstance(adapter, RoleAdapter):
            raise RegistryError("MODEL_ADAPTER_REQUIRED", (name,))
        fixture = self.fixture_profile(profile)
        if adapter.fixture_only is not (fixture is not None) or fixture and (
                adapter.diagnostics_only or not callable(adapter.run_until)
                or (adapter.identity, adapter.version, adapter.destination) != fixture.roles[ROLES.index(name)]):
            raise RegistryError("INVALID_FIXTURE_PROFILE")
        if (enrollment := self.guided_http_profile(profile)) and (
                adapter.diagnostics_only or
                (adapter.identity, adapter.version, adapter.destination) != enrollment.roles[ROLES.index(name)]):
            raise RegistryError("INVALID_GUIDED_HTTP_PROFILE")
        if isinstance(enrollment, LiveLocalHttpQualification):
            from kge_v5.providers.model_ollama import OllamaProvider

            if (type(adapter) is not LiveLocalHttpRole or adapter.run_until is not None
                    or getattr(adapter.run, "__func__", None) is not OllamaProvider.invoke_live_http):
                raise RegistryError("LOCAL_HTTP_LIVE_DISABLED")
            if isinstance(enrollment, PetclinicRelevance):
                endpoint = (adapter.run.__self__.host, adapter.run.__self__.port)
                if endpoint != enrollment.endpoint:
                    raise RegistryError("LOCAL_HTTP_DEPLOYMENT_MISMATCH")
        elif isinstance(enrollment, LocalHttpQualification) and (
                type(adapter) is not DummyLocalHttpRole or adapter.run_until is not None):
            raise RegistryError("LOCAL_HTTP_LIVE_DISABLED")
        return adapter

    def invocation(self, timeout, max_calls, *, deadline=None):
        absolute = deadline is not None
        if not absolute:
            deadline = monotonic() + timeout
        calls = 0

        def invoke(adapter, request):
            nonlocal calls
            calls += 1
            if calls > max_calls:
                raise RegistryError("BUDGET_EXCEEDED")
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise RegistryError("MODEL_TIMEOUT")
            if not self._slot.acquire(blocking=False):
                raise RegistryError("MODEL_ADAPTER_BUSY")
            result = Queue(maxsize=1)

            def execute():
                try:
                    run_until = adapter.run_until
                    if adapter.fixture_only and monotonic() >= deadline:
                        raise ModelProviderError("MODEL_TIMEOUT")
                    outcome = (True, run_until(request, deadline) if run_until else adapter.run(request))
                except ModelProviderError as error:
                    outcome = (False, error)
                except Exception:
                    outcome = (False, None)
                finally:
                    self._slot.release()
                result.put(outcome)

            worker = Thread(target=execute, daemon=True)
            try:
                worker.start()
            except RuntimeError:
                self._slot.release()
                raise RegistryError("MODEL_ADAPTER_UNAVAILABLE") from None
            try:
                if absolute:
                    remaining = max(0, deadline - monotonic())
                succeeded, response = result.get(timeout=remaining)
            except Empty:
                raise RegistryError("MODEL_TIMEOUT") from None
            if not succeeded:
                if response is not None:
                    raise response
                raise RegistryError("MODEL_ADAPTER_FAILED")
            return response

        return invoke


def ingestion_settings(mode, profile, budget, max_files, timeout, refresh_from):
    if mode not in {"deterministic", "combined", "adaptive", "declarative"}:
        raise RegistryError("INVALID_INGESTION_MODE")
    _budget(budget)
    if (type(max_files) is not int or not 1 <= max_files <= 10000
            or type(timeout) is not int or not 1 <= timeout <= 600):
        raise RegistryError("INVALID_BUDGET")
    if mode in {"combined", "adaptive"} and (not isinstance(profile, str) or not profile.isascii()
                                             or len(profile) > 64 or not profile.replace("-", "").isalnum()):
        raise RegistryError("MODEL_PROFILE_REQUIRED")
    if mode in {"deterministic", "declarative"} and profile is not None:
        raise RegistryError("INVALID_INGESTION_MODE")
    if refresh_from is not None and (not isinstance(refresh_from, dict) or any(
            not isinstance(commit, str) or not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", commit)
            for commit in refresh_from.values())):
        raise RegistryError("INVALID_SCOPE")
    return {"mode": mode, "profile": profile, "limits": {
        "maxFiles": max_files, "timeoutSeconds": timeout, "maxCalls": {"combined": 2, "adaptive": 12}.get(mode, 0),
        "max_documents": budget.max_documents, "max_input_bytes": budget.max_input_bytes,
        "max_output_bytes": budget.max_output_bytes, "max_candidates": budget.max_candidates,
    }, "refreshFrom": dict(refresh_from or {})}


def review_extraction(reader, extracted, settings, factory, ledger, checkpoint, *, actor, policy):
    if factory is None:
        raise RegistryError("MODEL_ADAPTER_REQUIRED")
    generator, verifier = factory.roles(settings["profile"])
    validate_roles(reader, generator, verifier, "1")
    versions = {name: {"identity": adapter.identity, "version": adapter.version}
                for name, adapter in (("generation", generator), ("verification", verifier))}
    limits = settings["limits"]
    budget = RoleBudget(**{key: limits[key] for key in RoleBudget.__dataclass_fields__})
    scope = reader._scope
    for adapter in (generator, verifier):
        try:
            _authorize(actor, policy, "model_egress",
                       (scope.enterprise, scope.repository_id, scope.commit, adapter.destination))
        except RegistryError:
            raise RegistryError("MODEL_EGRESS_DENIED") from None
    route_paths = {extracted["evidence"][key]["path"] for fact in extracted["candidates"]
                   if fact["kind"].startswith("api.") for key in fact["evidenceIds"]}
    priority = {}
    for row in extracted["coverage"]:
        if row["state"] not in {"INSPECTED", "PARTIAL"} or "api" not in row["categories"]:
            continue
        path = row["path"]
        rank = 0 if path in route_paths else 1 if row["state"] == "PARTIAL" else 2
        priority[path] = min(rank, priority.get(path, rank))
    if not priority:
        raise RegistryError("NO_SEMANTIC_SOURCE")
    selected = sorted(priority, key=lambda path: (priority[path], path))[:budget.max_documents]
    checkpoint({"roleAdapters": versions, "semanticSelection": {
        "eligibleDocuments": len(priority), "selectedDocuments": len(selected),
        "omittedDocuments": len(priority) - len(selected),
    }})
    invoke = factory.invocation(limits["timeoutSeconds"], limits["maxCalls"])
    attempted = []

    def invoke_role(adapter, request):
        attempted.append(request["role"])
        checkpoint({"attemptedRoles": list(attempted)})
        return invoke(adapter, request)

    reviewed = run_roles(reader, [Locator(path) for path in selected], generator, verifier,
                         ledger=ledger, actor=actor, policy=policy, budget=budget,
                         capability_gaps=extracted["unsupportedCapabilities"],
                         invoke=invoke_role)
    receipt = ledger.check_review(reviewed, scope.repository_id, reader.snapshot_id)
    checkpoint({"verificationExecutionId": receipt["executionId"], "verificationReceiptId": reviewed["receiptId"],
                "verificationOutcomes": {outcome: sum(item["outcome"] == outcome for item in reviewed["verification"])
                                         for outcome in ("supported", "insufficient")}})
    return reviewed
