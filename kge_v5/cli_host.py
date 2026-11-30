"""Local host configuration and authorization for the command-line entry point."""

import hashlib
import hmac
import json
import os
import re
from pathlib import Path
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from kge_v5.acquisition.adaptive import AdaptiveReply
from kge_v5.acquisition.adaptive_execution import adaptive_role, adaptive_verifier_role
from kge_v5.agents import RoleAdapter
from kge_v5.execution import AdapterFactory, diagnostic_request
from kge_v5.sources.inventory import FixtureInventory, GitHubInventory
from kge_v5.providers.model_ollama import OllamaProvider
from kge_v5.providers.model_codex import CodexProvider
from kge_v5.providers.local_http_qualification import LiveLocalHttpQualification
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


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def _transport(request, timeout, *, response_header="Link"):
    try:
        with build_opener(_NoRedirect()).open(request, timeout=timeout) as response:
            raw = response.read(1024 * 1024 + 1)
            if len(raw) > 1024 * 1024:
                raise RegistryError("BUDGET_EXCEEDED")
            return response.status, json.loads(raw), response.headers.get(response_header)
    except HTTPError as error:
        return error.code, None, None
    except (URLError, OSError, ValueError):
        raise RegistryError("HOST_TRANSPORT_FAILED") from None


class LocalHost:
    """Authenticate against deployment-owned config with explicit operation grants."""

    def __init__(self, config, workspace):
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

        def constructor(settings, role):
            kind = settings.get("type", "https")
            if kind == "ollama":
                return OllamaProvider(settings).adapter()
            if kind == "codex-cli":
                return CodexProvider(settings, role).adapter()
            if kind != "https":
                raise RegistryError("INVALID_HOST_CONFIG")
            url = settings["url"]
            address = urlsplit(url)
            if (address.scheme != "https" or not address.hostname or address.username is not None
                    or address.password is not None or address.fragment or address.query):
                raise RegistryError("INVALID_HOST_CONFIG")

            def invoke(payload):
                headers = {"Content-Type": "application/json"}
                if token_env := settings.get("tokenEnv"):
                    if not (token := os.environ.get(token_env)):
                        raise RegistryError("MODEL_ADAPTER_UNAVAILABLE")
                    headers["Authorization"] = "Bearer " + token
                data = json.dumps(payload, ensure_ascii=True).encode("ascii")
                adaptive = payload.get("role") in {"adaptive-planner", "adaptive-verifier"}
                status, response, usage = _transport(Request(url, data=data, headers=headers), 30,
                                                     response_header="X-KGE-Total-Tokens" if adaptive else "Link")
                if status != 200:
                    raise RegistryError("MODEL_ADAPTER_FAILED")
                if adaptive and isinstance(usage, str) and re.fullmatch(r"[0-9]{1,12}", usage):
                    return AdaptiveReply(response, int(usage))
                return response

            return RoleAdapter(settings["identity"], settings["destination"], invoke, settings["version"])

        models = self.config.get("models", {})
        enrollments = self.config.get("sockShopLocalHttp", {})
        if not isinstance(enrollments, dict) or len(enrollments) > 1 or not enrollments.keys() <= models.keys():
            raise RegistryError("INVALID_LOCAL_HTTP_PROFILE")
        live = {}
        for profile, roles in models.items():
            if profile in enrollments:
                if (not isinstance(roles, dict) or roles.keys() != {"generation", "verification"}
                        or any(not isinstance(settings, dict) or settings.get("type") != "ollama"
                               for settings in roles.values())):
                    raise RegistryError("INVALID_LOCAL_HTTP_PROFILE")
                providers = {name: OllamaProvider(roles[name]) for name in ("generation", "verification")}
                adapters = tuple(provider.live_http_adapter() for provider in providers.values())
                if len({(provider.host, provider.port) for provider in providers.values()}) != 1:
                    raise RegistryError("INVALID_LOCAL_HTTP_PROFILE")
                specs = tuple((role.identity, role.version, role.destination) for role in adapters)
                live[profile] = LiveLocalHttpQualification.from_host_profile(self.enterprise, specs, enrollments[profile])
                profiles[profile] = {name: provider.live_http_adapter for name, provider in providers.items()}
                continue
            profiles[profile] = {name: lambda settings=settings, role=name: constructor(settings, role)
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
