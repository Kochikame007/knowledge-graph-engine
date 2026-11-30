"""Dummy-only transport admission for the scoped local HTTP benchmark."""

from dataclasses import dataclass
from hashlib import sha256
import json
import math
import re
from time import monotonic, time

from kge_v5.acquisition.adaptive import AdaptiveReply
from kge_v5.acquisition.http_profile import GuidedHttpProfile
from kge_v5.agents import RoleAdapter
from kge_v5.providers.fixture_qualification import ROLES
from kge_v5.sources.evidence import reject_sensitive_intake
from kge_v5.sources.registry import RegistryError, _authorize, _digest


CALLS_PER_ROLE = 4
BYTES_PER_PACKET = 16 * 1024
EXCERPT_BYTES = 4852
PINNED_BLOB_BYTES = 9002
CONTEXT = 8192
MODEL = "qwen3.5-9b-8k:latest"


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
        return _digest(("sock-shop-local-http/dummy/1", super().digest, self.run_id, self.session_id, self.runtime_digest,
                        self.deployment_digest, self.expires, MODEL, CONTEXT, CALLS_PER_ROLE, 180, 600, 2700,
                        BYTES_PER_PACKET, EXCERPT_BYTES, PINNED_BLOB_BYTES))

    def authorize_run(self, scope, actor, policy, session, binding):
        self.authorize(scope, actor, policy)
        _authorize(actor, policy, "qualify_local_http_dummy",
                   (scope.enterprise, scope.repository_id, scope.commit, self.digest, session, binding))


@dataclass(frozen=True)
class DummyLocalHttpRole(RoleAdapter):
    """Registration marker for trusted in-process test callbacks. LocalHost creates none."""


def _wire(value):
    try:
        return json.dumps(value, ensure_ascii=True, allow_nan=False).encode("ascii")
    except (ValueError, TypeError, RecursionError):
        raise RegistryError("INVALID_LOCAL_HTTP_PACKET") from None


class LocalHttpAttempts:
    def __init__(self, profile, state, save, session, timeout, authorize, protected):
        if session != profile.session_id:
            raise RegistryError("INVALID_LOCAL_HTTP_SESSION")
        self.profile, self.state, self.save = profile, state, save
        self.authorize, self.protected = authorize, protected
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
                    or type(row.get("sourceBytes")) is not int or not 0 <= row["sourceBytes"] <= EXCERPT_BYTES
                    or row["outcome"] != "APPLIED" and index != len(self.record["attempts"])):
                raise RegistryError("LOCAL_HTTP_CHECKPOINT_STALE")
            if row["outcome"] == "RESERVED":
                self.hold("LOCAL_HTTP_ATTEMPT_INTERRUPTED")
        self.require_open()
        if any(len(self._role_rows(role)) > CALLS_PER_ROLE or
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
        return size

    def resume(self, role, calls):
        rows = self._role_rows(role)
        if len(rows) != calls:
            raise RegistryError("LOCAL_HTTP_CHECKPOINT_STALE")
        if rows and rows[-1]["outcome"] == "REPLIED":
            row = rows[-1]
            self.require_current(role)
            if _digest(row["reply"]) != row["replyDigest"]:
                raise RegistryError("LOCAL_HTTP_CHECKPOINT_STALE")
            return AdaptiveReply(**row["reply"])
        return None

    def invoke(self, role, request, transport, envelope):
        self.require_current(role)
        attempts = self.record["attempts"]
        rows = self._role_rows(role)
        remaining = min(CALLS_PER_ROLE - len(rows), 2 * CALLS_PER_ROLE - len(attempts))
        if remaining <= 0 or request["remaining"]["modelCalls"] != remaining:
            raise RegistryError("LOCAL_HTTP_CALL_LIMIT")
        if request["requirement"]["readExtents"] != self.profile.extents():
            raise RegistryError("INVALID_LOCAL_HTTP_PACKET")
        source = self._feedback_bytes(request)
        if source and not rows:
            raise RegistryError("INVALID_LOCAL_HTTP_PACKET")
        if (source > EXCERPT_BYTES or sum(row["sourceBytes"] for row in rows) + source > 3 * EXCERPT_BYTES
                or sum(row["sourceBytes"] for row in attempts) + source > 6 * EXCERPT_BYTES):
            raise RegistryError("LOCAL_HTTP_BYTE_LIMIT")
        body = _wire(envelope)
        reject_sensitive_intake(envelope, self.protected)
        if len(body) > BYTES_PER_PACKET:
            raise RegistryError("LOCAL_HTTP_BYTE_LIMIT")
        deadline = min(self.record["deadline"], monotonic() + 180)
        row = {"role": role, "ordinal": len(attempts) + 1, "outcome": "RESERVED", "deadline": deadline,
               "packetDigest": sha256(body).hexdigest(), "payloadBytes": len(body), "sourceBytes": source,
               "reservedTokens": CONTEXT}
        attempts.append(row)
        self.save(self.state)
        try:
            self.require_current(role, deadline)
            response = transport(request)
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
            wire = {"model": MODEL, "done": True, "message": {"role": "assistant",
                    "content": _wire(response.plan).decode("ascii")},
                    "prompt_eval_count": count[0], "eval_count": count[1]}
            if len(_wire(wire)) > BYTES_PER_PACKET:
                raise RegistryError("LOCAL_HTTP_BYTE_LIMIT")
            reject_sensitive_intake(response.plan, self.protected)
        except RegistryError as error:
            self.hold(error.code)
            raise
        except Exception:
            self.hold("LOCAL_HTTP_TRANSPORT_FAILED")
            raise RegistryError("LOCAL_HTTP_TRANSPORT_FAILED") from None
        reply = {"plan": response.plan, "total_tokens": response.total_tokens,
                 "prompt_tokens": count[0], "completion_tokens": count[1]}
        row.update(outcome="REPLIED", reply=reply, replyDigest=_digest(reply))
        self.save(self.state)
        return response

    def finish(self, role, reason):
        row = self._role_rows(role)[-1]
        self.require_current(role)
        if reason:
            self.hold(reason)
            return
        row["outcome"] = "APPLIED"
        del row["reply"]

    def report(self):
        return {"profileDigest": self.profile.digest, "hold": self.record.get("hold"),
                "attempts": [{key: value for key, value in row.items() if key != "reply"}
                             for row in self.record["attempts"]]}
