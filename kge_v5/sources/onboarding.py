"""Durable source onboarding state in a host-controlled local directory."""

from pathlib import Path
from urllib.parse import urlsplit

from kge_v5.graph.publication import _atomic, _file, _immutable, _locked, _read
from kge_v5.sources.registry import RegistryError, _authorize, _digest, _load
from kge_v5.sources.source import LocalBinding, SourceScope, approve_source_scope


class SourceOnboarding:
    """Keep machine bindings and exact source approvals outside portable knowledge."""

    def __init__(self, workspace, state_directory, enterprise):
        self.workspace = workspace
        self.state_directory = Path(state_directory).resolve()
        if self.state_directory.is_relative_to(Path(workspace).resolve()):
            raise RegistryError("INVALID_SCOPE", ("stateDirectory",))
        self.enterprise = enterprise

    def bind(self, binding, *, actor, policy):
        if not isinstance(binding, LocalBinding) or not Path(binding.root).is_absolute():
            raise RegistryError("INVALID_SCOPE", ("binding.root",))
        if binding.expected_origin:
            origin = urlsplit(binding.expected_origin)
            if (origin.query or origin.fragment or origin.password is not None
                    or origin.scheme in {"http", "https"} and origin.username is not None):
                raise RegistryError("INVALID_SCOPE", ("binding.expectedOrigin",))
        _authorize(actor, policy, "bind_local_source",
                   (self.enterprise, binding.repository_id, binding.root))
        registry = _load(self.workspace, self.enterprise)
        if not any(item["id"] == binding.repository_id for item in registry["repositories"]):
            raise RegistryError("INVALID_SCOPE", ("repositoryId",))
        path = self._binding_file(binding.repository_id)
        with _locked(self.state_directory, "onboarding.lock"):
            _atomic(path, {"repositoryId": binding.repository_id, "root": str(binding.root),
                           "expectedOrigin": binding.expected_origin})

    def _binding_file(self, repository):
        key = "binding:" + _digest((self.enterprise, repository))
        return _file(self.state_directory / "bindings", key, "binding")

    def approve(self, proposal, reviewed_digest, *, actor, policy):
        if not isinstance(proposal, dict) or proposal.get("enterprise") != self.enterprise:
            raise RegistryError("INVALID_SCOPE")
        scope = approve_source_scope(self.workspace, proposal, reviewed_digest, actor=actor, policy=policy)
        approval_id = "source:" + reviewed_digest
        path = _file(self.state_directory / "approvals", approval_id, "source")
        payload = {"proposal": proposal, "approvedBy": scope.approved_by}
        with _locked(self.state_directory, "onboarding.lock"):
            _immutable(path, payload)
        return approval_id

    def resume(self, approval_id, *, actor, policy):
        _authorize(actor, policy, "resume_source_onboarding", (self.enterprise, approval_id))
        record = _read(_file(self.state_directory / "approvals", approval_id, "source"),
                       missing="SOURCE_SCOPE_REQUIRED")
        proposal = {key: value for key, value in record["proposal"].items() if key != "digest"}
        if proposal.get("enterprise") != self.enterprise or approval_id != "source:" + _digest(proposal):
            raise RegistryError("STORE_CORRUPT")
        registry = _load(self.workspace, self.enterprise)
        if proposal["registry_revision"] != registry["revision"]:
            raise RegistryError("REGISTRY_STALE_BASE")
        repository = proposal["repository_id"]
        binding = _read(self._binding_file(repository), missing="SOURCE_NOT_FOUND")
        if binding["repositoryId"] != repository:
            raise RegistryError("STORE_CORRUPT")
        root = Path(binding["root"])
        _authorize(actor, policy, "read_local_source", (self.enterprise, repository, proposal["commit"], root))
        scope = SourceScope(self.enterprise, proposal["registry_revision"], repository,
                            proposal["commit"], record["approvedBy"])
        return scope, LocalBinding(repository, root, binding["expectedOrigin"])
