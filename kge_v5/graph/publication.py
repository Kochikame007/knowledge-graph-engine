"""Review, approve and atomically publish immutable V5 graph revisions."""

from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile

from kge_v5.graph.compiler import canonical_json, compile_graph
from kge_v5.sources.registry import RegistryError, _authorize, _digest
from kge_v5.sources.source import SourceScope


_UNBOUND_HEAD = object()


def _file(directory, identifier, prefix):
    if not isinstance(identifier, str) or not re.fullmatch(rf"{prefix}:[a-f0-9]{{64}}", identifier):
        raise RegistryError("INVALID_ID")
    return directory / (identifier.split(":", 1)[1] + ".json")


def _read(path, *, missing="NOT_FOUND"):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        if missing is None:
            return None
        raise RegistryError(missing) from None
    except (ValueError, UnicodeError):
        raise RegistryError("STORE_CORRUPT") from None


def _atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = None
    try:
        with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as output:
            pending = Path(output.name)
            output.write(canonical_json(data) + "\n")
            output.flush()
            os.fsync(output.fileno())
        os.replace(pending, path)
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)


def _immutable(path, data):
    existing = _read(path, missing=None)
    if existing is None:
        _atomic(path, data)
    elif existing != data:
        raise RegistryError("STORE_CONFLICT")


@contextmanager
def _locked(directory, name):
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / name).open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RegistryError("STORE_BUSY") from None
        yield


def _timestamp():
    return datetime.now(timezone.utc).isoformat()


class RevisionStore:
    """File store for a trusted runtime and one enterprise namespace."""

    def __init__(self, directory, enterprise):
        from kge_v5.proof.verification import VerificationLedger

        self.directory = Path(directory)
        self.enterprise = enterprise
        self.verification_ledger = VerificationLedger(self.directory / "verification", enterprise)

    def _pointer(self):
        pointer = _read(self.directory / "active.json", missing=None)
        if pointer is not None and pointer.get("enterpriseId") != self.enterprise:
            raise RegistryError("INVALID_SCOPE")
        return pointer

    def _graph(self, revision):
        graph = _read(_file(self.directory / "revisions", revision, "rev"))
        if graph.get("revision") != revision or _digest(
            {key: value for key, value in graph.items() if key != "revision"}
        ) != revision.removeprefix("rev:"):
            raise RegistryError("STORE_CORRUPT")
        return graph

    def _proposal(self, proposal_id):
        path = _file(self.directory / "proposals", proposal_id, "kcp")
        data = _read(path)
        if (data.get("enterpriseId") != self.enterprise or data.get("id") != proposal_id
                or _digest({key: value for key, value in data.items() if key not in {"id", "digest"}})
                != data.get("digest") or proposal_id != "kcp:" + data["digest"]):
            raise RegistryError("STORE_CORRUPT")
        return data

    def _check_verified_graph(self, graph, contributions, registry, source, *, rollback=False, additional_sources=()):
        if contributions is None:
            from kge_v5.graph.ontology import VERIFIED_VERSIONS

            if (registry is not None or graph.get("ontologyVersion") in VERIFIED_VERSIONS
                    or any(row.get("deploymentBuild") == 1 or row.get("angularHttpCaller") == 1
                           for group in ("concepts", "assertions", "bindings")
                           for row in graph[group].values())):
                raise RegistryError("VERIFICATION_REQUIRED")
            return
        from kge_v5.graph.reconcile import reconcile

        if (not isinstance(registry, dict) or registry.get("enterpriseId") != self.enterprise
                or registry.get("revision") != source["registryRevision"]):
            raise RegistryError("VERIFICATION_MISMATCH")
        for scoped in (() if rollback else (source, *additional_sources)):
            if scoped["registryRevision"] != source["registryRevision"]:
                raise RegistryError("VERIFICATION_MISMATCH")
            repository = scoped["repositoryId"]
            snapshot = "snap:" + _digest({"enterprise": self.enterprise, "repository": repository,
                                           "commit": scoped["commit"]})
            if contributions.get(repository, {}).get("snapshotId") != snapshot:
                raise RegistryError("VERIFICATION_MISMATCH")
        if compile_graph(reconcile(registry, contributions, ledger=self.verification_ledger)) != graph:
            raise RegistryError("VERIFICATION_MISMATCH")

    def propose(self, model, scope, *, base_revision, actor, policy, diff=None, contributions=None, registry=None, additional_scopes=()):
        """Compile and stage a review document from a trusted scoped extraction."""
        scopes = (scope, *additional_scopes)
        if any(not isinstance(item, SourceScope) or item.enterprise != self.enterprise for item in scopes):
            raise RegistryError("SOURCE_SCOPE_REQUIRED")
        sources = [{"repositoryId": item.repository_id, "commit": item.commit,
                    "registryRevision": item.registry_revision} for item in scopes]
        owners = {item.repository_id for item in scopes}
        if len(owners) != len(scopes) or (additional_scopes and contributions is None):
            raise RegistryError("INVALID_SCOPE")
        for item in scopes:
            _authorize(actor, policy, "stage_change", (self.enterprise, item.repository_id, item.commit))
        source = sources[0]
        graph = compile_graph(model)
        self._check_verified_graph(graph, contributions, registry, source, additional_sources=sources[1:])
        with _locked(self.directory, "publisher.lock"):
            active = self._pointer()
            if base_revision != (active["revision"] if active else None):
                raise RegistryError("STALE_BASE")
            if (active is not None and contributions is None
                    and "contributions" in self._proposal(active["proposalId"])):
                raise RegistryError("VERIFICATION_REQUIRED")
            accepted = self._graph(active["revision"]) if active is not None else {}
            changes = {}
            for group in ("concepts", "assertions", "evidence", "engineering", "bindings", "aliases", "tombstones"):
                before, after = accepted.get(group, {}), graph.get(group, {})
                changes[group] = {
                    "added": sorted(after.keys() - before.keys()),
                    "retired": sorted(before.keys() - after.keys()),
                    "updated": sorted(key for key in before.keys() & after.keys() if before[key] != after[key]),
                }
            changed_engineering = changes["engineering"]
            for keys in changed_engineering.values():
                for key in keys:
                    if key not in owners and (
                            accepted.get("engineering", {}).get(key) or graph["engineering"].get(key)):
                        raise RegistryError("OUTSIDE_CONTRIBUTION")
            for field in ("coverage", "coverageReports"):
                old_coverage, new_coverage = accepted.get(field, {}), graph.get(field, {})
                if any(key not in owners and old_coverage.get(key) != new_coverage.get(key)
                       for key in old_coverage.keys() | new_coverage.keys()):
                    raise RegistryError("OUTSIDE_CONTRIBUTION")
            for group in ("concepts", "assertions", "evidence", "tombstones"):
                before, after = accepted.get(group, {}), graph.get(group, {})
                for key in before.keys() | after.keys():
                    if before.get(key) == after.get(key):
                        continue
                    if group == "tombstones" and key in before:
                        raise RegistryError("RETIRED_ID_REUSED")
                    for item in (before.get(key), after.get(key)):
                        if item is None:
                            continue
                        owner = item.get("contributionId", item.get("repositoryId"))
                        if owner is None and group in {"concepts", "assertions"}:
                            _authorize(actor, policy, "include_registry_revision",
                                       (self.enterprise, scope.registry_revision))
                        elif owner not in owners:
                            raise RegistryError("OUTSIDE_CONTRIBUTION")
            payload = {"enterpriseId": self.enterprise, "baseRevision": base_revision, "source": source,
                       "proposedBy": actor, "graph": graph, "diff": changes, "report": diff}
            if additional_scopes:
                payload["sources"] = sources
                prior = self._proposal(active["proposalId"]).get("contributions", {}) if active else {}
                if any(prior.get(repo) != contributions.get(repo)
                       for repo in (prior.keys() | contributions.keys()) - owners):
                    raise RegistryError("OUTSIDE_CONTRIBUTION")
            if contributions is not None:
                payload["contributions"] = contributions
                payload["registry"] = registry
            digest = _digest(payload)
            proposal = {"id": "kcp:" + digest, "digest": digest, **payload}
            _immutable(_file(self.directory / "proposals", proposal["id"], "kcp"), proposal)
        return proposal

    def propose_rollback(self, target_revision, *, actor, policy):
        """Stage restoration of a reachable published revision for separate review."""
        _authorize(actor, policy, "stage_rollback", (self.enterprise, target_revision))
        with _locked(self.directory, "publisher.lock"):
            active = self._pointer()
            target = next((entry for entry in self._history() if entry["revision"] == target_revision), None)
            if target is None:
                raise RegistryError("NOT_FOUND")
            if active["revision"] == target_revision:
                raise RegistryError("ALREADY_ACTIVE")
            graph = self._graph(target_revision)
            payload = {"enterpriseId": self.enterprise, "baseRevision": active["revision"],
                       "source": target["source"], "proposedBy": actor, "graph": graph,
                       "kind": "rollback", "restoresPublicationId": target["publicationId"]}
            original = self._proposal(target["proposalId"])
            contributions = original.get("contributions")
            if contributions is not None:
                payload["contributions"] = contributions
                payload["registry"] = original.get("registry")
            elif "contributions" in self._proposal(active["proposalId"]):
                raise RegistryError("VERIFICATION_REQUIRED")
            self._check_verified_graph(graph, contributions, payload.get("registry"), payload["source"], rollback=True)
            digest = _digest(payload)
            proposal = {"id": "kcp:" + digest, "digest": digest, **payload}
            _immutable(_file(self.directory / "proposals", proposal["id"], "kcp"), proposal)
            return proposal

    def review(self, proposal_id, *, actor, policy):
        _authorize(actor, policy, "review_change", (self.enterprise, proposal_id))
        return self._proposal(proposal_id)

    def approve(self, proposal_id, reviewed_digest, *, actor, policy, expected_head=_UNBOUND_HEAD):
        _authorize(actor, policy, "approve_change", (self.enterprise, proposal_id))
        proposal = self._proposal(proposal_id)
        if reviewed_digest != proposal["digest"]:
            raise RegistryError("APPROVAL_MISMATCH")
        if actor == proposal["proposedBy"]:
            raise RegistryError("SELF_APPROVAL")
        path = _file(self.directory / "approvals", proposal_id, "kcp")
        with _locked(self.directory, "publisher.lock"):
            self._check_rejected(proposal_id)
            active = self._pointer()
            if expected_head is not _UNBOUND_HEAD and active != expected_head:
                raise RegistryError("STALE_BASE")
            if proposal["baseRevision"] != (active["revision"] if active else None):
                raise RegistryError("STALE_BASE")
            self._check_verified_graph(proposal["graph"], proposal.get("contributions"), proposal.get("registry"),
                                       proposal["source"], rollback=proposal.get("kind") == "rollback",
                                       additional_sources=proposal.get("sources", [])[1:])
            previous = _read(path, missing=None)
            if previous is not None:
                return previous
            record = {"proposalId": proposal_id, "candidateDigest": reviewed_digest,
                      "baseRevision": proposal["baseRevision"], "actor": actor, "timestamp": _timestamp()}
            _immutable(path, record)
        return record

    def _check_rejected(self, proposal_id):
        path = _file(self.directory / "rejections", proposal_id, "kcp")
        if _read(path, missing=None) is not None:
            raise RegistryError("PROPOSAL_REJECTED")

    def reject(self, proposal_id, *, actor, policy):
        _authorize(actor, policy, "reject_change", (self.enterprise, proposal_id))
        with _locked(self.directory, "publisher.lock"):
            self._proposal(proposal_id)
            if any(item["proposalId"] == proposal_id for item in self._history()):
                raise RegistryError("ALREADY_PUBLISHED")
            path = _file(self.directory / "rejections", proposal_id, "kcp")
            if _read(path, missing=None) is None:
                _immutable(path, {"proposalId": proposal_id, "actor": actor, "timestamp": _timestamp()})

    def publish(self, proposal_id, *, actor, policy, expected_head=_UNBOUND_HEAD):
        _authorize(actor, policy, "publish_change", (self.enterprise, proposal_id))
        with _locked(self.directory, "publisher.lock"):
            self._check_rejected(proposal_id)
            proposal = self._proposal(proposal_id)
            approved = _read(_file(self.directory / "approvals", proposal_id, "kcp"), missing="APPROVAL_REQUIRED")
            if (approved["proposalId"] != proposal_id or approved["candidateDigest"] != proposal["digest"]
                    or approved["baseRevision"] != proposal["baseRevision"]
                    or approved["actor"] == proposal["proposedBy"]):
                raise RegistryError("APPROVAL_MISMATCH")
            active = self._pointer()
            if expected_head is not _UNBOUND_HEAD and active != expected_head:
                raise RegistryError("STALE_BASE")
            if active and active.get("proposalId") == proposal_id:
                return active
            if proposal["baseRevision"] != (active["revision"] if active else None):
                raise RegistryError("STALE_BASE")
            source = proposal["source"]
            graph = proposal["graph"]
            rollback = proposal.get("kind") == "rollback"
            if rollback:
                _authorize(actor, policy, "publish_rollback", (self.enterprise, graph["revision"]))
            else:
                for scoped in proposal.get("sources", [source]):
                    _authorize(actor, policy, "publish_source_revision", (self.enterprise,
                               scoped["repositoryId"], scoped["commit"], scoped["registryRevision"]))
            if compile_graph(graph) != graph:
                raise RegistryError("STORE_CORRUPT")
            self._check_verified_graph(graph, proposal.get("contributions"), proposal.get("registry"),
                                       source, rollback=rollback, additional_sources=proposal.get("sources", [])[1:])
            audit = {
                "enterpriseId": self.enterprise, "proposalId": proposal_id, "revision": graph["revision"],
                "previousPublicationId": active["publicationId"] if active else None,
                "approvedBy": approved["actor"], "publishedBy": actor, "source": source,
            }
            if "sources" in proposal:
                audit["sources"] = proposal["sources"]
            if rollback:
                audit.update(kind="rollback", restoresPublicationId=proposal["restoresPublicationId"],
                             sourceFreshness="unknown")
            publication_id = "pub:" + _digest(audit)
            active = {**audit, "publicationId": publication_id}
            _immutable(_file(self.directory / "revisions", graph["revision"], "rev"), graph)
            _immutable(_file(self.directory / "audit", publication_id, "pub"), active)
            self._switch(active)
            return active

    def _switch(self, pointer):
        _atomic(self.directory / "active.json", pointer)

    def published(self, *, actor, policy):
        """Pin the current revision; provisional records are never returned."""
        _authorize(actor, policy, "read_revision", self.enterprise)
        pointer = self._pointer()
        return self._graph(pointer["revision"]) if pointer else None

    def history(self, *, actor, policy):
        _authorize(actor, policy, "read_publication_history", self.enterprise)
        return self._history()

    def _history(self):
        seen = set()
        entry = self._pointer()
        while entry is not None:
            item_id = entry["publicationId"]
            if (item_id in seen or item_id != "pub:" + _digest({
                key: value for key, value in entry.items() if key != "publicationId"
            })):
                raise RegistryError("STORE_CORRUPT")
            seen.add(item_id)
            yield entry
            link = entry["previousPublicationId"]
            entry = _read(_file(self.directory / "audit", link, "pub")) if link else None
