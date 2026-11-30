"""Trusted offline enrollment for one guided HTTP caller and provider."""

from dataclasses import dataclass
from hashlib import sha256
import re

from kge_v5.sources.evidence import Locator
from kge_v5.sources.registry import RegistryError, _authorize, _digest


@dataclass(frozen=True)
class GuidedHttpProfile:
    destination_prefix = "offline:"
    enterprise: str
    caller: tuple[str, str]
    provider: tuple[str, str]
    roles: tuple[tuple[str, str, str], tuple[str, str, str]]
    modules: tuple[str, str, str, str]
    reads: tuple[tuple[Locator, str, int], ...]

    def __post_init__(self):
        if (not isinstance(self.enterprise, str) or not self.enterprise
                or any(not isinstance(target, tuple) or len(target) != 2 for target in (self.caller, self.provider))
                or self.caller[0] == self.provider[0]
                or any(not isinstance(repo, str) or not repo or not isinstance(commit, str)
                       or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", commit)
                       for repo, commit in (self.caller, self.provider))
                or not isinstance(self.roles, tuple) or len(self.roles) != 2
                or any(not isinstance(role, tuple) or len(role) != 3 or any(not isinstance(value, str) or not value
                       for value in role) or not role[2].startswith(self.destination_prefix) for role in self.roles)
                or self.roles[0][0] == self.roles[1][0] or self.roles[0][2] == self.roles[1][2]
                or not isinstance(self.modules, tuple) or len(self.modules) != 4
                or not all(isinstance(path, str) for path in self.modules) or len(set(self.modules)) != 4
                or not isinstance(self.reads, tuple) or not 4 <= len(self.reads) <= 8
                or any(not isinstance(row, tuple) or len(row) != 3 for row in self.reads)):
            raise RegistryError("INVALID_GUIDED_HTTP_PROFILE")
        if any(not isinstance(locator, Locator) or locator.start_line is None
               or locator.end_line - locator.start_line >= 64 or not isinstance(digest, str)
               or not re.fullmatch(r"[0-9a-f]{64}", digest) or type(size) is not int or not 1 <= size <= 4096
               for locator, digest, size in self.reads):
            raise RegistryError("INVALID_GUIDED_HTTP_PROFILE")
        if ({locator.path for locator, _, _ in self.reads} != set(self.modules)
                or len({locator for locator, _, _ in self.reads}) != len(self.reads)
                or sum(size for _, _, size in self.reads) > 12 * 1024):
            raise RegistryError("INVALID_GUIDED_HTTP_PROFILE")

    def extents(self):
        return [{"path": location.path, "startLine": location.start_line, "endLine": location.end_line,
                 "contentDigest": digest, "bytes": size} for location, digest, size in self.reads]

    @property
    def digest(self):
        return _digest(("guided-http/1", self.enterprise, self.caller, self.provider,
                        self.roles, self.modules, self.extents()))

    def authorize(self, scope, actor, policy, *, provider=False):
        identity = (scope.enterprise, scope.repository_id, scope.commit)
        if identity != (self.enterprise, *(self.provider if provider else self.caller)):
            raise RegistryError("GUIDED_HTTP_SCOPE_MISMATCH")
        _authorize(actor, policy, "qualify_guided_http", (*identity, self.digest))

    def check_reads(self, reader):
        for location, digest, size in self.reads:
            data = reader.read(location).encode()
            if len(data) != size or sha256(data).hexdigest() != digest:
                raise RegistryError("GUIDED_HTTP_EVIDENCE_MISMATCH")

    def options(self):
        return {"allowed_tools": ("read",), "allowed_paths": self.modules,
                "approved_reads": {location: (digest, size) for location, digest, size in self.reads}}
