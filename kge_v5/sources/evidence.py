"""Bounded evidence reads and provenance from approved immutable snapshots."""

from dataclasses import dataclass
import hashlib
from pathlib import PurePosixPath
import re
from types import MappingProxyType

from kge_v5.sources.registry import RegistryError, _authorize, _digest, _load
from kge_v5.sources.source import _checkout_root, _checked_commit, _git, discover_local_source, snapshot_identity


_CREDENTIALS = (
    re.compile(r"(?i)\b((?:authorization\s*:\s*)?bearer[ \t]+)[^\s,;]+"),
    re.compile(r"(?i)\b((?:password|passwd|secret|token|api[-_. ]?key)\s*[:=]\s*)"
               r"""(?:"[^"\r\n]*"|'[^'\r\n]*'|[^\s,;]+)"""),
    re.compile(r"()\b(?:gh[pousr]_[A-Za-z0-9_]{12,}|github_pat_[A-Za-z0-9_]{12,}|(?:AKIA|ASIA)[A-Z0-9]{16})\b"),
    re.compile(r"(?i)\b(https?://)[^\s/@]+@"),
)
_KEY_BLOCK = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[^\r\n]*[\s\S]*?"
                        r"(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)")


def redact(text, protected_values=()):
    """Redact recognized credentials and exact host-supplied sensitive literals."""
    protected_values = tuple(protected_values)
    text = _KEY_BLOCK.sub(lambda match: "[REDACTED]" + "\n" * match[0].count("\n"), text)
    if any(not isinstance(value, str) or not value or "\n" in value or "\r" in value
           for value in protected_values):
        raise RegistryError("INVALID_REDACTION_POLICY")
    for value in sorted(set(protected_values), key=lambda value: (-len(value), value)):
        text = text.replace(value, "[REDACTED]")
    for pattern in _CREDENTIALS:
        text = pattern.sub(r"\1[REDACTED]", text)
    return text


def reject_sensitive_intake(value, protected_values=()):
    """Reject recognized credentials before any context persistence or adapter egress."""
    if isinstance(value, str):
        if redact(value, protected_values) != value:
            raise RegistryError("SENSITIVE_INTAKE")
    elif isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise RegistryError("INVALID_SCHEMA")
            if re.fullmatch(r"(?i)password|passwd|secret|token|authorization|api[-_ ]?key", key) and item:
                raise RegistryError("SENSITIVE_INTAKE")
            reject_sensitive_intake(item, protected_values)
    elif isinstance(value, list):
        for item in value:
            reject_sensitive_intake(item, protected_values)


@dataclass(frozen=True)
class Locator:
    path: str
    start_line: int | None = None
    end_line: int | None = None

    def __post_init__(self):
        if not isinstance(self.path, str) or "\\" in self.path or ":" in self.path:
            raise RegistryError("UNSAFE_PATH")
        normalized = PurePosixPath(self.path)
        if (normalized.is_absolute() or str(normalized) != self.path or self.path == "."
                or ".." in normalized.parts):
            raise RegistryError("UNSAFE_PATH")
        if self.start_line is None and self.end_line is None:
            return
        if (type(self.start_line) is not int or type(self.end_line) is not int
                or not 1 <= self.start_line <= self.end_line):
            raise RegistryError("INVALID_LOCATOR")


@dataclass(frozen=True)
class ReviewedInventory:
    """Exact content allowlist and expected discovery metadata for one snapshot."""

    content: MappingProxyType
    excluded: MappingProxyType
    java_paths: frozenset
    file_count: int
    byte_count: int

    def check(self, files, excluded):
        if (len(files) != self.file_count or sum(size for _, size in files.values()) != self.byte_count
                or excluded != self.excluded
                or not self.java_paths <= self.content.keys()
                or any(files.get(path) != identity for path, identity in self.content.items())
                or {path for path in files if path.casefold().endswith(".java")} != self.java_paths):
            raise RegistryError("REVIEWED_INVENTORY_MISMATCH")


class SnapshotReader:
    """Trusted host view of a pinned, bounded inventory and its redacted source."""

    def __init__(self, workspace, scope, binding, *, actor, policy, protected_values=(),
                 max_entries=10000, max_file_bytes=1024 * 1024, reviewed=None):
        inventory = discover_local_source(
            workspace, scope, binding, actor=actor, policy=policy,
            max_entries=max_entries, max_file_bytes=max_file_bytes, reviewed=reviewed,
        )
        self._protected_values = tuple(protected_values)
        def path_is_public(path):
            return redact(path, self._protected_values) == path

        files = [item for item in inventory["files"] if path_is_public(item["path"])]
        if reviewed is not None and len(files) != len(inventory["files"]):
            raise RegistryError("REVIEWED_INVENTORY_MISMATCH")
        inventory["excludedCount"] += len(inventory["files"]) - len(files)
        inventory["files"] = files
        inventory["moduleCandidates"] = [
            {
                "path": module["path"],
                "manifests": [item for item in module["manifests"] if path_is_public(item["path"])],
            }
            for module in inventory["moduleCandidates"] if path_is_public(module["path"])
        ]
        self.inventory = inventory
        self._files = {item["path"]: item["bytes"] for item in inventory["files"]}
        self._workspace = workspace
        self._scope = scope
        self._binding = binding
        self._actor = actor
        self._policy = policy
        self._reviewed = reviewed
        self._reviewed_reads = 0
        self._reviewed_bytes = 0
        self.snapshot_id = snapshot_identity(scope)

    def reviewed_usage(self):
        return {"reads": self._reviewed_reads, "rawBytes": self._reviewed_bytes}

    def has_reviewed_java_inventory(self):
        return self._reviewed is not None

    def authorize(self, destination=None):
        """Recheck authority for metadata as well as content in this snapshot."""
        scope = self._scope
        _authorize(self._actor, self._policy, "read_local_source",
                   (scope.enterprise, scope.repository_id, scope.commit, self._binding.root))
        if _load(self._workspace, scope.enterprise)["revision"] != scope.registry_revision:
            raise RegistryError("REGISTRY_STALE_BASE")
        if destination is not None:
            if self._reviewed is not None:
                raise RegistryError("MODEL_EGRESS_DENIED")
            if not isinstance(destination, str) or not destination.strip():
                raise RegistryError("INVALID_SCOPE", ("modelDestination",))
            _authorize(self._actor, self._policy, "model_egress",
                       (scope.enterprise, scope.repository_id, scope.commit, destination))

    def _read(self, locator):
        if not isinstance(locator, Locator):
            raise RegistryError("INVALID_LOCATOR")
        text = redact(self.__source_text(locator.path), self._protected_values)
        if locator.start_line is not None:
            # Use LF boundaries because that is the normalized evidence format.
            lines = text.split("\n")
            if text.endswith("\n"):
                lines.pop()
            if locator.end_line > len(lines) or not text:
                raise RegistryError("EVIDENCE_MISSING")
            text = "\n".join(lines[locator.start_line - 1:locator.end_line])
        return text

    def __source_text(self, path):
        """Normalize verified content inside the reader before proof or redaction."""
        self.authorize()
        scope = self._scope
        if self._reviewed is not None and path not in self._reviewed.content:
            raise RegistryError("REVIEWED_SOURCE_READ_DENIED")
        if path not in self._files:
            raise RegistryError("EVIDENCE_MISSING")
        root = _checkout_root(self._binding)
        _checked_commit(root, scope.commit, self._binding.expected_origin, metadata_only=self._reviewed is not None)
        if self._reviewed is None:
            data = _git(root, "cat-file", "blob", f"{scope.commit}:{path}", error="EVIDENCE_MISSING")
        else:
            data = self._read_reviewed_blob(root, scope.commit, path)
        if len(data) != self._files[path]:
            raise RegistryError("EVIDENCE_CHANGED")
        try:
            text = data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        except UnicodeDecodeError:
            raise RegistryError("UNSUPPORTED_FORMAT") from None
        if "\x00" in text:
            raise RegistryError("UNSUPPORTED_FORMAT")
        return text

    def reviewed_spring_get_slots(self, candidates):
        """Return one structural verdict per redacted candidate for this reviewed snapshot."""
        from kge_v5.graph.conditional_http import literal_get_routes_overlap
        from kge_v5.proof.direct_http_admission import _spring_get_declaration, _spring_get_observations, spring_get_slot

        self.authorize()
        if self._reviewed is None:
            raise RegistryError("REVIEWED_SOURCE_READ_DENIED")
        paths = self._reviewed.java_paths
        if len(paths) > 128 or sum(self._files[path] for path in paths) > 2 * 1024 * 1024:
            return (False,) * len(candidates)
        try:
            sources = {path: self.__source_text(path) for path in sorted(paths)}
        except RegistryError as error:
            if error.code != "UNSUPPORTED_FORMAT":
                raise
            return (False,) * len(candidates)
        observed = _spring_get_observations(sources)
        if observed is None:
            return (False,) * len(candidates)

        verdicts = []
        for path, fact in candidates:
            key = fact["path"], fact.get("version", "")
            visible = path in sources and _spring_get_declaration(redact(sources[path], self._protected_values), fact)
            verdicts.append(bool(visible and observed.get(key) == [path]
                                 and not any(other != key and literal_get_routes_overlap(key[0], other[0])
                                             for other in observed)
                                 and spring_get_slot(sources[path], fact, sources.values())))
        return tuple(verdicts)

    def _read_reviewed_blob(self, root, commit, path):
        object_id, size = self._reviewed.content[path]
        expected = {f"{mode} blob {object_id} {size}\t{path}".encode("utf-8") for mode in ("100644", "100755")}
        row = _git(root, "ls-tree", "-r", "-z", "-l", "--full-tree", commit, "--", f":(literal){path}")
        header, tab, name = row.removesuffix(b"\x00").partition(b"\t")
        if not tab or b" ".join(header.split()) + tab + name not in expected:
            raise RegistryError("REVIEWED_INVENTORY_MISMATCH")
        data = _git(root, "cat-file", "blob", object_id, error="EVIDENCE_MISSING")
        self._reviewed_reads += 1
        self._reviewed_bytes += len(data)
        digest = hashlib.new("sha1" if len(object_id) == 40 else "sha256")
        digest.update(f"blob {len(data)}\0".encode("ascii"))
        digest.update(data)
        if len(data) != size or digest.hexdigest() != object_id:
            raise RegistryError("EVIDENCE_CHANGED")
        return data

    def read(self, locator):
        """Return redacted text to a trusted local extractor."""
        return self._read(locator)

    def for_model(self, locator, destination):
        """Return an untrusted source block after independent model egress authorization."""
        if not isinstance(destination, str) or not destination.strip():
            raise RegistryError("INVALID_SCOPE", ("modelDestination",))
        self.authorize(destination)
        return {"kind": "UNTRUSTED_SOURCE", "text": self._read(locator)}


class EvidenceRegistry:
    """Record and verify locator evidence without embedding source text."""

    _FIELDS = {"id", "kind", "snapshotId", "repositoryId", "path", "startLine",
               "endLine", "symbol", "contentDigest", "verification"}

    def record(self, reader, locator, *, symbol=None):
        return self._record_text(reader, locator, reader.read(locator), symbol=symbol)

    @staticmethod
    def _record_text(reader, locator, text, *, symbol=None):
        """Issue a citation from text already read by a trusted source operation."""
        if symbol is not None and (
                not isinstance(symbol, str) or not symbol.strip()
                or redact(symbol, reader._protected_values) != symbol):
            raise RegistryError("INVALID_LOCATOR")
        scope = reader._scope
        payload = {
            "kind": "SOURCE_CODE",
            "snapshotId": reader.snapshot_id,
            "repositoryId": scope.repository_id,
            "path": locator.path,
            "startLine": locator.start_line,
            "endLine": locator.end_line,
            "symbol": symbol,
            "contentDigest": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "verification": "EVIDENCE_CHECKED",
        }
        return {"id": "ev:" + _digest(payload), **payload}

    def verify(self, reader, record):
        self.read_verified(reader, record)
        return True

    def read_verified(self, reader, record):
        """Return the same authorized source text used to validate the citation."""
        if (not isinstance(record, dict) or record.keys() != self._FIELDS
                or record["snapshotId"] != reader.snapshot_id
                or record["repositoryId"] != reader._scope.repository_id
                or record["kind"] != "SOURCE_CODE" or record["verification"] != "EVIDENCE_CHECKED"):
            raise RegistryError("EVIDENCE_CHANGED")
        locator = Locator(record["path"], record["startLine"], record["endLine"])
        text = reader.read(locator)
        if self._record_text(reader, locator, text, symbol=record["symbol"]) != record:
            raise RegistryError("EVIDENCE_CHANGED")
        return text
