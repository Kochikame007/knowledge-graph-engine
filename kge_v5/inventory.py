"""Provider-neutral metadata pages for V5 onboarding."""

from copy import deepcopy
from typing import Protocol

from kge_v5.registry import RegistryError, _authorize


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


def read_inventory_page(provider: InventoryProvider, enterprise, host, organization, *,
                        actor, policy, cursor=None, limit=100):
    """Authorize a specific metadata scope before invoking its provider."""
    if not all(isinstance(value, str) and value for value in (host, organization)):
        raise RegistryError("NEEDS_INPUT", ("repositoryDiscovery.host", "repositoryDiscovery.organization"))
    if type(limit) is not int or not 1 <= limit <= 100:
        raise RegistryError("INVALID_BUDGET")
    _authorize(actor, policy, "list_repository_metadata", (enterprise, host, organization))
    return provider.list_repositories(host, organization, cursor, limit=limit)
