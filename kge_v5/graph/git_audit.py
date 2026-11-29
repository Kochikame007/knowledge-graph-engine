"""Recoverable Git audit recording for accepted V5 publications."""

import json
from pathlib import Path
import subprocess

from kge_v5.graph.compiler import canonical_json
from kge_v5.sources.registry import RegistryError, _authorize
from kge_v5.sources.source import _git_environment


class GitPublicationAudit:
    """Record accepted snapshots on a dedicated ref in an approved audit repository."""

    ref = "refs/kge/publications"

    def __init__(self, repository):
        self.repository = Path(repository).resolve()

    def _git(self, *args, data=None, missing=False):
        command = ["git", "-C", str(self.repository), "-c", "core.fsmonitor=false",
                   "-c", f"core.hooksPath={self.repository / '.git/kge-disabled-hooks'}", *args]
        try:
            result = subprocess.run(command, input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    env=_git_environment(), timeout=15, check=False)
        except (OSError, subprocess.SubprocessError):
            raise RegistryError("AUDIT_WRITE_FAILED") from None
        if missing and result.returncode == 1:
            return None
        if result.returncode:
            raise RegistryError("AUDIT_WRITE_FAILED")
        return result.stdout

    def sync(self, store, *, actor, policy):
        """Replay accepted file audit records missing from Git in chronological order."""
        _authorize(actor, policy, "write_publication_audit", (store.enterprise, self.repository))
        if not (self.repository / ".git").is_dir():
            raise RegistryError("INVALID_SCOPE", ("auditRepository",))
        records = list(reversed(list(store.history(actor=actor, policy=policy))))
        tip = self._git("rev-parse", "--verify", "--quiet", self.ref, missing=True)
        old = tip.decode("ascii").strip() if tip else None
        if old is not None:
            recorded = json.loads(self._git("show", f"{old}:snapshot.json"))
            index = next((i for i, entry in enumerate(records) if entry == recorded.get("publication")), None)
            if index is None:
                raise RegistryError("AUDIT_BASE_MISMATCH")
            records = records[index + 1:]
        for publication in records:
            data = {"publication": publication, "graph": store._graph(publication["revision"])}
            blob = self._git("hash-object", "-w", "--stdin",
                             data=canonical_json(data).encode("ascii")).strip()
            tree = self._git("mktree", data=b"100644 blob " + blob + b"\tsnapshot.json\n").decode("ascii").strip()
            parent = ["-p", old] if old else []
            commit = self._git("commit-tree", tree, *parent, "-m",
                               "Record KGE " + publication["publicationId"]).decode("ascii").strip()
            self._git("update-ref", self.ref, commit, old or "0" * len(commit))
            old = commit
        return len(records)
