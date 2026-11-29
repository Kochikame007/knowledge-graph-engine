"""The guided checkpoint owns the operator-relayed adaptive exchange."""

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
from time import time

from kge_v5.acquisition.adaptive import AdaptiveReply
from kge_v5.sources.evidence import Locator, reject_sensitive_intake
from kge_v5.providers.fixture_qualification import ROLES, ReportedUsage, _source_bytes, _totals
from kge_v5.sources.registry import RegistryError, _authorize, _digest


ROLE_CALLS = 2
RESERVED_TOKENS = 24000
REQUEST_BYTES = 16 * 1024
SESSION_BYTES = 64 * 1024
TOOLS = frozenset({"list", "read", "search", "metadata"})


@dataclass(frozen=True)
class SupervisedRole:
    identity: str
    destination: str
    version: str = "supervised:1"


def profile_digest(configuration):
    return _digest(("supervised-exchange/1", configuration))


def validate_profile(configuration):
    if (not isinstance(configuration, dict)
            or configuration.keys() != {"repositoryId", "commit", "paths", "destinations", "expiresAt"}
            or not isinstance(configuration["repositoryId"], str)
            or not re.fullmatch(r"repo:[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", configuration["repositoryId"])
            or not isinstance(configuration["commit"], str)
            or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", configuration["commit"])
            or type(configuration["expiresAt"]) is not int or not 1 <= configuration["expiresAt"] <= 2**53 - 1):
        raise RegistryError("INVALID_SUPERVISED_PROFILE")
    paths = configuration["paths"]
    destinations = configuration["destinations"]
    if (not isinstance(paths, list) or not 1 <= len(paths) <= 128
            or any(not isinstance(path, str) or len(path) > 512 for path in paths)
            or len(set(paths)) != len(paths)
            or not isinstance(destinations, dict) or destinations.keys() != set(ROLES)
            or any(not isinstance(item, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", item)
                   for item in destinations.values())
            or len(set(destinations.values())) != len(ROLES)):
        raise RegistryError("INVALID_SUPERVISED_PROFILE")
    for path in paths:
        Locator(path)
    return {**configuration, "paths": sorted(paths)}


def roles_for(configuration, scope, actor, policy, *, check_expiry=True):
    if (scope.repository_id, scope.commit) != (configuration["repositoryId"], configuration["commit"]):
        raise RegistryError("SUPERVISED_SCOPE_MISMATCH")
    if check_expiry and time() >= configuration["expiresAt"]:
        raise RegistryError("SUPERVISED_EXPIRED")
    _authorize(actor, policy, "supervise_exchange",
               (scope.enterprise, scope.repository_id, scope.commit, profile_digest(configuration)))
    return tuple(SupervisedRole("supervised-" + role, configuration["destinations"][role]) for role in ROLES)


class ExchangeWaiting(Exception):
    pass


def read_response(path):
    def unique(pairs):
        record = dict(pairs)
        if len(record) != len(pairs):
            raise ValueError
        return record

    def invalid(_literal):
        raise ValueError

    with Path(path).open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise RegistryError("BUDGET_EXCEEDED")
    try:
        response = json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)
    except (ValueError, RecursionError):
        raise RegistryError("INVALID_SUPERVISED_RESPONSE") from None
    if not isinstance(response, dict):
        raise RegistryError("INVALID_SUPERVISED_RESPONSE")
    return response


def check_response(record, response):
    if (not isinstance(response, dict) or response.keys() != {"exchange", "plan"}
            or not isinstance(response["exchange"], dict)):
        raise RegistryError("INVALID_SUPERVISED_RESPONSE")
    waiting = record.get("waiting") if record else None
    fields = response["exchange"]
    if not waiting or fields != waiting["exchange"] or any(
            type(value) is not type(waiting["exchange"][key]) for key, value in fields.items()):
        raise RegistryError("SUPERVISED_RESPONSE_MISMATCH")
    if time() >= waiting["exchange"]["expiresAt"]:
        raise RegistryError("SUPERVISED_EXPIRED")


def check_packet_protection(waiting, protected_values):
    if waiting.get("protectionDigest") != _digest(sorted(set(protected_values))):
        raise RegistryError("ADAPTIVE_CHECKPOINT_STALE")
    reject_sensitive_intake(waiting["exchange"], protected_values)
    request = waiting["request"]
    reject_sensitive_intake({key: value for key, value in request.items() if key != "tools"}, protected_values)
    for tool in request["tools"]:
        # Tool contracts use "authorization" for a list of public policy operation names.
        reject_sensitive_intake({key: value for key, value in tool.items() if key != "authorization"}, protected_values)
        reject_sensitive_intake(tool["authorization"], protected_values)


def usage_report(record):
    attempts = record["attempts"]
    return {"profileDigest": record["profileDigest"], "hold": record.get("hold"),
            "waiting": record.get("waiting", {}).get("exchange"),
            "session": _totals(attempts),
            "roles": {role: _totals([item for item in attempts if item["role"] == role]) for role in ROLES},
            "attempts": attempts}


class SupervisedExchange:
    def __init__(self, configuration, state, session, enterprise, response, usage, authorize, protected_values):
        self.configuration = configuration
        self.session = session
        self.enterprise = enterprise
        self.response = response
        self.usage = usage
        self.authorize = authorize
        self.protected_values = protected_values
        self.record = state.setdefault("supervisedUsage", {
            "profileDigest": profile_digest(configuration), "attempts": [],
        })
        attempts = self.record["attempts"]
        if attempts and attempts[-1]["outcome"] == "CONSUMED":
            raise RegistryError("SUPERVISED_ATTEMPT_INTERRUPTED")

    def issue(self, role, binding, request, save):
        self.authorize(role)
        attempts = self.record["attempts"]
        if self.response is not None or self.record.get("waiting"):
            raise RegistryError("SUPERVISED_RESPONSE_MISMATCH")
        expires_at = min(self.configuration["expiresAt"], int(time()) + 900)
        if time() >= expires_at:
            raise RegistryError("SUPERVISED_EXPIRED")
        if len(attempts) >= ROLE_CALLS * len(ROLES) or sum(item["role"] == role for item in attempts) >= ROLE_CALLS:
            raise RegistryError("SUPERVISED_EXCHANGE_LIMIT")
        encoded = json.dumps(request, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
        source_bytes = _source_bytes(request["feedback"])
        if (source_bytes > REQUEST_BYTES
                or sum(item["sourceExcerptBytes"] for item in attempts) + source_bytes > SESSION_BYTES):
            raise RegistryError("SUPERVISED_EXCERPT_LIMIT")
        fields = {"sessionId": self.session, "enterpriseId": self.enterprise,
                  "repositoryId": self.configuration["repositoryId"], "commit": self.configuration["commit"],
                  "role": role, "destination": self.configuration["destinations"][role],
                  "attempt": len(attempts) + 1, "expiresAt": expires_at}
        fields["requestDigest"] = _digest((self.record["profileDigest"], fields, binding, request))
        waiting = {"exchange": fields, "request": request, "binding": binding,
                   "protectionDigest": _digest(sorted(set(self.protected_values)))}
        check_packet_protection(waiting, self.protected_values)
        attempts.append({**fields, "outcome": "WAITING", "measurement": "UNKNOWN", "reservedTokens": RESERVED_TOKENS,
                         "payloadBytes": len(encoded), "sourceExcerptBytes": source_bytes})
        self.record["waiting"] = waiting
        save()
        raise ExchangeWaiting

    def consume(self, role, binding, save):
        self.authorize(role)
        check_response(self.record, self.response)
        waiting = self.record["waiting"]
        check_packet_protection(waiting, self.protected_values)
        if waiting["binding"] != binding or waiting["exchange"]["role"] != role:
            raise RegistryError("SUPERVISED_RESPONSE_MISMATCH")
        attempt = self.record["attempts"][-1]
        attempt["outcome"] = "CONSUMED"
        self.record.pop("waiting")
        plan, self.response = self.response["plan"], None
        try:
            encoded = json.dumps(plan, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
            attempt["responseDigest"] = sha256(encoded.encode("ascii")).hexdigest()
            if self.usage is not None:
                usage, self.usage = self.usage, None
                if not isinstance(usage, ReportedUsage):
                    raise RegistryError("INVALID_TRANSPORT_USAGE")
                total = usage.checked()
                attempt.update(measurement="REPORTED", reportedTokens=total, **asdict(usage))
                if total > RESERVED_TOKENS:
                    raise RegistryError("SUPERVISED_REPORTED_TOKEN_LIMIT")
                plan = AdaptiveReply(plan, total, usage.input_tokens, usage.output_tokens,
                                     usage.cached_input_tokens, usage.reasoning_output_tokens)
        except (TypeError, ValueError, RecursionError):
            self.finish("INVALID_SUPERVISED_RESPONSE")
            save()
            raise RegistryError("INVALID_SUPERVISED_RESPONSE") from None
        except RegistryError as error:
            if error.code == "INVALID_TRANSPORT_USAGE":
                attempt["measurement"] = "INVALID"
            self.finish(error.code)
            save()
            raise
        save()
        self.require_current(role)
        return plan

    def require_current(self, role):
        self.authorize(role)
        if time() >= self.record["attempts"][-1]["expiresAt"]:
            raise RegistryError("SUPERVISED_EXPIRED")

    def finish(self, reason):
        self.record["attempts"][-1]["outcome"] = reason or "ACCEPTED"
        if reason:
            self.record["hold"] = reason

    def require_open(self):
        if reason := self.record.get("hold"):
            raise RegistryError(reason)

    def require_finished(self):
        if self.response is not None or self.record.get("waiting"):
            raise RegistryError("SUPERVISED_RESPONSE_MISMATCH")
