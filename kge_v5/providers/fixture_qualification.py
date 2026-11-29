"""Opt-in offline fixture limits and durable transport-attempt accounting."""

from dataclasses import asdict, dataclass
import json
import re
from time import monotonic, time

from kge_v5.sources.evidence import Locator
from kge_v5.sources.registry import RegistryError, _authorize, _digest


_MAXIMUMS = {
    "launch_tokens": 24000, "role_tokens": 48000, "session_tokens": 96000, "role_calls": 2,
    "launch_seconds": 25, "session_seconds": 120, "request_source_bytes": 16 * 1024,
    "session_source_bytes": 64 * 1024, "role_tools": 36, "role_reads": 96, "role_candidates": 24,
}
ROLES = ("generation", "verification")
_PATH_LIMIT = 128


@dataclass(frozen=True)
class FixtureLimits:
    launch_tokens: int
    role_tokens: int
    session_tokens: int
    role_calls: int
    launch_seconds: int
    session_seconds: int
    request_source_bytes: int
    session_source_bytes: int
    role_tools: int
    role_reads: int
    role_candidates: int

    def __post_init__(self):
        if (any(type(value) is not int or not 1 <= value <= _MAXIMUMS[name]
                for name, value in asdict(self).items())
                or not self.launch_tokens <= self.role_tokens <= self.session_tokens
                or self.launch_seconds > self.session_seconds
                or self.request_source_bytes > self.session_source_bytes):
            raise RegistryError("INVALID_FIXTURE_PROFILE")


@dataclass(frozen=True)
class FixtureQualification:
    engine_pin: str
    cli_digest: str
    deployment: str
    account: str
    model: str
    enterprise: str
    repository: str
    commit: str
    paths: tuple
    roles: tuple
    limits: FixtureLimits

    def __post_init__(self):
        labels = (self.deployment, self.account, self.model, self.enterprise, self.repository)
        if (not isinstance(self.limits, FixtureLimits)
                or any(not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", value)
                       for value in labels)
                or not all(isinstance(value, str) and re.fullmatch(pattern, value) for value, pattern in (
                    (self.engine_pin, r"[0-9a-f]{40}"), (self.cli_digest, r"[0-9a-f]{64}"),
                    (self.commit, r"(?:[0-9a-f]{40}|[0-9a-f]{64})")))
                or not isinstance(self.roles, tuple) or len(self.roles) != 2
                or any(not isinstance(role, tuple) or len(role) != 3
                       or any(not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", value)
                              for value in role) for role in self.roles)
                or self.roles[0][0] == self.roles[1][0] or self.roles[0][2] == self.roles[1][2]
                or not isinstance(self.paths, tuple) or not 1 <= len(self.paths) <= _PATH_LIMIT
                or any(not isinstance(path, str) for path in self.paths)):
            raise RegistryError("INVALID_FIXTURE_PROFILE")
        for path in self.paths:
            Locator(path)
        if self.paths != tuple(sorted(set(self.paths))):
            raise RegistryError("INVALID_FIXTURE_PROFILE")

    @property
    def digest(self):
        return _digest(("offline-fixture/1", asdict(self)))

    def authorize(self, scope, actor, policy):
        source = (scope.enterprise, scope.repository_id, scope.commit)
        if source != (self.enterprise, self.repository, self.commit):
            raise RegistryError("FIXTURE_PROFILE_SCOPE_MISMATCH")
        _authorize(actor, policy, "qualify_fixture", (*source, self.digest))


@dataclass(frozen=True)
class ReportedUsage:
    """Trusted transport metadata on a reply or provider error."""

    input_tokens: int
    output_tokens: int
    cached_input_tokens: int | None = None
    reasoning_output_tokens: int | None = None

    def checked(self):
        required = (self.input_tokens, self.output_tokens)
        optional = (self.cached_input_tokens, self.reasoning_output_tokens)
        if (any(type(value) is not int or value < 0 for value in required)
                or any(value is not None and (type(value) is not int or not 0 <= value <= maximum)
                       for value, maximum in zip(optional, required))):
            raise RegistryError("INVALID_TRANSPORT_USAGE")
        return self.input_tokens + self.output_tokens


def _source_bytes(value):
    if isinstance(value, dict):
        if value.get("kind") == "UNTRUSTED_SOURCE":
            return len(value["text"].encode("utf-8"))
        return sum(map(_source_bytes, value.values()))
    if isinstance(value, list):
        return sum(map(_source_bytes, value))
    return 0


def _totals(attempts):
    return {
        "attempts": len(attempts),
        "measuredAttempts": sum("reportedTokens" in attempt for attempt in attempts),
        "reportedTokens": sum(attempt.get("reportedTokens", 0) for attempt in attempts),
        "unreconciledTokens": sum(attempt["reservedTokens"] for attempt in attempts
                                  if "reportedTokens" not in attempt),
        "payloadBytes": sum(attempt["payloadBytes"] for attempt in attempts),
        "sourceExcerptBytes": sum(attempt["sourceExcerptBytes"] for attempt in attempts),
    }


def fixture_usage_report(record):
    attempts = [dict(attempt) for attempt in record["attempts"]]
    return {"profileDigest": record["profileDigest"], "hold": record.get("hold"),
            "session": _totals(attempts), "roles": {
                role: _totals([attempt for attempt in attempts if attempt["role"] == role]) for role in ROLES},
            "attempts": attempts}


class FixtureAttempts:
    """The guided job checkpoint owns attempts, including indeterminate in-flight reservations."""

    def __init__(self, profile, state, checkpoint, timeout):
        self.profile = profile
        self.checkpoint = checkpoint
        self.state = state
        self.record = state.setdefault("fixtureUsage", {
            "profileDigest": profile.digest, "deadline": time() + min(timeout, profile.limits.session_seconds),
            "attempts": [],
        })
        if self.record["profileDigest"] != profile.digest:
            raise RegistryError("ADAPTIVE_CHECKPOINT_STALE")
        self.deadline = monotonic() + (self.record["deadline"] - time())
        if any(attempt["outcome"] in {"RESERVED", "AWAITING_VALIDATION"} for attempt in self.record["attempts"]):
            self.hold("FIXTURE_ATTEMPT_INTERRUPTED")

    def hold(self, reason):
        if not self.record.get("hold"):
            self.record["hold"] = reason
            self.checkpoint(self.state)

    def require_open(self):
        if reason := self.record.get("hold"):
            raise RegistryError(reason)

    def finish_plan(self, reason):
        self.record["attempts"][-1]["outcome"] = reason or "ACCEPTED"
        if reason:
            self.hold(reason)

    def invoke(self, role, request, launch, decode):
        self.require_open()
        if role not in ROLES:
            raise RegistryError("INVALID_FIXTURE_PROFILE")
        limits = self.profile.limits
        admitted_at = monotonic()
        session_deadline = min(self.deadline, admitted_at + (self.record["deadline"] - time()))
        # Keep this bound through the durable reservation and worker dispatch.
        deadline = min(session_deadline, admitted_at + limits.launch_seconds)
        if monotonic() >= session_deadline:
            self.hold("FIXTURE_SESSION_TIMEOUT")
            self.require_open()
        attempts = self.record["attempts"]
        session = _totals(attempts)
        current = _totals([attempt for attempt in attempts if attempt["role"] == role])
        reserved = limits.launch_tokens
        source_bytes = _source_bytes(request["feedback"])
        if (current["attempts"] >= limits.role_calls
                or current["reportedTokens"] + current["unreconciledTokens"] + reserved > limits.role_tokens):
            raise RegistryError("FIXTURE_ROLE_LIMIT")
        if (session["reportedTokens"] + session["unreconciledTokens"] + reserved > limits.session_tokens
                or source_bytes > limits.request_source_bytes
                or session["sourceExcerptBytes"] + source_bytes > limits.session_source_bytes):
            self.hold("FIXTURE_SESSION_LIMIT")
            self.require_open()
        payload_size = len(json.dumps(request, ensure_ascii=True, separators=(",", ":"), allow_nan=False))
        attempt = {"role": role, "reservedTokens": reserved, "outcome": "RESERVED",
                   "payloadBytes": payload_size, "sourceExcerptBytes": source_bytes}
        attempts.append(attempt)
        self.checkpoint(self.state)
        try:
            wall_expired = time() >= self.record["deadline"]
            now = monotonic()
            if wall_expired or now >= session_deadline:
                raise RegistryError("FIXTURE_SESSION_TIMEOUT")
            if now >= deadline:
                raise RegistryError("MODEL_TIMEOUT")
            response = launch(deadline, request)
            usage = decode(response)
            reason = None
        except RegistryError as error:
            response, usage, reason = None, getattr(error, "usage", None), error.code

        try:
            if usage is None:
                attempt["measurement"] = "INVALID" if reason == "INVALID_TRANSPORT_USAGE" else "UNKNOWN"
                reason = reason or "MODEL_USAGE_UNAVAILABLE"
            else:
                if not isinstance(usage, ReportedUsage):
                    raise RegistryError("INVALID_TRANSPORT_USAGE")
                total = usage.checked()
                attempt.update(measurement="REPORTED", reportedTokens=total, **asdict(usage))
                if total > reserved:
                    reason = "FIXTURE_REPORTED_TOKEN_LIMIT"
        except RegistryError as error:
            attempt["measurement"], reason = "INVALID", error.code
        attempt["outcome"] = reason or "AWAITING_VALIDATION"
        if reason:
            self.hold(reason)
            raise RegistryError(reason)
        self.checkpoint(self.state)
        return response
