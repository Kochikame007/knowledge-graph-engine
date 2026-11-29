"""Immutable, independently governed acquisition rules and capability versions."""

from itertools import islice
from pathlib import Path
import re

from kge_v5.agents import _check_size
from kge_v5.sources.evidence import reject_sensitive_intake
from kge_v5.graph.publication import _file, _immutable, _locked, _read
from kge_v5.sources.registry import RegistryError, _authorize, _digest, _valid_id


VERSION = 1
INTERPRETER_VERSION = 1
SEMANTIC_KINDS = frozenset({"interface", "schema", "operation"})
_LIMIT = 256
_ORIGINS = {"PUBLIC_SPECIFICATION": {"PUBLIC", "ENTERPRISE", "REPOSITORY"},
            "PUBLIC_SOURCE": {"PUBLIC", "ENTERPRISE", "REPOSITORY"},
            "ENTERPRISE_RESTRICTED": {"ENTERPRISE", "REPOSITORY"},
            "APPLICATION_SPECIFIC": {"REPOSITORY"}}
_CAPTURES = {"namespace": {"namespace"}, "import": {"path"}, "interface": {"name"},
             "schema": {"name"}, "operation": {"name", "request", "response"}}
_SHAPES = {"namespace": "statement", "import": "statement", "interface": "block",
           "schema": "block", "operation": "statement"}
_COMMON = {"schemaVersion", "kind", "interpreterVersion", "scope", "provenance", "validation"}
_RULE = _COMMON | {"purpose", "forms"}
_CAP = _COMMON | {"identity", "release", "ontologyVersions", "requiredTools", "applicability",
                  "extractionRule", "verificationRule", "limitations"}


def _string(value, pattern):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def _list(value, predicate, limit, *, minimum=1):
    return (isinstance(value, list) and minimum <= len(value) <= limit and all(predicate(item) for item in value)
            and len(set(value)) == len(value))


def _literal(value):
    return _string(value, r"[A-Za-z0-9_.:-]{1,64}|[\"'][A-Za-z0-9_.:-]{1,64}[\"']|[=;(),{}\[\]]|->")


def _fields(value, fields):
    return isinstance(value, dict) and value.keys() == fields


def _forms(manifest):
    forms = manifest["forms"]
    proof = manifest["purpose"] == "VERIFICATION"
    if (not isinstance(forms, dict) or "namespace" not in forms or not forms.keys() <= _CAPTURES.keys()
            or not forms.keys() & SEMANTIC_KINDS
            or "operation" in forms and not {"schema", "interface"} <= forms.keys()):
        raise RegistryError("INVALID_ACQUISITION_RULE")
    for kind, form in forms.items():
        allowed = {_SHAPES[kind]} if proof else {_SHAPES[kind], "either"}
        if (not _fields(form, {"shape", "match"}) or not isinstance(form["shape"], str)
                or form["shape"] not in allowed or not isinstance(form["match"], list)
                or not 2 <= len(form["match"]) <= 24 or not _literal(form["match"][0])):
            raise RegistryError("INVALID_ACQUISITION_RULE")
        captures = []
        for atom in form["match"]:
            if _literal(atom):
                continue
            if not _fields(atom, {"capture"}) or not isinstance(atom["capture"], str):
                raise RegistryError("INVALID_ACQUISITION_RULE")
            captures.append(atom["capture"])
        if set(captures) != _CAPTURES[kind] or len(captures) != len(set(captures)):
            raise RegistryError("INVALID_SEMANTIC_MAPPING")


def validate_manifest(manifest):
    _check_size(manifest, 16 * 1024)
    if (not isinstance(manifest, dict) or manifest.get("kind") not in ("rule", "capability")
            or manifest.keys() != (_RULE if manifest["kind"] == "rule" else _CAP)
            or type(manifest["schemaVersion"]) is not int or manifest["schemaVersion"] != VERSION
            or type(manifest["interpreterVersion"]) is not int or not 1 <= manifest["interpreterVersion"] <= 999):
        raise RegistryError("INVALID_ACQUISITION_MANIFEST")
    provenance, scope, validation = (manifest[key] for key in ("provenance", "scope", "validation"))
    if (not _fields(provenance, {"classification", "referenceDigest"})
            or not isinstance(provenance["classification"], str) or provenance["classification"] not in _ORIGINS
            or not _string(provenance["referenceDigest"], r"[0-9a-f]{64}")
            or not _fields(validation, {"fixtureDigest", "resultDigest"})
            or not all(_string(value, r"[0-9a-f]{64}") for value in validation.values())):
        raise RegistryError("INVALID_ACQUISITION_PROVENANCE")
    level = scope.get("level") if isinstance(scope, dict) else None
    if (not isinstance(level, str) or level not in _ORIGINS[provenance["classification"]]
            or not _fields(scope, {"level", "repositoryId"} if level == "REPOSITORY" else {"level"})
            or level == "REPOSITORY" and not _valid_id(scope["repositoryId"], "repo")):
        raise RegistryError("INVALID_ACQUISITION_SCOPE")
    if manifest["kind"] == "rule":
        if manifest["purpose"] not in ("EXTRACTION", "VERIFICATION"):
            raise RegistryError("INVALID_ACQUISITION_RULE")
        _forms(manifest)
        return
    if (not _valid_id(manifest["identity"], "capability") or len(manifest["identity"]) > 96
            or type(manifest["release"]) is not int or not 1 <= manifest["release"] <= 999999
            or not _list(manifest["ontologyVersions"], lambda value: value in ("1.0", "1.1", "1.2"), 3)
            or not _list(manifest["requiredTools"], lambda value: value in ("read", "list"), 2, minimum=2)
            or not _list(manifest["limitations"], lambda value: _string(value, r"[A-Z][A-Z0-9_]{1,63}"), 12)
            or any(not _string(manifest[key], r"acq-rule:[0-9a-f]{64}")
                   for key in ("extractionRule", "verificationRule"))):
        raise RegistryError("INVALID_ACQUISITION_MANIFEST")
    applies = manifest["applicability"]
    if (not _fields(applies, {"formats", "technology", "version", "signature", "constructTokens"})
            or not _list(applies["formats"], lambda value: _string(value, r"\.[a-z0-9][a-z0-9_-]{0,23}"), 8)
            or not _string(applies["technology"], r"[a-z][a-z0-9_.-]{0,63}")
            or not _string(applies["version"], r"[A-Za-z0-9][A-Za-z0-9_.-]{0,31}")
            or not isinstance(applies["signature"], list) or not 3 <= len(applies["signature"]) <= 16
            or not all(_literal(atom) for atom in applies["signature"]) or applies["signature"][-1] != ";"
            or not _list(applies["constructTokens"], lambda value: _string(value, r"[A-Za-z_][\w.-]{0,63}"), 12)):
        raise RegistryError("INVALID_ACQUISITION_APPLICABILITY")


def compatible(bundle, suffix, tokens):
    applies = bundle["capability"]["manifest"]["applicability"]
    signature = tuple(applies["signature"])
    return (suffix.casefold() in applies["formats"] and tuple(tokens[:len(signature)]) == signature
            and set(applies["constructTokens"]) <= set(tokens))


class AcquisitionLibrary:
    """Trusted host files. Acquisition approval never authorizes application publication."""

    def __init__(self, directory, enterprise):
        self.directory = Path(directory)
        self.enterprise = enterprise

    def _path(self, identifier):
        if isinstance(identifier, str) and identifier.startswith("acq-rule:"):
            return _file(self.directory / "rule", identifier, "acq-rule")
        return _file(self.directory / "capability", identifier, "acq-capability")

    def _record(self, identifier):
        value = _read(self._path(identifier), missing="ACQUISITION_NOT_FOUND")
        if (not _fields(value, {"id", "digest", "enterpriseId", "author", "manifest"})
                or value["enterpriseId"] != self.enterprise or value["id"] != identifier
                or value["digest"] != _digest({key: value[key] for key in ("enterpriseId", "author", "manifest")})
                or identifier.split(":", 1)[1] != value["digest"] or not isinstance(value["author"], str)):
            raise RegistryError("ACQUISITION_STORE_CORRUPT")
        validate_manifest(value["manifest"])
        if identifier != "acq-" + value["manifest"]["kind"] + ":" + value["digest"]:
            raise RegistryError("ACQUISITION_STORE_CORRUPT")
        return value

    def _scope(self, record, repository=None):
        manifest = record["manifest"]
        return self.enterprise, manifest.get("identity", record["id"]), repository or manifest["scope"].get("repositoryId", "*")

    def _decision_path(self, identifier, decision):
        return self.directory / "decisions" / decision.lower() / self._path(identifier).name

    def _decisions(self, record):
        decisions = {}
        for status in ("APPROVED", "REJECTED", "DEPRECATED", "REVOKED"):
            value = _read(self._decision_path(record["id"], status), missing=None)
            if value is None:
                continue
            if (not _fields(value, {"actor", "recordId", "reviewedDigest", "status", "decisionDigest"})
                    or not isinstance(value["actor"], str) or value["actor"] == record["author"]
                    or value["recordId"] != record["id"] or value["reviewedDigest"] != record["digest"]
                    or value["status"] != status or value["decisionDigest"] != _digest({
                        key: item for key, item in value.items() if key != "decisionDigest"})):
                raise RegistryError("ACQUISITION_STORE_CORRUPT")
            decisions[status] = value
        if ("REJECTED" in decisions and len(decisions) != 1 or
                {"DEPRECATED", "REVOKED"} & decisions.keys() and "APPROVED" not in decisions):
            raise RegistryError("ACQUISITION_STORE_CORRUPT")
        return decisions

    @staticmethod
    def _status(decisions):
        return next((state for state in ("REVOKED", "DEPRECATED", "REJECTED", "APPROVED") if state in decisions), "PROPOSED")

    def get(self, identifier, *, actor, policy):
        record = self._record(identifier)
        _authorize(actor, policy, "read_acquisition", self._scope(record))
        decisions = self._decisions(record)
        return {**record, "status": self._status(decisions), "decisions": decisions}

    def _rules(self, manifest, *, actor, policy):
        extract, proof = (self.get(manifest[key], actor=actor, policy=policy)
                          for key in ("extractionRule", "verificationRule"))
        if (extract["author"] == proof["author"] or proof["manifest"]["purpose"] != "VERIFICATION"
                or extract["manifest"]["purpose"] != "EXTRACTION"
                or proof["decisions"].get("APPROVED", {}).get("actor") == extract["author"]):
            raise RegistryError("INDEPENDENT_VERIFICATION_REQUIRED")
        if any(item["status"] != "APPROVED" for item in (extract, proof)):
            raise RegistryError("ACQUISITION_RULE_INACTIVE")
        if any(item["manifest"]["scope"] != manifest["scope"] or
               item["manifest"]["interpreterVersion"] != manifest["interpreterVersion"] for item in (extract, proof)):
            raise RegistryError("INCOMPATIBLE_ACQUISITION_RULE")
        kinds = SEMANTIC_KINDS & extract["manifest"]["forms"].keys() & proof["manifest"]["forms"].keys()
        if not kinds:
            raise RegistryError("INCOMPATIBLE_ACQUISITION_RULE")
        return extract, proof, sorted(kinds)

    def stage(self, manifest, *, actor, policy, protected_values=()):
        validate_manifest(manifest)
        reject_sensitive_intake(manifest, protected_values)
        raw = {"enterpriseId": self.enterprise, "author": actor, "manifest": manifest}
        digest = _digest(raw)
        identifier = "acq-" + manifest["kind"] + ":" + digest
        record = {"id": identifier, "digest": digest, **raw}
        _authorize(actor, policy, "stage_acquisition", self._scope(record))
        with _locked(self.directory, "acquisition.lock"):
            path = self._path(identifier)
            if not path.is_file() and len(list(islice(path.parent.glob("*.json"), _LIMIT))) >= _LIMIT:
                raise RegistryError("ACQUISITION_LIBRARY_LIMIT")
            if manifest["kind"] == "capability":
                self._rules(manifest, actor=actor, policy=policy)
            _immutable(path, record)
        return record

    def _decide(self, identifier, digest, actor, policy, decision, operation, allowed):
        with _locked(self.directory, "acquisition.lock"):
            record = self._record(identifier)
            _authorize(actor, policy, operation, self._scope(record))
            if record["digest"] != digest:
                raise RegistryError("APPROVAL_MISMATCH")
            if record["author"] == actor:
                raise RegistryError("SELF_APPROVAL")
            events = self._decisions(record)
            value = {"actor": actor, "recordId": identifier, "reviewedDigest": digest, "status": decision}
            value["decisionDigest"] = _digest(value)
            if events.get(decision) == value:
                return value
            if self._status(events) not in allowed:
                raise RegistryError("INVALID_ACQUISITION_TRANSITION")
            if decision == "APPROVED" and record["manifest"]["kind"] == "capability":
                self._rules(record["manifest"], actor=actor, policy=policy)
            _immutable(self._decision_path(identifier, decision), value)
            return value

    def approve(self, identifier, digest, *, actor, policy):
        return self._decide(identifier, digest, actor, policy, "APPROVED", "approve_acquisition", {"PROPOSED"})

    def reject(self, identifier, digest, *, actor, policy):
        return self._decide(identifier, digest, actor, policy, "REJECTED", "reject_acquisition", {"PROPOSED"})

    def deprecate(self, identifier, digest, *, actor, policy):
        return self._decide(identifier, digest, actor, policy, "DEPRECATED", "deprecate_acquisition", {"APPROVED"})

    def revoke(self, identifier, digest, *, actor, policy):
        return self._decide(identifier, digest, actor, policy, "REVOKED", "revoke_acquisition", {"APPROVED", "DEPRECATED"})

    def available(self, repository, kinds, *, interpreter_version, ontology_version, actor, policy):
        if not _valid_id(repository, "repo"):
            raise RegistryError("INVALID_ACQUISITION_SCOPE")
        paths = list(islice((self.directory / "capability").glob("*.json"), _LIMIT + 1))
        if len(paths) > _LIMIT:
            raise RegistryError("ACQUISITION_LIBRARY_LIMIT")
        bundles = []
        for path in sorted(paths):
            record = self._record("acq-capability:" + path.stem)
            manifest = record["manifest"]
            if (manifest["scope"].get("repositoryId", repository) != repository
                    or manifest["interpreterVersion"] != interpreter_version
                    or ontology_version not in manifest["ontologyVersions"]
                    or policy(actor, "read_acquisition", self._scope(record)) is not True
                    or policy(actor, "use_acquisition", self._scope(record, repository)) is not True):
                continue
            events = self._decisions(record)
            if self._status(events) != "APPROVED":
                continue
            try:
                extract, proof, supported = self._rules(manifest, actor=actor, policy=policy)
            except RegistryError as error:
                if error.code in {"ACQUISITION_RULE_INACTIVE", "ACCESS_DENIED"}:
                    continue
                raise
            if not set(kinds).intersection(supported):
                continue
            fingerprint = _digest((events["APPROVED"], extract["decisions"]["APPROVED"], proof["decisions"]["APPROVED"]))
            bundles.append({"capability": record, "extraction": extract, "verification": proof,
                            "semanticKinds": supported, "fingerprint": fingerprint})
        return bundles

    def select(self, repository, kind, suffix, tokens, *, interpreter_version, ontology_version, actor, policy):
        if (not isinstance(suffix, str) or not isinstance(tokens, (list, tuple)) or len(tokens) > 8192
                or not all(isinstance(item, str) for item in tokens)):
            raise RegistryError("INVALID_ACQUISITION_APPLICABILITY")
        bundles = self.available(repository, {kind}, interpreter_version=interpreter_version,
                                 ontology_version=ontology_version, actor=actor, policy=policy)
        return [item for item in bundles if compatible(item, suffix, tokens)]
