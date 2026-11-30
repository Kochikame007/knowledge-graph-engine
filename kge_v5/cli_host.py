"""Local host configuration and authorization for the command-line entry point."""

import hashlib
from dataclasses import replace
import hmac
import json
import os
from pathlib import Path
from time import monotonic
from types import MappingProxyType
from urllib.request import Request

from kge_v5.acquisition.adaptive import AdaptiveReply
from kge_v5.acquisition.adaptive_execution import adaptive_role, adaptive_verifier_role
from kge_v5.execution import AdapterFactory, diagnostic_request
from kge_v5.sources.inventory import FixtureInventory, GitHubInventory
from kge_v5.providers.model_https import adapter as https_adapter, transport as _transport
from kge_v5.providers.model_ollama import OllamaProvider
from kge_v5.providers.local_http_qualification import AngularLocalHttpQualification, LiveLocalHttpQualification, PetclinicRelevance
from kge_v5.sources.registry import RegistryError, _authorize, _valid_id


def read_json(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise RegistryError("BUDGET_EXCEEDED")
    try:
        value = json.loads(raw)
    except (ValueError, UnicodeError):
        raise RegistryError("INVALID_SCHEMA") from None
    if not isinstance(value, dict):
        raise RegistryError("INVALID_SCHEMA")
    return value


class LocalHost:
    """Authenticate against deployment-owned config with explicit operation grants."""

    _model_providers = MappingProxyType({
        "https": lambda settings: https_adapter(settings, lambda request, timeout, **options:
                                                 _transport(request, timeout, **options)),
        "ollama": lambda settings: OllamaProvider(settings).adapter(),
    })

    def __init__(self, config, workspace, *, model_providers=None):
        self.config = config
        self.workspace = Path(workspace).resolve()
        self.enterprise = config.get("enterpriseId")
        try:
            configured = Path(config["workspace"])
            self.state = Path(config["stateDirectory"])
            self.principals = config["principals"]
        except (TypeError, KeyError):
            raise RegistryError("INVALID_HOST_CONFIG") from None
        if (not _valid_id(self.enterprise, "enterprise") or not configured.is_absolute()
                or configured.resolve() != self.workspace or not self.state.is_absolute()
                or self.workspace.is_relative_to(self.state.resolve())
                or self.state.resolve().is_relative_to(self.workspace)
                or not isinstance(self.principals, dict)):
            raise RegistryError("INVALID_HOST_CONFIG")
        token = os.environ.get("KGE_ACCESS_TOKEN", "")
        if not 32 <= len(token) <= 1024:
            raise RegistryError("AUTHENTICATION_REQUIRED")
        digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
        matches = [actor for actor, record in self.principals.items() if isinstance(record, dict)
                   and isinstance(record.get("tokenSha256"), str)
                   and hmac.compare_digest(digest, record["tokenSha256"])]
        if len(matches) != 1 or matches[0] == self.service_actor:
            raise RegistryError("AUTHENTICATION_REQUIRED")
        self.actor = matches[0]
        if model_providers is not None:
            if (not isinstance(model_providers, dict) or self._model_providers.keys() & model_providers.keys()
                    or any(not isinstance(name, str) or not name.strip() or not callable(constructor)
                           for name, constructor in model_providers.items())):
                raise RegistryError("INVALID_HOST_CONFIG")
            # Only trusted Python callers can register constructors. Config selects a name.
            self._model_providers = MappingProxyType({**self._model_providers, **model_providers})

    def policy(self, actor, operation, scope):
        parts = scope if isinstance(scope, tuple) else (scope,)
        if not parts or parts[0] != self.enterprise:
            return False
        record = self.principals.get(actor, {})
        grants = record.get("grants", {})
        rules = grants.get(operation)
        return rules is True or isinstance(rules, list) and any(
            isinstance(prefix, list) and prefix and all(isinstance(part, str) for part in prefix)
            and list(map(str, parts[1:1 + len(prefix)])) == prefix for prefix in rules)

    service_actor = "internal-published-reader"

    def service_policy(self, actor, operation, scope):
        return actor == self.service_actor and operation == "read_revision" and scope == self.enterprise

    def inventory(self):
        settings = self.config.get("inventory")
        if not isinstance(settings, dict):
            raise RegistryError("INVENTORY_PROVIDER_REQUIRED")
        if settings.get("type") == "fixture":
            return FixtureInventory(settings["host"], settings["organization"], settings["pages"])
        if settings.get("type") != "github":
            raise RegistryError("INVALID_HOST_CONFIG")

        def get_json(url):
            headers = {"Accept": "application/vnd.github+json", "User-Agent": "kge-v5"}
            if token_env := settings.get("tokenEnv"):
                if not (token := os.environ.get(token_env)):
                    raise RegistryError("INVENTORY_CREDENTIAL_REQUIRED")
                headers["Authorization"] = "Bearer " + token
            return _transport(Request(url, headers=headers), 15)

        return GitHubInventory(settings["host"], settings["organization"], get_json,
                               enterprise_server=settings.get("enterpriseServer") is True)

    def adapter_factory(self):
        profiles = {}

        def constructor(settings):
            build = self._model_providers.get(settings.get("type", "https"))
            if build is None:
                raise RegistryError("INVALID_HOST_CONFIG")
            return build(settings)

        models = self.config.get("models", {})
        enrollments = self.config.get("sockShopLocalHttp", {})
        angular = self.config.get("petclinicLocalHttp", {})
        if (any(not isinstance(entries, dict) or len(entries) > 1 or not entries.keys() <= models.keys()
                for entries in (enrollments, angular)) or enrollments.keys() & angular.keys()):
            raise RegistryError("INVALID_LOCAL_HTTP_PROFILE")
        live = {}
        for profile, roles in models.items():
            if profile in enrollments or profile in angular:
                if (not isinstance(roles, dict) or roles.keys() != {"generation", "verification"}
                        or any(not isinstance(settings, dict) or settings.get("type") != "ollama"
                               for settings in roles.values())):
                    raise RegistryError("INVALID_LOCAL_HTTP_PROFILE")
                providers = {name: OllamaProvider(roles[name]) for name in ("generation", "verification")}
                adapters = tuple(provider.live_http_adapter() for provider in providers.values())
                if len({(provider.host, provider.port) for provider in providers.values()}) != 1:
                    raise RegistryError("INVALID_LOCAL_HTTP_PROFILE")
                specs = tuple((role.identity, role.version, role.destination) for role in adapters)
                enrollment = angular[profile] if profile in angular else enrollments[profile]
                qualification = AngularLocalHttpQualification if profile in angular else LiveLocalHttpQualification
                if profile in angular and isinstance(enrollment, dict) and "selectionMode" in enrollment:
                    if enrollment["selectionMode"] != "relevance":
                        raise RegistryError("INVALID_LOCAL_HTTP_PROFILE")
                    qualification = PetclinicRelevance
                    enrollment = {key: value for key, value in enrollment.items() if key != "selectionMode"}
                live[profile] = qualification.from_host_profile(
                    self.enterprise, specs, enrollment)
                if qualification is PetclinicRelevance:
                    live[profile] = replace(live[profile], endpoint=(providers["generation"].host,
                                                                     providers["generation"].port))
                profiles[profile] = {name: provider.live_http_adapter for name, provider in providers.items()}
                continue
            profiles[profile] = {name: lambda settings=settings: constructor(settings)
                                 for name, settings in roles.items()}
        return AdapterFactory(profiles, live_local_http_profiles=live)

    def diagnose_model(self, profile, *, protected_values=()):
        """Probe both configured roles with a fixed, source-free adaptive request."""
        _authorize(self.actor, self.policy, "diagnose_model", (self.enterprise, profile))
        factory = self.adapter_factory()
        if isinstance(factory.guided_http_profile(profile), LiveLocalHttpQualification):
            raise RegistryError("MODEL_ROLE_UNSUPPORTED")
        planner = adaptive_role(factory, profile, protected_values)
        verifier = adaptive_verifier_role(factory, profile, planner, protected_values)
        if verifier is None:
            raise RegistryError("INDEPENDENT_VERIFICATION_REQUIRED")
        results = {}
        for name, role in (("generation", planner), ("verification", verifier)):
            request = diagnostic_request(name)
            expected = request["planFields"]
            started = monotonic()
            response = factory.invocation(30, 1)(role, request)
            elapsed = round((monotonic() - started) * 1000)
            plan = response.plan if isinstance(response, AdaptiveReply) else response
            if plan != expected:
                raise RegistryError("MODEL_RESPONSE_INVALID", (name,))
            settings = self.config["models"][profile][name]
            results[name] = {"identity": role.identity, "version": role.version, "destination": role.destination,
                             "provider": settings.get("type", "https"), "model": settings.get("model"),
                             "requestedContextTokens": settings.get("contextTokens"),
                             "structuredResponseValid": True, "calls": 1, "elapsedMs": elapsed,
                             "reportedTokens": response.total_tokens if isinstance(response, AdaptiveReply) else None,
                             "promptTokens": response.prompt_tokens if isinstance(response, AdaptiveReply) else None,
                             "completionTokens": response.completion_tokens if isinstance(response, AdaptiveReply) else None}
        return {"profile": profile, "roles": results, "sourceIncluded": False}
