"""Provider-neutral metadata pages for V5 onboarding."""

from copy import deepcopy
import re
from typing import Protocol
from urllib.parse import parse_qs, urlencode, urlsplit

from kge_v5.sources.registry import RegistryError, _authorize, _load


class InventoryProvider(Protocol):
    def list_repositories(self, host, organization, cursor, *, limit):
        """Return one metadata page without acquiring repository contents."""


class FixtureInventory:
    """Serve synthetic metadata pages for exactly one host and organization."""

    def __init__(self, host, organization, pages):
        self.scope = (host, organization)
        self.pages = {page["cursor"]: deepcopy(page) for page in pages}

    def list_repositories(self, host, organization, cursor, *, limit):
        if (host, organization) != self.scope:
            raise RegistryError("ACCESS_DENIED")
        if cursor not in self.pages:
            raise RegistryError("INVENTORY_INCOMPLETE")
        page = self.pages[cursor]
        if len(page["repositories"]) > limit:
            raise RegistryError("INVENTORY_INCOMPLETE")
        return deepcopy(page)


class GitHubInventory:
    """Translate GitHub repository metadata using a host-owned credential transport."""

    def __init__(self, host, organization, get_json, *, enterprise_server=False,
                 visibility_confirmed=False):
        if (not isinstance(host, str) or not re.fullmatch(r"[A-Za-z0-9.-]+", host)
                or not isinstance(organization, str) or not re.fullmatch(r"[A-Za-z0-9-]+", organization)):
            raise RegistryError("INVALID_SCOPE")
        self.scope = (host, organization)
        self.get_json = get_json
        self.visibility_confirmed = visibility_confirmed is True
        self.api_host = "api.github.com" if host.casefold() == "github.com" else host
        prefix = "/api/v3" if enterprise_server else ""
        self.path = f"{prefix}/orgs/{organization}/repos"

    def list_repositories(self, host, organization, cursor, *, limit):
        if (host, organization) != self.scope:
            raise RegistryError("ACCESS_DENIED")
        if cursor is not None and (not isinstance(cursor, str) or not re.fullmatch(r"[1-9][0-9]{0,8}", cursor)):
            raise RegistryError("INVENTORY_INCOMPLETE")
        query = urlencode({"sort": "full_name", "direction": "asc", "per_page": limit, "page": cursor or 1})
        # The injected transport must disable redirects and bound the response body.
        status, payload, link = self.get_json(f"https://{self.api_host}{self.path}?{query}")
        if status == 429:
            raise RegistryError("RATE_LIMITED")
        if status != 200 or not isinstance(payload, list) or len(payload) > limit:
            raise RegistryError("INVENTORY_INCOMPLETE")
        authorized_paths = {self.path}
        for entry in payload:
            owner = entry.get("owner") if isinstance(entry, dict) else None
            if (isinstance(owner, dict) and isinstance(owner.get("login"), str)
                    and owner["login"].casefold() == organization.casefold()
                    and type(owner.get("id")) is int and owner["id"] > 0):
                prefix = "/api/v3" if self.path.startswith("/api/v3/") else ""
                authorized_paths.add(f"{prefix}/organizations/{owner['id']}/repos")
        next_cursor = None
        if link:
            for part in link.split(","):
                if not (next_link := re.fullmatch(r'\s*<([^>]+)>;\s*rel="next"\s*', part)):
                    continue
                target = urlsplit(next_link[1])
                if (target.scheme != "https" or target.netloc.casefold() != self.api_host.casefold()
                        or target.path not in authorized_paths or target.fragment):
                    raise RegistryError("INVENTORY_INCOMPLETE")
                pages = parse_qs(target.query).get("page", [])
                if (len(pages) != 1 or not re.fullmatch(r"[1-9][0-9]{0,8}", pages[0])
                        or int(pages[0]) <= int(cursor or 1)):
                    raise RegistryError("INVENTORY_INCOMPLETE")
                next_cursor = pages[0]
        items = []
        for entry in payload:
            if not isinstance(entry, dict) or not isinstance(entry.get("owner"), dict):
                raise RegistryError("INVENTORY_INCOMPLETE")
            items.append({
                "id": entry.get("id"), "name": entry.get("name"), "owner": entry["owner"].get("login"),
                "archived": entry.get("archived"), "fork": entry.get("fork"),
                "disabled": entry.get("disabled"), "isTemplate": entry.get("is_template"),
                "defaultBranch": entry.get("default_branch"),
            })
        return {"repositories": items, "nextCursor": next_cursor,
                "completeness": "complete" if self.visibility_confirmed else "unknown"}


def read_inventory_page(provider: InventoryProvider, enterprise, host, organization, *,
                        actor, policy, cursor=None, limit=100):
    """Authorize a specific metadata scope before invoking its provider."""
    if not all(isinstance(value, str) and value for value in (host, organization)):
        raise RegistryError("NEEDS_INPUT", ("repositoryDiscovery.host", "repositoryDiscovery.organization"))
    if type(limit) is not int or not 1 <= limit <= 100:
        raise RegistryError("INVALID_BUDGET")
    _authorize(actor, policy, "list_repository_metadata", (enterprise, host, organization))
    return provider.list_repositories(host, organization, cursor, limit=limit)


_EXCLUSION_FLAGS = {
    "archived": "includeArchived", "fork": "includeForks",
    "disabled": "includeDisabled", "isTemplate": "includeTemplates",
}


def discover_registered_repositories(workspace, provider, enterprise, *, actor, policy,
                                     page_limit=100, max_pages=10):
    """Use the approved registry rule, with independent provider permissions."""
    registry = _load(workspace, enterprise)
    rule = registry.get("repositoryDiscovery")
    if rule is None:
        raise RegistryError("NEEDS_INPUT", ("repositoryDiscovery",))
    app_codes = {item["id"]: item["code"] for item in registry["appCodes"]}
    return discover_repositories(provider, enterprise, rule, app_codes, actor=actor, policy=policy,
                                 page_limit=page_limit, max_pages=max_pages)


def _classify(item, app_codes, rule):
    flag_values = {flag: item.get(flag) for flag in _EXCLUSION_FLAGS}
    if any(type(value) is not bool for value in flag_values.values()):
        return "needsReview", []
    if any(flag_values[flag] and not rule.get(option, False)
           for flag, option in _EXCLUSION_FLAGS.items()):
        return "excluded", []
    normalize = str if rule["caseSensitive"] else str.casefold
    name = normalize(item["name"])
    matches = sorted(app_id for app_id, code in app_codes.items()
                     if name.startswith(normalize(code + rule["delimiter"])))
    return ("nonmatching", []) if not matches else (
        ("candidate", matches) if len(matches) == 1 else ("ambiguous", matches)
    )


def discover_repositories(provider, enterprise, rule, app_codes, *, actor, policy,
                          page_limit=100, max_pages=10):
    """Match authorized provider metadata against the reviewed literal prefix rule."""
    if (not isinstance(rule, dict) or type(rule.get("caseSensitive")) is not bool
            or not isinstance(rule.get("delimiter"), str)
            or not re.fullmatch(r"[-._]+", rule["delimiter"])
            or any(option in rule and type(rule[option]) is not bool for option in _EXCLUSION_FLAGS.values())
            or not isinstance(app_codes, dict)
            or any(not isinstance(code, str) or not code for code in app_codes.values())):
        raise RegistryError("INVALID_SCOPE")
    host, organization = rule.get("host"), rule.get("organization")
    if (not isinstance(host, str) or not re.fullmatch(r"[A-Za-z0-9.-]+", host)
            or not isinstance(organization, str) or not re.fullmatch(r"[A-Za-z0-9-]+", organization)):
        raise RegistryError("INVALID_SCOPE")
    if type(max_pages) is not int or not 1 <= max_pages <= 100:
        raise RegistryError("INVALID_BUDGET")

    entries = {}
    conflicted = set()
    diagnostics = set()
    cursor = None
    cursors = set()
    for _ in range(max_pages):
        try:
            page = read_inventory_page(provider, enterprise, host, organization, actor=actor,
                                       policy=policy, cursor=cursor, limit=page_limit)
        except RegistryError as error:
            if error.code not in {"INVENTORY_INCOMPLETE", "RATE_LIMITED"}:
                raise
            diagnostics.add(error.code)
            break
        if (not isinstance(page, dict) or not isinstance(page.get("repositories"), list)
                or len(page["repositories"]) > page_limit
                or "nextCursor" not in page):
            diagnostics.add("INVENTORY_INCOMPLETE")
            break
        if page.get("completeness") not in (None, "complete"):
            diagnostics.add("INVENTORY_INCOMPLETE")
        for item in page["repositories"]:
            if (not isinstance(item, dict) or type(item.get("id")) is not int or item["id"] < 1
                    or not isinstance(item.get("name"), str)
                    or not re.fullmatch(r"[A-Za-z0-9._-]+", item["name"])
                    or not isinstance(item.get("owner"), str)
                    or item["owner"].casefold() != organization.casefold()):
                diagnostics.add("INVALID_PROVIDER_METADATA")
                continue
            provider_id = f"github:{host.lower()}:{item['id']}"
            safe = {key: item.get(key) for key in ("id", "name", "owner", *_EXCLUSION_FLAGS)}
            branch = item.get("defaultBranch")
            safe["defaultBranch"] = branch if isinstance(branch, str) and re.fullmatch(r"[A-Za-z0-9._/-]+", branch) else None
            if entries.setdefault(provider_id, safe) != safe:
                conflicted.add(provider_id)
                diagnostics.add("CONFLICTING_PROVIDER_METADATA")
        cursor = page["nextCursor"]
        if cursor is None:
            break
        if not isinstance(cursor, str) or not cursor or cursor in cursors:
            diagnostics.add("INVENTORY_INCOMPLETE")
            break
        cursors.add(cursor)
    else:
        diagnostics.add("INVENTORY_INCOMPLETE")

    candidates = []
    for provider_id, item in sorted(entries.items()):
        disposition, matches = ("needsReview", []) if provider_id in conflicted else _classify(item, app_codes, rule)
        candidates.append({"providerId": provider_id, **item, "disposition": disposition, "appCodeIds": matches})
    return {
        "completeness": "incomplete" if diagnostics else "complete",
        "diagnostics": sorted(diagnostics),
        "repositories": candidates,
    }
