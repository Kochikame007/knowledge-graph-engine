"""Deployment-owned enrollment for the synthetic direct HTTP guided checkpoint."""

from dataclasses import dataclass
import re

from kge_v5.graph.conditional_http import LITERAL_GET_RULE
from kge_v5.sources.evidence import Locator
from kge_v5.sources.registry import RegistryError, _authorize, _digest, _valid_id
from kge_v5.sources.source import _git


_REAL_GETABREAK = {
    "580dec77b19e5240fadf2a64f7c8c210f9e64e04", "68200cb41c3edd52e958de53dda11ad004035b41",
    "45be718743621ddd07045c6b5a458d6621e9109e", "115d96337511e30ca48a2172df6e938205c5853e",
}
_GIT_ID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
_FIXTURE_ORIGIN = re.compile(r"https://fixture\.invalid/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*\.git")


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
