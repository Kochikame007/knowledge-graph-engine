"""Dummy-only transport admission for the scoped local HTTP benchmark."""

from dataclasses import dataclass
from hashlib import sha256
import json
import math
from pathlib import PurePosixPath
import re
from time import monotonic, time

from kge_v5.acquisition.adaptive import AdaptiveReply
from kge_v5.acquisition.angular import parse
from kge_v5.acquisition.http_profile import GuidedHttpProfile
from kge_v5.acquisition.javascript_declarations import typescript_source_views
from kge_v5.agents import RoleAdapter
from kge_v5.providers.fixture_qualification import ROLES
from kge_v5.providers.fixture_qualification import ReportedUsage
from kge_v5.providers.local_http_prompt import (DAEMON_DIGEST, MODEL_DIGEST, OUTPUT_LIMIT, RUNNER_DIGEST,
                                              PETCLINIC_HTTP_METHODS, TEMPLATE_DIGEST, compact_messages, prompt_bound)
from kge_v5.sources.evidence import Locator, reject_sensitive_intake
from kge_v5.sources.registry import RegistryError, _authorize, _digest


CALLS_PER_ROLE = 4
BYTES_PER_PACKET = 16 * 1024
EXCERPT_BYTES = 4852
PINNED_BLOB_BYTES = 9002
CONTEXT = 8192
MODEL = "qwen3.5-9b-8k:latest"
_SOCK_EXTENTS = (
    ("server.js", 1, 50, 1392, "b7e763a7f3694c0f98838ed88c293e993da8743e043bdbee11993230b90fd2c3"),
    ("package.json", 1, 42, 1352, "3fa36215311cc44f2eeadf2c92aad854446f9e61be166f51dc30a3c9cbe23f76"),
    ("api/cart/index.js", 64, 97, 1171, "c8854e43482b470ca36e6fabbab918fba43742da24c429e83bec13828bc6ac20"),
    ("api/endpoints.js", 1, 28, 937, "ccbc1734907d07a2a8180d69b5c017bf5e8e34a087457abc95e0f9c7f7035463"),
)
_SOCK_CALLER = ("repo:front-end", "52dee656f4423be041619bbb090205f912e00113")
_SOCK_PROVIDER = ("repo:carts", "f4e80051668c6a83359c41b03a27baefa590adc8")
_PETCLINIC_ANGULAR = "9b5c39c0ec4f04b2ceee40611ccf4a39af46e4fe"
_PETCLINIC_REST = "3c1dadd3bcc6a1f2280382244d3681e6a23802a1"
_PETCLINIC_EXTENTS = (
    ("angular.json", 57, 66, 341, "d0aa3110fcbb903f1f4ce0cda29c02caa01b03e17b267df6a7c57dcbdb9317ba"),
    ("src/environments/environment.ts", 24, 27, 107, "d5ca9d2e993fb2e922fbcccf46d3710d92e53db7c2e3e55e03246164efb126f8"),
    ("src/environments/environment.prod.ts", 23, 26, 106,
     "f8094af750ec6e6664850be1f3ef7cac744c483b82d9287e7ca2205229a475ce"),
    ("src/app/owners/owner.service.ts", 24, 56, 1059,
     "dd33e4ef69ce17572e0e2d1b135b7f25f8d3552a0426fe5775586727e79bb0f7"),
)
PETCLINIC_OBJECTIVE = ("Which Spring handler can be affected if the Angular owner's detail request changes, "
                       "and what published evidence connects the Angular request to that handler?")


@dataclass(frozen=True)
class LocalHttpQualification(GuidedHttpProfile):
    destination_prefix = "ollama-local:"
    run_id: str
    session_id: str
    runtime_digest: str
    deployment_digest: str
    expires: int

    def __post_init__(self):
        super().__post_init__()
        if (len(self.reads) != len(self.modules) or sum(row[2] for row in self.reads) > EXCERPT_BYTES
                or any(not isinstance(value, str) or not re.fullmatch(r"[\w.:-]{1,128}", value, re.ASCII)
                       for value in (self.run_id, self.session_id))
                or any(not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value)
                       for value in (self.runtime_digest, self.deployment_digest))
                or type(self.expires) is not int or self.expires <= 0):
            raise RegistryError("INVALID_LOCAL_HTTP_PROFILE")

    @property
    def digest(self):
        return self._budget_digest("sock-shop-local-http/dummy/2")

    def _budget_digest(self, namespace):
        return _digest((namespace, super().digest, self.run_id, self.session_id, self.runtime_digest,
                        self.deployment_digest, self.expires, MODEL, CONTEXT, CALLS_PER_ROLE, 180, 600, 2700,
                        BYTES_PER_PACKET, EXCERPT_BYTES, PINNED_BLOB_BYTES))

    def authorize_run(self, scope, actor, policy, session, binding):
        self.authorize(scope, actor, policy)
        _authorize(actor, policy, "qualify_local_http_dummy",
                   (scope.enterprise, scope.repository_id, scope.commit, self.digest, session, binding))


@dataclass(frozen=True)
class DummyLocalHttpRole(RoleAdapter):
    """Registration marker for trusted in-process test callbacks. LocalHost creates none."""


@dataclass(frozen=True)
class LiveLocalHttpQualification(LocalHttpQualification):
    """Source-bearing exception for the one explicitly approved public caller pin."""

    def __post_init__(self):
        super().__post_init__()
        extents = tuple((p.path, p.start_line, p.end_line, size, digest) for p, digest, size in self.reads)
        if (self.enterprise != "enterprise:sock-post-control" or self.caller != _SOCK_CALLER
                or self.provider != _SOCK_PROVIDER
                or self.modules != tuple(row[0] for row in _SOCK_EXTENTS) or extents != _SOCK_EXTENTS):
            raise RegistryError("INVALID_LOCAL_HTTP_PROFILE")

    @classmethod
    def from_host_profile(cls, enterprise, roles, record):
        keys = ("runId", "sessionId", "runtimeDigest", "deploymentDigest", "expires")
        if not isinstance(record, dict) or set(record) != set(keys):
            raise RegistryError("INVALID_LOCAL_HTTP_PROFILE")
        modules = tuple(row[0] for row in _SOCK_EXTENTS)
        reads = tuple((Locator(path, first, last), digest, size) for path, first, last, size, digest in _SOCK_EXTENTS)
        return cls(enterprise, _SOCK_CALLER, _SOCK_PROVIDER, roles, modules, reads, *(record[key] for key in keys))

    @property
    def digest(self):
        return _digest(("sock-shop-local-http/live/1", super().digest, MODEL_DIGEST, DAEMON_DIGEST, RUNNER_DIGEST,
                        TEMPLATE_DIGEST, OUTPUT_LIMIT))

    def authorize_run(self, scope, actor, policy, session, binding):
        self.authorize(scope, actor, policy)
        _authorize(actor, policy, "qualify_local_http_live",
                   (scope.enterprise, scope.repository_id, scope.commit, self.digest, session, binding))


@dataclass(frozen=True)
class LiveLocalHttpRole(RoleAdapter):
    """Registered only from OllamaProvider's exact live-local transport."""


class AngularLocalHttpQualification(LiveLocalHttpQualification):
    """Separate approval for one adaptive caller and its deterministic Petclinic provider."""

    caller_path = _PETCLINIC_EXTENTS[-1][0]
    caller_origin = "https://github.com/spring-petclinic/spring-petclinic-angular.git"
    provider_origin = "https://github.com/spring-petclinic/spring-petclinic-rest.git"

    def __post_init__(self):
        LocalHttpQualification.__post_init__(self)
        extents = tuple((p.path, p.start_line, p.end_line, size, digest) for p, digest, size in self.reads)
        if (self.caller[1] != _PETCLINIC_ANGULAR or self.provider[1] != _PETCLINIC_REST
                or self.modules != tuple(row[0] for row in _PETCLINIC_EXTENTS) or extents != _PETCLINIC_EXTENTS):
            raise RegistryError("INVALID_LOCAL_HTTP_PROFILE")

    @classmethod
    def from_host_profile(cls, enterprise, roles, record):
        keys = ("runId", "sessionId", "runtimeDigest", "deploymentDigest", "expires")
        if not isinstance(record, dict) or set(record) != {*keys, "callerRepositoryId", "providerRepositoryId"}:
            raise RegistryError("INVALID_LOCAL_HTTP_PROFILE")
        modules = tuple(row[0] for row in _PETCLINIC_EXTENTS)
        reads = tuple((Locator(path, first, last), digest, size) for path, first, last, size, digest in _PETCLINIC_EXTENTS)
        return cls(enterprise, (record["callerRepositoryId"], _PETCLINIC_ANGULAR),
                   (record["providerRepositoryId"], _PETCLINIC_REST), roles, modules, reads,
                   *(record[key] for key in keys))

    @property
    def digest(self):
        return _digest((self._budget_digest("petclinic-local-http/live/5"), PETCLINIC_OBJECTIVE,
                        self.caller_origin, self.provider_origin, MODEL_DIGEST, DAEMON_DIGEST, RUNNER_DIGEST,
                        TEMPLATE_DIGEST, OUTPUT_LIMIT))

    def check_intake(self, intake):
        sources = [(row["repositoryId"], row.get("commit"), row["location"]) for row in intake.get("sources", ())]
        if (len(sources) != 2 or set(sources) != {(*self.caller, self.caller_origin),
                                                  (*self.provider, self.provider_origin)}
                or intake.get("objective") != PETCLINIC_OBJECTIVE or intake.get("supervisedExchange")):
            raise RegistryError("GUIDED_HTTP_SCOPE_MISMATCH")

    def authorize_run(self, scope, actor, policy, session, binding):
        self.authorize(scope, actor, policy)
        _authorize(actor, policy, "qualify_petclinic_local_http_live",
                   (scope.enterprise, scope.repository_id, scope.commit, self.digest, session, binding))


@dataclass(frozen=True)
class NativePetclinicHttp:
    """Host enrollment for the same pinned proof inputs with no model roles."""

    profile = "petclinic-native"
    caller_origin = AngularLocalHttpQualification.caller_origin
    provider_origin = AngularLocalHttpQualification.provider_origin
    modules = tuple(row[0] for row in _PETCLINIC_EXTENTS)
    reads = tuple((Locator(path, first, last), digest, size)
                  for path, first, last, size, digest in _PETCLINIC_EXTENTS)
    check_reads = GuidedHttpProfile.check_reads
    authorize = GuidedHttpProfile.authorize
    check_intake = AngularLocalHttpQualification.check_intake

    enterprise: str
    caller: tuple[str, str]
    provider: tuple[str, str]

    @classmethod
    def from_host(cls, enterprise, record):
        if (not isinstance(record, dict) or record.keys() != {"callerRepositoryId", "providerRepositoryId"}
                or not all(isinstance(value, str) and re.fullmatch(r"repo:[A-Za-z0-9][A-Za-z0-9._:-]*", value)
                           for value in record.values())
                or record["callerRepositoryId"] == record["providerRepositoryId"]):
            raise RegistryError("INVALID_LOCAL_HTTP_PROFILE")
        return cls(enterprise, (record["callerRepositoryId"], _PETCLINIC_ANGULAR),
                   (record["providerRepositoryId"], _PETCLINIC_REST))

    @property
    def digest(self):
        return _digest(("petclinic-http/native/1", self.enterprise, self.caller, self.provider, _PETCLINIC_EXTENTS))


@dataclass(frozen=True)
class PetclinicRelevance(AngularLocalHttpQualification):
    endpoint: tuple[str, int] = ("", 0)

    @property
    def digest(self):
        return _digest(("petclinic-http/relevance/2", super().digest, self.endpoint))

    def authorize_run(self, scope, actor, policy, session, binding):
        # Only the guided receipt boundary can authorize this profile.
        raise RegistryError("APPROVAL_REQUIRED")


def relevance_occurrences(path, excerpt):
    """Inventory observed GET calls, including calls outside the stronger caller proof."""
    text, code = typescript_source_views(excerpt)
    facts, _ = parse(PurePosixPath(path), text, code)
    calls = sorted((tuple(row["sourceSpans"][-1]), row["path"]) for row in facts if row["method"] == "GET")
    if (not 2 <= len(calls) <= 8 or len({lines for lines, _ in calls}) != len(calls)
            or len({route for _, route in calls}) != len(calls)
            or any(not 1 <= lines[0] <= lines[1] <= len(excerpt.splitlines()) for lines, _ in calls)):
        raise RegistryError("PETCLINIC_RELEVANCE_AMBIGUOUS")
    return calls


def _wire(value):
    try:
        return json.dumps(value, ensure_ascii=True, allow_nan=False).encode("ascii")
    except (ValueError, TypeError, RecursionError):
        raise RegistryError("INVALID_LOCAL_HTTP_PACKET") from None


class LocalHttpAttempts:
    _RESERVED_FIELDS = ("role", "ordinal", "deadline", "packetDigest", "payloadBytes", "sourceBytes", "reservedTokens",
                        "inputTokenBound")

    def initial_reads(self):
        if not isinstance(self.profile, AngularLocalHttpQualification):
            return ()
        return tuple({"tool": "read", "args": {key: extent[key] for key in ("path", "startLine", "endLine")}}
                     for extent in self.profile.extents())

    def envelope(self, request):
        from kge_v5.providers.model_ollama import chat_envelope

        packet_map = self._packet_map(request) if isinstance(self.profile, AngularLocalHttpQualification) else None
        relevance = isinstance(self.profile, PetclinicRelevance)
        choices = tuple(packet_map) if packet_map is not None else None
        envelope = chat_envelope(request, MODEL, CONTEXT, False, evidence_handles=None if relevance else choices,
                                 candidate_handles=choices if relevance else None)
        if isinstance(self.profile, LiveLocalHttpQualification):
            labels = {value: key for key, value in packet_map.items()} if packet_map is not None and not relevance else None
            envelope["messages"] = compact_messages(request, evidence_handles=labels,
                                                    candidates=packet_map if relevance else None)
            envelope["options"]["num_predict"] = OUTPUT_LIMIT
        return envelope

    def _packet_map(self, request):
        role = request.get("role")
        if role not in ("adaptive-planner", "adaptive-verifier"):
            raise RegistryError("INVALID_LOCAL_HTTP_PACKET")
        ids = [step["result"].get("observationId") for step in request["feedback"]]
        if (len(ids) != len(self.profile.reads)
                or any(not isinstance(key, str) or not re.fullmatch(r"observation:[0-9a-f]{64}", key) for key in ids)
                or len(ids) != len(set(ids))):
            raise RegistryError("GUIDED_HTTP_EVIDENCE_MISMATCH")
        tag = _digest((self.record["binding"], role, request["requirement"]["requirementId"],
                       request["remaining"]["modelCalls"], ids))[:12]
        prefix = "g" if role == "adaptive-planner" else "v"
        if isinstance(self.profile, PetclinicRelevance):
            objective = request["requirement"].get("objective")
            if not isinstance(objective, str) or not objective.strip() or objective != self.approved_objective:
                raise RegistryError("PETCLINIC_DISPATCH_STALE")
            reject_sensitive_intake(objective, self.protected)
            self._feedback_bytes(request)
            anchor, = [step["result"] for step in request["feedback"]
                       if step["result"]["evidence"]["path"] == self.profile.caller_path]
            calls = relevance_occurrences(self.profile.caller_path, anchor["text"])
            first_line = anchor["evidence"]["startLine"]
            offered = [{"path": self.profile.caller_path, "method": "GET", "route": route,
                        "startLine": first_line + first - 1, "endLine": first_line + last - 1}
                       for (first, last), route in calls]
            if offered != self.approved_calls:
                raise RegistryError("PETCLINIC_DISPATCH_STALE")
            tag = _digest((self.record["binding"], role, request["requirement"]["requirementId"],
                           objective, request["remaining"]["modelCalls"], ids, calls))[:24]
            return {f"{prefix}{tag}-{index}": {"route": route, "claim": {
                "kind": "angular-http-call", "attributes": {"method": "GET", "firstLine": first, "lastLine": last},
                "observationIds": ids, "anchorObservationId": anchor["observationId"]}}
                for index, ((first, last), route) in enumerate(calls, 1)}
        return {f"{prefix}{tag}-{index}": key for index, key in enumerate(ids, 1)}

    @staticmethod
    def _canonical_claims(claims, packet_map):
        canonical = []
        for claim in claims:
            if (not isinstance(claim, dict) or set(claim) != {"kind", "attributes", "observationIds", "anchorObservationId"}
                    or claim["kind"] != "angular-http-call" or not isinstance(claim["attributes"], dict)):
                raise RegistryError("INVALID_PETCLINIC_RESPONSE")
            attrs = claim["attributes"]
            handles, anchor = claim["observationIds"], claim["anchorObservationId"]
            if (set(attrs) != {"method", "firstLine", "lastLine"} or attrs["method"] not in PETCLINIC_HTTP_METHODS
                    or type(attrs["firstLine"]) is not int or type(attrs["lastLine"]) is not int
                    or not 1 <= attrs["firstLine"] <= attrs["lastLine"] <= 64 or not isinstance(handles, list)
                    or len(handles) != len(packet_map) or any(not isinstance(key, str) for key in handles)
                    or set(handles) != packet_map.keys() or not isinstance(anchor, str) or anchor not in packet_map):
                raise RegistryError("INVALID_PETCLINIC_RESPONSE")
            canonical.append({**claim, "observationIds": [packet_map[key] for key in handles],
                              "anchorObservationId": packet_map[anchor]})
        return canonical

    def _reservation_digest(self, row):
        values = (self.record["binding"], *(row.get(key) for key in self._RESERVED_FIELDS))
        if isinstance(self.profile, AngularLocalHttpQualification):
            values = (*values, row.get("handleMapDigest"))
        return _digest(values)

    def _canonical_selection(self, claims, packet_map):
        if not isinstance(self.profile, PetclinicRelevance):
            return self._canonical_claims(claims, packet_map)
        if not claims:
            return []
        if (len(claims) != 1 or not isinstance(claims[0], dict) or claims[0].keys() != {"choice"}
                or not isinstance(claims[0]["choice"], str) or claims[0]["choice"] not in packet_map):
            raise RegistryError("INVALID_PETCLINIC_RESPONSE")
        return [packet_map[claims[0]["choice"]]["claim"]]

    def _check_packet(self, row, request):
        packet_map = self._packet_map(request)
        wire = _wire(self.envelope(request))
        if (_digest(packet_map) != row.get("handleMapDigest") or sha256(wire).hexdigest() != row.get("packetDigest")
                or len(wire) != row.get("payloadBytes")):
            raise RegistryError("LOCAL_HTTP_CHECKPOINT_STALE")
        return packet_map

    def __init__(self, profile, state, save, session, timeout, authorize, protected, *, ledger=None,
                 approved_calls=None, approved_objective=None):
        if session != profile.session_id:
            raise RegistryError("INVALID_LOCAL_HTTP_SESSION")
        if isinstance(profile, AngularLocalHttpQualification) and ledger is None:
            raise RegistryError("VERIFICATION_REQUIRED")
        self.profile, self.state, self.save = profile, state, save
        self.authorize, self.protected = authorize, protected
        self.ledger = ledger
        self.approved_calls = approved_calls
        self.approved_objective = approved_objective
        now, wall = monotonic(), time()
        identity = _digest((profile.digest, session, state["binding"]))
        fresh = "localHttpUsage" not in state
        self.record = state.setdefault("localHttpUsage", {
            "binding": identity, "clockOffset": wall - now,
            "deadline": now + min(profile.expires - wall, timeout, 600, 2700), "attempts": [],
        })
        if (not isinstance(self.record, dict) or self.record.get("binding") != identity
                or any(type(self.record.get(field)) not in {int, float} or not math.isfinite(self.record[field])
                       for field in ("clockOffset", "deadline"))
                or abs(self.record["clockOffset"] - (wall - now)) > 1
                or self.record["deadline"] > now + min(timeout, 600, 2700)
                or not isinstance(self.record.get("attempts"), list) or len(self.record["attempts"]) > 8):
            raise RegistryError("LOCAL_HTTP_CHECKPOINT_STALE")
        self.require_open()
        for index, row in enumerate(self.record["attempts"], 1):
            if (not isinstance(row, dict) or row.get("ordinal") != index or row.get("role") not in ROLES
                    or row.get("outcome") not in {"RESERVED", "REPLIED", "APPLIED"}
                    or row.get("reservationDigest") != self._reservation_digest(row)
                    or type(row.get("sourceBytes")) is not int or not 0 <= row["sourceBytes"] <= EXCERPT_BYTES
                    or row["outcome"] != "APPLIED" and index != len(self.record["attempts"])):
                raise RegistryError("LOCAL_HTTP_CHECKPOINT_STALE")
            if row["outcome"] == "RESERVED":
                self.hold("LOCAL_HTTP_ATTEMPT_INTERRUPTED")
        self.require_open()
        if any(len(self._role_rows(role)) > self.call_limit or
               sum(row["sourceBytes"] for row in self._role_rows(role)) > 3 * EXCERPT_BYTES for role in ROLES):
            raise RegistryError("LOCAL_HTTP_CHECKPOINT_STALE")
        if fresh:
            self.save(self.state)

    def hold(self, reason):
        self.record.setdefault("hold", reason)
        self.save(self.state)

    def require_open(self):
        if reason := self.record.get("hold"):
            raise RegistryError(reason)

    @property
    def call_limit(self):
        return 1 if isinstance(self.profile, PetclinicRelevance) else CALLS_PER_ROLE

    def require_current(self, role, deadline=None):
        self.require_open()
        if role not in ROLES:
            raise RegistryError("INVALID_LOCAL_HTTP_PROFILE")
        self.authorize(role)
        if (time() >= self.profile.expires or monotonic() >= self.record["deadline"]
                or deadline is not None and monotonic() >= deadline):
            raise RegistryError("MODEL_TIMEOUT")

    def _role_rows(self, role):
        return [row for row in self.record["attempts"] if row["role"] == role]

    def _feedback_bytes(self, request):
        approved = {(x["path"], x["startLine"], x["endLine"]): (x["contentDigest"], x["bytes"])
                    for x in self.profile.extents()}
        seen = set()
        size = 0
        for step in request["feedback"]:
            result = step["result"]
            evidence = result.get("evidence", {})
            key = tuple(evidence.get(name) for name in ("path", "startLine", "endLine"))
            text = result.get("text")
            if result.get("kind") != "UNTRUSTED_SOURCE" or not isinstance(text, str) or key in seen:
                raise RegistryError("INVALID_LOCAL_HTTP_PACKET")
            blob = text.encode()
            if approved.get(key) != (sha256(blob).hexdigest(), len(blob)):
                raise RegistryError("GUIDED_HTTP_EVIDENCE_MISMATCH")
            seen.add(key)
            size += len(blob)
        if isinstance(self.profile, AngularLocalHttpQualification) and seen != approved.keys():
            raise RegistryError("GUIDED_HTTP_EVIDENCE_MISMATCH")
        return size

    def resume(self, role, calls, measured, expected_envelope):
        rows = self._role_rows(role)
        if len(rows) != calls or sum(row["outcome"] == "APPLIED" for row in rows) != measured:
            raise RegistryError("LOCAL_HTTP_CHECKPOINT_STALE")
        if rows and rows[-1]["outcome"] == "REPLIED":
            row = rows[-1]
            self.require_current(role)
            body = _wire(expected_envelope())
            if (sha256(body).hexdigest() != row["packetDigest"] or len(body) != row["payloadBytes"]
                    or _digest((row["reservationDigest"], row.get("reply"))) != row.get("replyDigest")):
                raise RegistryError("LOCAL_HTTP_CHECKPOINT_STALE")
            if isinstance(self.profile, PetclinicRelevance):
                self._check_measured_reply(row, row["reply"])
            return AdaptiveReply(**row["reply"])
        return None

    def invoke(self, role, request, transport, envelope):
        self.require_current(role)
        if isinstance(self.profile, AngularLocalHttpQualification) and request.get("role") != (
                "adaptive-planner" if role == "generation" else "adaptive-verifier"):
            raise RegistryError("INVALID_LOCAL_HTTP_PACKET")
        attempts = self.record["attempts"]
        if attempts and attempts[-1]["outcome"] != "APPLIED":
            raise RegistryError("LOCAL_HTTP_CHECKPOINT_STALE")
        rows = self._role_rows(role)
        remaining = min(self.call_limit - len(rows), 2 * self.call_limit - len(attempts))
        if remaining <= 0 or request["remaining"]["modelCalls"] != remaining:
            raise RegistryError("LOCAL_HTTP_CALL_LIMIT")
        if request["requirement"]["readExtents"] != self.profile.extents():
            raise RegistryError("INVALID_LOCAL_HTTP_PACKET")
        source = self._feedback_bytes(request)
        if source and not rows and not isinstance(self.profile, AngularLocalHttpQualification):
            raise RegistryError("INVALID_LOCAL_HTTP_PACKET")
        if (source > EXCERPT_BYTES or sum(row["sourceBytes"] for row in rows) + source > 3 * EXCERPT_BYTES
                or sum(row["sourceBytes"] for row in attempts) + source > 6 * EXCERPT_BYTES):
            raise RegistryError("LOCAL_HTTP_BYTE_LIMIT")
        body = _wire(envelope)
        if isinstance(self.profile, AngularLocalHttpQualification) and envelope != self.envelope(request):
            raise RegistryError("INVALID_LOCAL_HTTP_PACKET")
        reject_sensitive_intake(envelope, self.protected)
        if len(body) > BYTES_PER_PACKET:
            raise RegistryError("LOCAL_HTTP_BYTE_LIMIT")
        live = isinstance(self.profile, LiveLocalHttpQualification)
        bound = prompt_bound(envelope) if live else None
        deadline = min(self.record["deadline"], monotonic() + 180)
        row = {"role": role, "ordinal": len(attempts) + 1, "outcome": "RESERVED", "deadline": deadline,
               "packetDigest": sha256(body).hexdigest(), "payloadBytes": len(body), "sourceBytes": source,
               "reservedTokens": CONTEXT}
        if live:
            row["inputTokenBound"] = bound
        if isinstance(self.profile, AngularLocalHttpQualification):
            row["handleMapDigest"] = _digest(self._packet_map(request))
        row["reservationDigest"] = self._reservation_digest(row)
        attempts.append(row)
        self.save(self.state)
        try:
            self.require_current(role, deadline)
            response = (transport(envelope, deadline, authorize=lambda: self.require_current(role, deadline))
                        if live else transport(request))
            if not isinstance(response, AdaptiveReply):
                raise RegistryError("MODEL_USAGE_UNAVAILABLE")
            count = (response.prompt_tokens, response.completion_tokens)
            if (any(type(value) is not int or value < 0 for value in count)
                    or type(response.total_tokens) is not int or sum(count) != response.total_tokens):
                raise RegistryError("INVALID_TRANSPORT_USAGE")
            row.update(reportedTokens=response.total_tokens, promptTokens=count[0], completionTokens=count[1])
            self.require_current(role, deadline)
            if response.total_tokens > CONTEXT:
                raise RegistryError("LOCAL_HTTP_TOKEN_LIMIT")
            if live and (count[0] > bound or count[1] > OUTPUT_LIMIT):
                raise RegistryError("LOCAL_HTTP_TOKEN_LIMIT")
            wire = {"model": MODEL, "done": True, "message": {"role": "assistant",
                    "content": _wire(response.plan).decode("ascii")},
                    "prompt_eval_count": count[0], "eval_count": count[1]}
            if len(_wire(wire)) > BYTES_PER_PACKET:
                raise RegistryError("LOCAL_HTTP_BYTE_LIMIT")
            reject_sensitive_intake(response.plan, self.protected)
            if isinstance(self.profile, PetclinicRelevance):
                field = "candidates" if role == "generation" else "witnesses"
                claims = response.plan.get(field)
                status = response.plan.get("status")
                if (status not in ("SUBMIT", "DEFER", "UNSUPPORTED") or response.plan.get("actions") != []
                        or not isinstance(claims, list) or (status == "SUBMIT") != bool(claims)):
                    raise RegistryError("INVALID_PETCLINIC_RESPONSE")
                self._canonical_selection(claims, self._packet_map(request))
            reply = {"plan": response.plan, "total_tokens": response.total_tokens,
                     "prompt_tokens": count[0], "completion_tokens": count[1]}
            row["replyDigest"] = _digest((row["reservationDigest"], reply))
            if isinstance(self.profile, PetclinicRelevance):
                self.require_current(role, deadline)
                row["measuredReplyReceipt"] = self.ledger._record("petclinic-model-reply", self._measured_reply(row, reply))
        except RegistryError as error:
            usage = getattr(error, "usage", None)
            if isinstance(usage, ReportedUsage):
                row.update(reportedTokens=usage.checked(), promptTokens=usage.input_tokens,
                           completionTokens=usage.output_tokens)
            self.hold(error.code)
            raise
        except Exception:
            self.hold("LOCAL_HTTP_TRANSPORT_FAILED")
            raise RegistryError("LOCAL_HTTP_TRANSPORT_FAILED") from None
        row.update(outcome="REPLIED", reply=reply)
        self.save(self.state)
        return response

    def _measured_reply(self, row, reply):
        return {"runBinding": self.record["binding"], "role": row["role"],
                "reservationDigest": row["reservationDigest"], "replyDigest": row["replyDigest"], "reply": reply}

    def _check_measured_reply(self, row, reply):
        stored = self.ledger._get("petclinic-model-reply", row.get("measuredReplyReceipt"))
        if any(stored.get(key) != value for key, value in self._measured_reply(row, reply).items()):
            raise RegistryError("LOCAL_HTTP_CHECKPOINT_STALE")

    def _terminal_record(self, row, checkpoint):
        return {"runBinding": self.record["binding"], "role": row["role"],
                "reservationDigest": row["reservationDigest"], "replyDigest": row["replyDigest"],
                "packetDigest": row["packetDigest"], "handleMapDigest": row["handleMapDigest"],
                "usage": [row["reportedTokens"], row["promptTokens"], row["completionTokens"]],
                "checkpointBinding": checkpoint["binding"],
                "terminalDigest": _digest((checkpoint["status"], checkpoint["reason"], checkpoint["candidates"]))}

    def check_terminal(self, role, checkpoint, request):
        self.require_current(role)
        rows = self._role_rows(role)
        row = rows[-1] if rows else {}
        if row.get("outcome") != "APPLIED" or not isinstance(row.get("terminalReceipt"), str):
            raise RegistryError("LOCAL_HTTP_CHECKPOINT_STALE")
        try:
            saved = self.ledger._get("local-http-terminal", row["terminalReceipt"])
            expected = self._terminal_record(row, checkpoint)
            packet_map = self._check_packet(row, request)
            reply = saved["rawReply"]
            if isinstance(self.profile, PetclinicRelevance):
                self._check_measured_reply(row, reply)
                if row["measuredReplyReceipt"] != saved.get("measuredReplyReceipt"):
                    raise RegistryError("LOCAL_HTTP_CHECKPOINT_STALE")
            field = "candidates" if role == "generation" else "witnesses"
            if (saved["handleMap"] != packet_map or _digest((row["reservationDigest"], reply)) != row["replyDigest"]
                    or self._canonical_selection(reply["plan"].get(field, []), packet_map) != checkpoint["candidates"]):
                raise RegistryError("LOCAL_HTTP_CHECKPOINT_STALE")
        except (RegistryError, KeyError, TypeError, ValueError):
            raise RegistryError("LOCAL_HTTP_CHECKPOINT_STALE") from None
        if any(saved.get(key) != value for key, value in expected.items()):
            raise RegistryError("LOCAL_HTTP_CHECKPOINT_STALE")

    def finish(self, role, reason, *, terminal=None, request=None):
        row = self._role_rows(role)[-1]
        self.require_current(role)
        if reason:
            self.hold(reason)
            return
        if isinstance(self.profile, AngularLocalHttpQualification):
            if terminal is None or request is None or row["outcome"] != "REPLIED":
                raise RegistryError("LOCAL_HTTP_CHECKPOINT_STALE")
            reply = row["reply"]
            field = "candidates" if role == "generation" else "witnesses"
            if (_digest((row["reservationDigest"], reply)) != row["replyDigest"]
                    or terminal["candidates"] != reply["plan"].get(field, [])):
                raise RegistryError("LOCAL_HTTP_CHECKPOINT_STALE")
            packet_map = self._check_packet(row, request)
            terminal["candidates"] = self._canonical_selection(terminal["candidates"], packet_map)
            received = {**self._terminal_record(row, terminal), "handleMap": packet_map, "rawReply": reply}
            if isinstance(self.profile, PetclinicRelevance):
                self._check_measured_reply(row, reply)
                received["measuredReplyReceipt"] = row["measuredReplyReceipt"]
            row["terminalReceipt"] = self.ledger._record("local-http-terminal", received)
        row["outcome"] = "APPLIED"
        del row["reply"]

    def report(self):
        return {"profileDigest": self.profile.digest, "hold": self.record.get("hold"),
                "attempts": [{key: value for key, value in row.items() if key != "reply"}
                             for row in self.record["attempts"]]}
