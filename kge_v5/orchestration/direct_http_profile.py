"""Deployment-owned enrollment for reviewed direct HTTP guided checkpoints."""

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
from types import MappingProxyType

from kge_v5.graph.conditional_http import LITERAL_GET_RULE
from kge_v5.sources.evidence import Locator, ReviewedInventory
from kge_v5.sources.registry import RegistryError, _authorize, _digest, _valid_id
from kge_v5.sources.source import _git


_REAL_GETABREAK = {
    "580dec77b19e5240fadf2a64f7c8c210f9e64e04", "68200cb41c3edd52e958de53dda11ad004035b41",
    "45be718743621ddd07045c6b5a458d6621e9109e", "115d96337511e30ca48a2172df6e938205c5853e",
}
_GIT_ID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
_FIXTURE_ORIGIN = re.compile(r"https://fixture\.invalid/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*\.git")
EXACT_DIRECT_HTTP = "getabreak-exact-native"
_EXACT_INVENTORY_DIGEST = "2b4fdd72987cd548526ea5198334af9e277d33c4656923c592c7fe5c18399a93"


@dataclass(frozen=True)
class SyntheticDirectHttp:
    profile = "getabreak-synthetic"

    enterprise: str
    sources: tuple
    caller_path: str
    objective: str
    service_key: str
    max_files: int
    timeout: int

    @classmethod
    def from_host(cls, enterprise, record):
        columns = ("repositoryId", "commit", "tree", "origin")
        if (not isinstance(record, dict)
                or record.keys() != {"version", "caller", "provider", "callerPath", "objective", "serviceKey", "limits"}
                or type(record["version"]) is not int or record["version"] != 1):
            raise RegistryError("INVALID_LOCAL_HTTP_PROFILE")
        sources = (record["caller"], record["provider"])
        for source in sources:
            if (not isinstance(source, dict) or source.keys() != set(columns)
                    or not all(isinstance(value, str) for value in source.values())
                    or not _valid_id(source["repositoryId"], "repo")
                    or not _FIXTURE_ORIGIN.fullmatch(source["origin"])
                    or any(not _GIT_ID.fullmatch(source[key]) or source[key] in _REAL_GETABREAK
                           for key in ("commit", "tree"))):
                raise RegistryError("INVALID_LOCAL_HTTP_PROFILE")
        limits, path, objective, key = (record[item] for item in ("limits", "callerPath", "objective", "serviceKey"))
        if (any(sources[0][field] == sources[1][field] for field in columns)
                or not isinstance(path, str) or not path.endswith(".ts") or Locator(path).path != path
                or not isinstance(objective, str) or not objective.strip() or len(objective) > 1024
                or not isinstance(key, str) or not re.fullmatch(r"http-[0-9a-f]{64}", key)
                or not isinstance(limits, dict) or limits.keys() != {"maxFiles", "timeout"}
                or type(limits["maxFiles"]) is not int or not 1 <= limits["maxFiles"] <= 500
                or type(limits["timeout"]) is not int or not 1 <= limits["timeout"] <= 120):
            raise RegistryError("INVALID_LOCAL_HTTP_PROFILE")
        return cls(enterprise, tuple(tuple(source[field] for field in columns) for source in sources),
                   path, objective, key, limits["maxFiles"], limits["timeout"])

    @property
    def caller(self):
        return self.sources[0][:2]

    @property
    def provider(self):
        return self.sources[1][:2]

    @property
    def digest(self):
        return _digest(("getabreak-synthetic/1", LITERAL_GET_RULE, self.enterprise, self.sources,
                        self.caller_path, self.objective, self.service_key, self.max_files, self.timeout))

    def check_intake(self, intake):
        expected = {(repo, commit, origin) for repo, commit, _, origin in self.sources}
        sources = intake["sources"]
        if (len(sources) != 2 or {(row["repositoryId"], row.get("commit"), row["location"]) for row in sources} != expected
                or intake["mode"] != "deterministic" or intake.get("objective") != self.objective
                or intake.get("supervisedExchange")):
            raise RegistryError("GUIDED_HTTP_SCOPE_MISMATCH")

    def authorize(self, scope, actor, policy, *, provider=False):
        identity = (scope.enterprise, scope.repository_id, scope.commit)
        if identity != (self.enterprise, *(self.provider if provider else self.caller)):
            raise RegistryError("GUIDED_HTTP_SCOPE_MISMATCH")
        _authorize(actor, policy, "qualify_guided_http", (*identity, self.digest))

    def check_checkout(self, scope, binding):
        _, commit, tree, origin = next(row for row in self.sources if row[0] == scope.repository_id)
        if (scope.commit != commit or binding.expected_origin != origin
                or _git(binding.root, "rev-parse", f"{commit}^{{tree}}").decode("ascii").strip() != tree):
            raise RegistryError("GUIDED_HTTP_SCOPE_MISMATCH")


@dataclass(frozen=True)
class ExactDirectHttp(SyntheticDirectHttp):
    profile = EXACT_DIRECT_HTTP
    inventory_digest: str
    inventories: tuple[ReviewedInventory, ReviewedInventory]

    @classmethod
    def from_host(cls, enterprise, record):
        if (not isinstance(record, dict)
                or record.keys() != {"version", "callerRepositoryId", "providerRepositoryId", "objective", "inventoryPath"}
                or type(record["version"]) is not int or record["version"] != 1):
            raise RegistryError("INVALID_LOCAL_HTTP_PROFILE")
        caller, provider = (record[field] for field in ("callerRepositoryId", "providerRepositoryId"))
        objective, path = record["objective"], record["inventoryPath"]
        if (caller == provider or not all(_valid_id(repo, "repo") for repo in (caller, provider))
                or not isinstance(objective, str) or not objective.strip() or len(objective) > 1024
                or not isinstance(path, str) or not Path(path).is_absolute()):
            raise RegistryError("INVALID_LOCAL_HTTP_PROFILE")
        try:
            with Path(path).open("rb") as stream:
                raw = stream.read(128 * 1024 + 1)
        except OSError:
            raise RegistryError("REVIEWED_INVENTORY_MISMATCH") from None
        if len(raw) > 128 * 1024 or hashlib.sha256(raw).hexdigest() != _EXACT_INVENTORY_DIGEST:
            raise RegistryError("REVIEWED_INVENTORY_MISMATCH")
        inventory = json.loads(raw)
        if (inventory["version"] != 1 or inventory["mode"] != "native-only-proposed"
                or inventory["mapping"]["target"] != "backend"):
            raise RegistryError("REVIEWED_INVENTORY_MISMATCH")
        sources, rules = [], []
        caller_path = Locator(inventory["frontend"]["decisive"]["path"]).path
        for repo, side in ((caller, "frontend"), (provider, "backend")):
            row = inventory[side]
            sources.append((repo, row["commit"], row["tree"], row["origin"]))
            content = _reviewed_rows(row["baselineContents"])
            excluded = _reviewed_rows(row["excluded"])
            proof = _reviewed_rows(row["proofContents"])
            java = frozenset(path for path in content if path.casefold().endswith(".java"))
            expected = java if side == "backend" else {caller_path}
            if (proof.keys() != expected or not all(content.get(path) == identity for path, identity in proof.items())
                    or set(content) & set(excluded) or len(content) > row["inventory"]["files"]
                    or not 1 <= row["inventory"]["files"] <= 108
                    or row["contentUpperBound"] != {"files": len(content), "bytes": sum(size for _, size in content.values())}
                    or any(not path.endswith(".java") for path in java)):
                raise RegistryError("REVIEWED_INVENTORY_MISMATCH")
            rules.append(ReviewedInventory(MappingProxyType(content), MappingProxyType(excluded), java,
                                           row["inventory"]["files"], row["inventory"]["bytes"]))
        return cls(enterprise, tuple(sources), caller_path, objective, inventory["mapping"]["serviceKey"],
                   108, 30, _EXACT_INVENTORY_DIGEST, tuple(rules))

    @property
    def digest(self):
        return _digest((self.profile, 1, LITERAL_GET_RULE, self.inventory_digest, self.enterprise, self.sources,
                        self.caller_path, self.objective, self.service_key, self.max_files, self.timeout))

    def inventory_for(self, scope):
        return self.inventories[scope.repository_id == self.provider[0]]


def _reviewed_rows(rows):
    result = {}
    for row in rows:
        path = Locator(row["path"]).path
        if (row.keys() != {"path", "gitObject", "bytes"} or path in result
                or not _GIT_ID.fullmatch(row["gitObject"]) or type(row["bytes"]) is not int or row["bytes"] < 0):
            raise RegistryError("REVIEWED_INVENTORY_MISMATCH")
        result[path] = row["gitObject"], row["bytes"]
    return result
