"""Versioned, bounded investigation of one authorized source snapshot."""

from copy import copy, deepcopy
from hashlib import sha256
import re

from kge_v5.sources.evidence import EvidenceRegistry, Locator, reject_sensitive_intake
from kge_v5.acquisition.extraction import extract_snapshot
from kge_v5.acquisition.mechanism_catalog import MECHANISMS, mechanism_fingerprint
from kge_v5.acquisition.observations import captured_fragment, producer
from kge_v5.sources.registry import RegistryError, _digest


TOOL_VERSION = 2
_SCHEMAS = {
    "list": ({}, {"after": "path", "limit": "limit"}, "paths and continuation"),
    "metadata": ({"path": "path"}, {}, "tracked path and byte size"),
    "read": ({"path": "path"}, {"startLine": "line", "endLine": "line"}, "untrusted source, citation and observation id"),
    "search": ({"path": "path", "literal": "literal"},
               {"afterLine": "offset", "limit": "limit", "wholeToken": "boolean"},
               "literal matches, citations, observation ids and continuation"),
    "observation": ({"id": "observation"}, {}, "exact attested observation and citations"),
    "verified": ({}, {}, "authorized established-knowledge summary"),
    "require-source": ({"path": "path"}, {}, "availability or separate scope required"),
}


def tool_contracts(allowed=None):
    return [{"id": name, "version": TOOL_VERSION, "required": dict(required), "optional": dict(optional),
             "authorization": ["read_local_source", "model_egress when delivered to a model"],
             "limits": {"pathCharacters": 512, "pageRecords": 32, "rangeLines": 64, "literalCharacters": 128},
             "output": output, "failure": "UNAVAILABLE, UNSUPPORTED_FORMAT or explicit policy/budget error"}
            for name, (required, optional, output) in _SCHEMAS.items() if allowed is None or name in allowed]


def _path(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 512 or any(ord(char) < 32 for char in value):
        raise RegistryError("INVALID_INVESTIGATION_ARGUMENTS")
    return Locator(value).path


def validate_action(name, arguments):
    """Validate the whole argument object before dispatch or any source use."""
    if not isinstance(name, str) or name not in _SCHEMAS:
        raise RegistryError("UNKNOWN_INVESTIGATION_TOOL")
    required, optional, _ = _SCHEMAS[name]
    if not isinstance(arguments, dict) or not required.keys() <= arguments.keys() <= required.keys() | optional.keys():
        raise RegistryError("INVALID_INVESTIGATION_ARGUMENTS")
    for field, value in arguments.items():
        kind = (required | optional)[field]
        if kind == "path":
            _path(value)
            continue
        if kind in {"line", "offset", "limit"}:
            lower, upper = {"line": (1, 1_000_000), "offset": (0, 1_000_000), "limit": (1, 32)}[kind]
            valid = type(value) is int and lower <= value <= upper
        elif kind == "boolean":
            valid = type(value) is bool
        elif kind == "observation":
            valid = isinstance(value, str) and re.fullmatch(r"observation:[0-9a-f]{64}", value)
        else:
            valid = (isinstance(value, str) and 1 <= len(value) <= 128 and value.strip()
                     and all(ord(char) >= 32 for char in value))
        if not valid:
            raise RegistryError("INVALID_INVESTIGATION_ARGUMENTS", (field,))
    if name == "read" and arguments.keys() & {"startLine", "endLine"}:
        if not {"startLine", "endLine"} <= arguments.keys() or not (
                0 <= arguments["endLine"] - arguments["startLine"] < 64):
            raise RegistryError("INVALID_INVESTIGATION_ARGUMENTS", ("endLine",))


class InvestigationTools:
    """Host-bound operations. Textual results carry no semantic or execution authority."""

    def __init__(self, reader, *, destination=None, root=".", max_reads=32, max_bytes=256 * 1024,
                 extraction=None, ledger=None, mechanisms=MECHANISMS, verified=(), excluded_roots=(), allowed_tools=None,
                 allowed_paths=None, approved_reads=None):
        if (type(max_reads) is not int or not 1 <= max_reads <= 1000
                or type(max_bytes) is not int or not 1 <= max_bytes <= 8 * 1024 * 1024):
            raise RegistryError("INVALID_BUDGET")
        self.reader = reader
        self.destination = destination
        self.root = root if root == "." else _path(root)
        self.excluded_roots = tuple(sorted(_path(path) for path in excluded_roots))
        self.allowed_tools = None if allowed_tools is None else tuple(sorted(allowed_tools))
        self.allowed_paths = None if allowed_paths is None else frozenset(allowed_paths)
        self.approved_reads = approved_reads
        self.max_reads = max_reads
        self.max_bytes = max_bytes
        self.source_reads = self.source_bytes = 0
        self.on_read = None
        self.extraction = extraction
        self.ledger = ledger
        self.mechanisms = mechanisms
        self.verified = tuple(verified)[:32]
        self.inventory = {item["path"]: item["bytes"] for item in reader.inventory["files"]}

    def _visible(self, path):
        return path in self.inventory and self._in_scope(path)

    def _in_scope(self, path):
        return (self.allowed_paths is None or path in self.allowed_paths) and (
            self.root == "." or path.startswith(self.root + "/")) and not any(
            path.startswith(root + "/") for root in self.excluded_roots)

    def validate(self, name, arguments):
        validate_action(name, arguments)
        if self.allowed_tools is not None and name not in self.allowed_tools:
            raise RegistryError("UNKNOWN_INVESTIGATION_TOOL")
        reject_sensitive_intake(arguments, self.reader._protected_values)
        path = arguments.get("path", arguments.get("after"))
        if path and name != "require-source" and not self._in_scope(path):
            raise RegistryError("OUTSIDE_REQUESTED_SCOPE")
        if self.approved_reads is not None and (name != "read" or self._read_locator(arguments) not in self.approved_reads):
            raise RegistryError("OUTSIDE_REQUESTED_SCOPE")

    @staticmethod
    def _read_locator(arguments):
        return Locator(arguments["path"], arguments.get("startLine"), arguments.get("endLine"))

    def _read(self, locator):
        if self.approved_reads is not None and locator not in self.approved_reads:
            raise RegistryError("OUTSIDE_REQUESTED_SCOPE")
        # Git reads the whole pinned blob even when a locator selects a line range.
        size = self.inventory[locator.path]
        if self.source_reads >= self.max_reads or self.source_bytes + size > self.max_bytes:
            raise RegistryError("INVESTIGATION_BUDGET_EXCEEDED")
        self.source_reads += 1
        self.source_bytes += size
        if self.on_read is not None:
            self.on_read()
        text = self.reader.read(locator)
        encoded = text.encode("utf-8")
        if len(encoded) > self.max_bytes:
            raise RegistryError("INVESTIGATION_BUDGET_EXCEEDED")
        if self.approved_reads is not None and self.approved_reads[locator] != (
                sha256(encoded).hexdigest(), len(encoded)):
            raise RegistryError("SUPERVISED_EVIDENCE_MISMATCH")
        return text

    def _source(self, locator, text):
        evidence = EvidenceRegistry._record_text(self.reader, locator, text)
        identity, _ = captured_fragment(self.reader, evidence, investigation_producer())
        return {"kind": "UNTRUSTED_SOURCE", "text": text, "evidence": evidence, "observationId": identity}

    def execute(self, name, arguments):
        self.validate(name, arguments)
        self.reader.authorize(self.destination)
        path = arguments.get("path")
        if name == "list":
            limit = arguments.get("limit", 16)
            paths = [item for item in self.inventory if item > arguments.get("after", "") and self._visible(item)]
            return {"status": "OK", "paths": [{"path": item, "bytes": self.inventory[item]} for item in paths[:limit]],
                    "next": paths[limit - 1] if len(paths) > limit else None,
                    "inventoryTruncated": self.reader.inventory["truncated"]}
        if name == "verified":
            return {"status": "OK", "records": deepcopy(list(self.verified)), "completeness": "UNKNOWN"}
        if name == "observation":
            return self._observation(arguments["id"])
        if name == "require-source":
            status = ("AVAILABLE" if self._visible(path) else "SOURCE_NOT_OBSERVED"
                      if self._in_scope(path) and not self.reader.inventory["truncated"] else "SOURCE_SCOPE_REQUIRED")
            return {"status": status, "path": path}
        if not self._visible(path):
            return {"status": "UNAVAILABLE"}
        if name == "metadata":
            return {"status": "OK", "path": path, "bytes": self.inventory[path], "snapshotId": self.reader.snapshot_id}
        try:
            if name == "read":
                locator = self._read_locator(arguments)
                return {"status": "OK", **self._source(locator, self._read(locator))}
            return self._search(arguments)
        except RegistryError as error:
            if error.code not in {"EVIDENCE_MISSING", "UNSUPPORTED_FORMAT"}:
                raise
            return {"status": "UNAVAILABLE" if error.code == "EVIDENCE_MISSING" else error.code}

    def _search(self, arguments):
        path, literal = arguments["path"], arguments["literal"]
        after, limit = arguments.get("afterLine", 0), arguments.get("limit", 8)
        text = self._read(Locator(path))
        pattern = re.compile(r"(?<!\w)" + re.escape(literal) + r"(?!\w)") if arguments.get("wholeToken") else None
        matches = []
        continuation = None
        for number, line in enumerate(text.split("\n"), 1):
            if number <= after or not (pattern.search(line) if pattern else literal in line):
                continue
            if len(matches) >= limit:
                continuation = matches[-1]["evidence"]["endLine"]
                break
            matches.append(self._source(Locator(path, number, number), line))
        return {"status": "OK", "matches": matches, "next": continuation, "analysis": "LITERAL_ONLY"}

    def _observation(self, identity):
        original = self.extraction
        unavailable = {"status": "UNAVAILABLE"}
        if original is None or self.ledger is None:
            return unavailable
        scope = self.reader._scope
        if self.ledger.enterprise != scope.enterprise:
            raise RegistryError("VERIFICATION_MISMATCH")
        receipt = self.ledger.check_extraction(original, scope.repository_id)
        if (receipt["snapshotId"], receipt["commit"], receipt["registryRevision"]) != (
                self.reader.snapshot_id, scope.commit, scope.registry_revision):
            raise RegistryError("VERIFICATION_MISMATCH")
        if original["mechanismFingerprint"] != mechanism_fingerprint(self.mechanisms):
            return unavailable
        audit = original["acquisitionObservations"]
        audit_evidence = {**audit["evidence"], **original["evidence"]}
        record = audit["records"].get(identity)
        replayed = False
        bounded = copy(self.reader)
        bounded.read = self._read
        if record is None:
            replay = original.get("observationReplay", {})
            if self.root != "." or self.excluded_roots or replay.get("version") != 1:
                return unavailable
            recovered = {}

            def capture(records, evidence):
                if identity in records:
                    found = records[identity]
                    recovered.update(record=found, evidence={key: evidence[key] for key in found["evidenceIds"]})

            rerun = extract_snapshot(bounded, mechanisms=self.mechanisms, max_files=replay["maxFiles"],
                                     paths=replay["paths"], module_paths=replay["modulePaths"],
                                     replayable=True, _capture=capture)
            if not recovered or _digest(rerun) != receipt["payloadDigest"]:
                return unavailable
            record, audit_evidence = recovered["record"], recovered["evidence"]
            replayed = True
        evidence = [audit_evidence[key] for key in record["evidenceIds"]]
        if not all(self._visible(item["path"]) for item in evidence):
            return unavailable
        if not replayed:
            for citation in evidence:
                EvidenceRegistry().verify(bounded, citation)
        return {"status": "OK", "kind": "UNTRUSTED_OBSERVATION", "id": identity,
                "record": deepcopy(record), "evidence": deepcopy(evidence), "replayed": replayed}


def investigation_producer():
    return producer("snapshot-investigation", str(TOOL_VERSION), "SOURCE_CAPTURE")
