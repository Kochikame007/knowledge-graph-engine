"""The guided checkpoint owns the operator-relayed adaptive exchange."""

from collections import Counter
from copy import deepcopy
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
from time import time

from kge_v5.acquisition.adaptive import AdaptiveReply
from kge_v5.agents import _check_size
from kge_v5.sources.evidence import Locator, reject_sensitive_intake
from kge_v5.providers.fixture_qualification import ROLES, ReportedUsage, _source_bytes, _totals
from kge_v5.sources.registry import RegistryError, _authorize, _digest
from kge_v5.sources.source import snapshot_identity


ROLE_CALLS = 2
RESERVED_TOKENS = 24000
REQUEST_BYTES = 16 * 1024
SESSION_BYTES = 64 * 1024
TOOLS = frozenset({"list", "read", "search", "metadata"})
OFFLINE_VERSION = "bench-02r-offline/1"
LIVE_VERSION = "bench-02r-supervised-live/1"
LIVE_DESTINATIONS = {role: f"supervised:bench-02r:three-route:{role}" for role in ROLES}
# Normalized scope and ten approved extents from the accepted three-route manifest.
LIVE_SCOPE_DIGEST = "fd9d6c99fdfd9f745f679abf84d6b55bab5844c2d143a233262877d721f994ac"
OFFLINE_ROLE_CALLS = 6
OFFLINE_PACKET_SOURCE_BYTES = 16791
OFFLINE_ROLE_SOURCE_BYTES = 34059
WIRE_BYTES = 64 * 1024
PLAN_BYTES = 16 * 1024


@dataclass(frozen=True)
class SupervisedRole:
    identity: str
    destination: str
    version: str = "supervised:1"


def profile_digest(configuration):
    return _digest((configuration.get("version", "supervised-exchange/1"), configuration))


def route_key(requirement):
    return (requirement["category"], requirement.get("format"), requirement["scopeId"])


def _offline_routes(configuration):
    routes = configuration["routes"]
    if not isinstance(routes, list) or len(routes) != 3:
        raise RegistryError("INVALID_SUPERVISED_PROFILE")
    normalized = {}
    used_paths = set()
    shapes = {("api", ".proto"), ("api", None), ("call", ".go")}
    for route in routes:
        if (not isinstance(route, dict) or route.keys() != {"category", "format", "scopeId", "scope", "reads"}
                or not all(isinstance(route[key], str) for key in ("category", "scopeId", "scope"))
                or route["format"] is not None and not isinstance(route["format"], str)
                or (route["category"], route["format"]) not in shapes
                or not isinstance(route["reads"], list) or not 1 <= len(route["reads"]) <= 12):
            raise RegistryError("INVALID_SUPERVISED_PROFILE")
        shapes.remove((route["category"], route["format"]))
        root = route["scope"]
        if route["format"] == ".proto":
            if (root, route["scopeId"]) != (".", configuration["repositoryId"]):
                raise RegistryError("INVALID_SUPERVISED_PROFILE")
        else:
            Locator(root)
            if not re.fullmatch(r"module:[0-9a-f]{64}", route["scopeId"]):
                raise RegistryError("INVALID_SUPERVISED_PROFILE")
        reads = {}
        for extent in route["reads"]:
            fields = {"path", "sourceBytes", "contentDigest"}
            if (not isinstance(extent, dict) or extent.keys() not in (fields, fields | {"startLine", "endLine"})
                    or extent["path"] not in configuration["paths"]
                    or not isinstance(extent["contentDigest"], str)
                    or not re.fullmatch(r"[0-9a-f]{64}", extent["contentDigest"])
                    or type(extent["sourceBytes"]) is not int or extent["sourceBytes"] < 1):
                raise RegistryError("INVALID_SUPERVISED_PROFILE")
            locator = extent_locator(extent)
            if (locator.start_line is None and "startLine" in extent or locator in reads
                    or root != "." and not locator.path.startswith(root + "/")):
                raise RegistryError("INVALID_SUPERVISED_PROFILE")
            reads[locator] = extent
            used_paths.add(locator.path)
        if sum(extent["sourceBytes"] for extent in reads.values()) > OFFLINE_PACKET_SOURCE_BYTES:
            raise RegistryError("INVALID_SUPERVISED_PROFILE")
        normalized[route_key(route)] = {**route, "reads": sorted(reads.values(), key=lambda item: (
            item["path"], item.get("startLine", 0), item.get("endLine", 0)))}
    if (len({route["scope"] for route in normalized.values()}) != 3
            or len({route["scopeId"] for route in normalized.values()}) != 3
            or used_paths != set(configuration["paths"])
            or sum(extent["sourceBytes"] for route in normalized.values() for extent in route["reads"])
            > OFFLINE_ROLE_SOURCE_BYTES):
        raise RegistryError("INVALID_SUPERVISED_PROFILE")
    return sorted(normalized.values(), key=lambda route: route["scope"])


def extent_locator(extent):
    return Locator(extent["path"], extent.get("startLine"), extent.get("endLine"))


def validate_profile(configuration):
    fields = {"repositoryId", "commit", "paths", "destinations", "expiresAt"}
    version = configuration.get("version") if isinstance(configuration, dict) else None
    bounded = version in (OFFLINE_VERSION, LIVE_VERSION)
    identity = {"version", "enterpriseId", "snapshotId", "registryRevision", "mappingApproval", "routes"}
    if (not isinstance(configuration, dict)
            or configuration.keys() != fields | (identity if bounded else set())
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
    if bounded:
        patterns = {"enterpriseId": r"enterprise:[A-Za-z0-9][A-Za-z0-9._:-]{0,127}",
                    "snapshotId": r"snap:[0-9a-f]{64}", "registryRevision": r"[0-9a-f]{64}",
                    "mappingApproval": r"approval:[0-9a-f]{64}"}
        if any(not isinstance(configuration[key], str) or not re.fullmatch(pattern, configuration[key])
               for key, pattern in patterns.items()):
            raise RegistryError("INVALID_SUPERVISED_PROFILE")
        normalized = {**configuration, "paths": sorted(paths), "routes": _offline_routes(configuration)}
        if version == OFFLINE_VERSION:
            if any(not item.startswith("offline:") for item in destinations.values()):
                raise RegistryError("INVALID_SUPERVISED_PROFILE")
        elif (destinations != LIVE_DESTINATIONS or _digest({
                key: value for key, value in normalized.items() if key not in ("version", "destinations", "expiresAt")
                }) != LIVE_SCOPE_DIGEST):
            raise RegistryError("INVALID_SUPERVISED_PROFILE")
        return normalized
    return {**configuration, "paths": sorted(paths)}


def roles_for(configuration, scope, actor, policy, *, check_expiry=True):
    if (scope.repository_id, scope.commit) != (configuration["repositoryId"], configuration["commit"]):
        raise RegistryError("SUPERVISED_SCOPE_MISMATCH")
    if check_expiry and time() >= configuration["expiresAt"]:
        raise RegistryError("SUPERVISED_EXPIRED")
    if "routes" in configuration and (configuration["enterpriseId"], configuration["snapshotId"],
                                     configuration["registryRevision"]) != (
            scope.enterprise, snapshot_identity(scope), scope.registry_revision):
        raise RegistryError("SUPERVISED_SCOPE_MISMATCH")
    _authorize(actor, policy, "supervise_exchange",
               (scope.enterprise, scope.repository_id, scope.commit, profile_digest(configuration)))
    return tuple(SupervisedRole("supervised-" + role, configuration["destinations"][role],
                               configuration.get("version", "supervised:1")) for role in ROLES)


def check_offline_registry(configuration, registry):
    if not any(item.get("approvalId") == configuration["mappingApproval"]
               and item["repositoryId"] == configuration["repositoryId"]
               for item in registry.get("providerMappings", ())):
        raise RegistryError("SUPERVISED_SCOPE_MISMATCH")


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
        raw = stream.read(WIRE_BYTES + 1)
    if len(raw) > WIRE_BYTES:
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


def check_offline_response(configuration, response):
    _check_size(response, WIRE_BYTES)
    plan = response["plan"]
    _check_size(plan, PLAN_BYTES)
    fields = response["exchange"]
    route = next(route for route in configuration["routes"] if route["scopeId"] == fields["scopeId"])
    if not isinstance(plan, dict) or not isinstance(plan.get("actions"), list):
        raise RegistryError("INVALID_INVESTIGATION_PLAN")
    if fields["routeAttempt"] == 2 and (plan.get("status") == "CONTINUE" or plan["actions"]):
        raise RegistryError("SUPERVISED_EXCHANGE_LIMIT")
    locators = {extent_locator(extent) for extent in route["reads"]}
    for action in plan["actions"]:
        if (not isinstance(action, dict) or action.keys() != {"tool", "args"} or action["tool"] != "read"
                or not isinstance(action["args"], dict)
                or action["args"].keys() not in ({"path"}, {"path", "startLine", "endLine"})
                or extent_locator(action["args"]) not in locators
                or "startLine" in action["args"] and action["args"]["startLine"] is None):
            raise RegistryError("OUTSIDE_REQUESTED_SCOPE")
    if configuration.get("version") == LIVE_VERSION:
        if (fields["routeAttempt"] == 1 and (
                plan.get("status") != "CONTINUE" or len(plan["actions"]) != len(locators)
                or {extent_locator(action["args"]) for action in plan["actions"]} != locators)
                or fields["routeAttempt"] == 2 and (
                    plan.get("status") != "SUBMIT" or not plan.get(
                        "candidates" if fields["role"] == "generation" else "witnesses"))):
            raise RegistryError("SUPERVISED_ROUTE_INCOMPLETE")


def check_live_route(configuration, fields):
    routes = sorted(configuration["routes"], key=lambda route: ("." != route["scope"],
                                                               route["category"] != "api"))
    order = [(role, route["scopeId"], turn) for role in ROLES for route in routes for turn in (1, 2)]
    attempt = fields["attempt"]
    if not 1 <= attempt <= len(order) or order[attempt - 1] != (
            fields["role"], fields["scopeId"], fields["routeAttempt"]):
        raise RegistryError("SUPERVISED_ROUTE_INCOMPLETE")


def check_offline_packet(configuration, record, *, session_id):
    """Return the sole pending reservation after validating its ledger and packet."""
    digest = profile_digest(configuration)
    if (not isinstance(record, dict) or record.get("profileDigest") != digest or record.get("hold")
            or record.get("routes") != sorted(route["scopeId"] for route in configuration["routes"])):
        raise RegistryError("ADAPTIVE_CHECKPOINT_STALE")
    waiting = record.get("waiting")
    attempts = record.get("attempts")
    if (not isinstance(waiting, dict) or not isinstance(attempts, list)
            or not 1 <= len(attempts) <= OFFLINE_ROLE_CALLS * len(ROLES)):
        raise RegistryError("ADAPTIVE_CHECKPOINT_STALE")
    envelope = waiting.get("exchange")
    request = waiting.get("request")
    identity = {"sessionId": session_id, "enterpriseId": configuration["enterpriseId"],
                "repositoryId": configuration["repositoryId"], "commit": configuration["commit"]}
    if (not isinstance(envelope, dict)
            or envelope.keys() != identity.keys() | {"role", "destination", "attempt", "expiresAt",
                                                       "scopeId", "routeAttempt", "requestDigest"}
            or not isinstance(session_id, str) or not session_id or envelope["sessionId"] != session_id
            or not isinstance(waiting.get("binding"), str) or not isinstance(request, dict)
            or not isinstance(request.get("feedback"), list)):
        raise RegistryError("ADAPTIVE_CHECKPOINT_STALE")
    fields = {key: value for key, value in envelope.items() if key != "requestDigest"}
    try:
        expected = {**envelope, "outcome": "WAITING", "measurement": "UNKNOWN", "reservedTokens": RESERVED_TOKENS,
                    "sourceExcerptBytes": _source_bytes(request["feedback"]), "payloadBytes": _wire_size(request),
                    "requestBytes": _wire_size({"exchange": envelope, "supervisedRequest": request})}
        packet_digest = _digest((digest, fields, waiting["binding"], request))
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        raise RegistryError("ADAPTIVE_CHECKPOINT_STALE") from None
    final = attempts[-1]
    if configuration.get("version") == LIVE_VERSION and isinstance(final, dict) and "sendClaimDigest" in final:
        if not isinstance(final["sendClaimDigest"], str) or not re.fullmatch(r"[0-9a-f]{64}", final["sendClaimDigest"]):
            raise RegistryError("ADAPTIVE_CHECKPOINT_STALE")
        expected["sendClaimDigest"] = final["sendClaimDigest"]
    if (envelope["requestDigest"] != packet_digest or not isinstance(final, dict) or final != expected
            or any(type(final[key]) is not type(value) for key, value in expected.items())):
        raise RegistryError("ADAPTIVE_CHECKPOINT_STALE")
    _check_offline_sequence(configuration, attempts, identity)
    return final


def _check_offline_sequence(configuration, attempts, identity):
    roles = configuration["destinations"]
    scopes = {route["scopeId"] for route in configuration["routes"]}
    ordinals, role_attempts, role_bytes = Counter(), Counter(), Counter()
    digests = set()
    for number, row in enumerate(attempts, 1):
        outcome = "WAITING" if number == len(attempts) else "ACCEPTED"
        if (not isinstance(row, dict) or row.get("outcome") != outcome
                or any(row.get(key) != value for key, value in identity.items())):
            raise RegistryError("ADAPTIVE_CHECKPOINT_STALE")
        role, route = row.get("role"), row.get("scopeId")
        request_digest = row.get("requestDigest")
        if (not isinstance(role, str) or role not in roles or row.get("destination") != roles[role]
                or not isinstance(route, str) or route not in scopes
                or not isinstance(request_digest, str) or not re.fullmatch(r"[0-9a-f]{64}", request_digest)
                or request_digest in digests):
            raise RegistryError("ADAPTIVE_CHECKPOINT_STALE")
        digests.add(request_digest)
        role_attempts[role] += 1
        ordinals[role, route] += 1
        bounds = {"attempt": (number, number), "routeAttempt": (ordinals[role, route], ordinals[role, route]),
                  "reservedTokens": (RESERVED_TOKENS, RESERVED_TOKENS), "expiresAt": (1, configuration["expiresAt"]),
                  "payloadBytes": (1, WIRE_BYTES), "requestBytes": (1, WIRE_BYTES),
                  "sourceExcerptBytes": (0, OFFLINE_PACKET_SOURCE_BYTES)}
        if (ordinals[role, route] > ROLE_CALLS or role_attempts[role] > OFFLINE_ROLE_CALLS
                or any(type(row.get(key)) is not int or not low <= row[key] <= high
                       for key, (low, high) in bounds.items())
                or not row["sourceExcerptBytes"] <= row["payloadBytes"] < row["requestBytes"]):
            raise RegistryError("ADAPTIVE_CHECKPOINT_STALE")
        role_bytes[role] += row["sourceExcerptBytes"]
    if any(value > OFFLINE_ROLE_SOURCE_BYTES for value in role_bytes.values()):
        raise RegistryError("ADAPTIVE_CHECKPOINT_STALE")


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
    def totals(selected):
        result = _totals(selected)
        if "routes" in record:
            result.update({name: sum(item.get(name, 0) for item in selected)
                           for name in ("reservedTokens", "requestBytes", "responseBytes", "planBytes")})
        return result

    result = {"profileDigest": record["profileDigest"], "hold": record.get("hold"),
              "waiting": record.get("waiting", {}).get("exchange"),
              "session": totals(attempts),
              "roles": {role: totals([item for item in attempts if item["role"] == role]) for role in ROLES},
              "attempts": attempts}
    if "routes" in record:
        result["routes"] = {scope: {role: totals([item for item in attempts
                                                 if item["scopeId"] == scope and item["role"] == role])
                                   for role in ROLES} for scope in record["routes"]}
    return result


def _wire_size(payload):
    return len(json.dumps(payload, ensure_ascii=True, separators=(",", ":"), allow_nan=False))


class SupervisedExchange:
    def __init__(self, configuration, state, session, enterprise, response, usage, authorize, protected_values,
                 *, relay_authorize=None, relay_accept=None, relay_digest=None):
        self.configuration = configuration
        self.session = session
        self.enterprise = enterprise
        self.response = response
        self.usage = usage
        self.authorize = authorize
        self.protected_values = protected_values
        self.live = configuration.get("version") == LIVE_VERSION
        self.relay_accept = relay_accept
        if self.live and (relay_authorize is None or relay_accept is None or not relay_digest):
            raise RegistryError("SUPERVISED_APPROVAL_REQUIRED")
        if self.live:
            def authorize_live(role):
                authorize(role)
                relay_authorize()
            self.authorize = authorize_live
        self.routes = {route["scopeId"]: route for route in configuration.get("routes", ())}
        self.role_calls = OFFLINE_ROLE_CALLS if self.routes else ROLE_CALLS
        self.record = state.setdefault("supervisedUsage", {
            "profileDigest": profile_digest(configuration), "attempts": [],
            **({"routes": sorted(self.routes)} if self.routes else {}),
            **({"relay": {"approvalDigest": relay_digest, "claims": {}, "replies": {}}} if self.live else {}),
        })
        if not isinstance(self.record, dict) or self.record.get("profileDigest") != profile_digest(configuration):
            raise RegistryError("ADAPTIVE_CHECKPOINT_STALE")
        if self.live:
            relay = self.record.get("relay")
            if not isinstance(relay, dict) or relay.get("approvalDigest") != relay_digest:
                raise RegistryError("ADAPTIVE_CHECKPOINT_STALE")
        if not (self.routes and "waiting" in self.record):
            attempts = self.record["attempts"]
            if attempts and attempts[-1]["outcome"] == "CONSUMED":
                raise RegistryError("SUPERVISED_ATTEMPT_INTERRUPTED")

    def tool_options(self, scope_id):
        if self.routes:
            reads = self.routes[scope_id]["reads"]
            return {"allowed_tools": {"read"}, "allowed_paths": {item["path"] for item in reads},
                    "approved_reads": {extent_locator(item): (item["contentDigest"], item["sourceBytes"])
                                       for item in reads}}
        return {"allowed_tools": TOOLS, "allowed_paths": self.configuration["paths"]}

    def read_extents(self, scope_id):
        return [{key: item[key] for key in ("path", "startLine", "endLine") if key in item}
                for item in self.routes[scope_id]["reads"]]

    def issue(self, role, binding, request, save):
        self.authorize(role)
        attempts = self.record["attempts"]
        if self.response is not None or self.record.get("waiting"):
            raise RegistryError("SUPERVISED_RESPONSE_MISMATCH")
        expires_at = min(self.configuration["expiresAt"], int(time()) + 900)
        if time() >= expires_at:
            raise RegistryError("SUPERVISED_EXPIRED")
        role_attempts = [item for item in attempts if item["role"] == role]
        if len(attempts) >= self.role_calls * len(ROLES) or len(role_attempts) >= self.role_calls:
            raise RegistryError("SUPERVISED_EXCHANGE_LIMIT")
        payload_bytes = _wire_size(request)
        source_bytes = _source_bytes(request["feedback"])
        packet_cap = OFFLINE_PACKET_SOURCE_BYTES if self.routes else REQUEST_BYTES
        session_cap = OFFLINE_ROLE_SOURCE_BYTES * len(ROLES) if self.routes else SESSION_BYTES
        if (source_bytes > packet_cap
                or sum(item["sourceExcerptBytes"] for item in attempts) + source_bytes > session_cap
                or self.routes and sum(item["sourceExcerptBytes"] for item in role_attempts) + source_bytes
                > OFFLINE_ROLE_SOURCE_BYTES):
            raise RegistryError("SUPERVISED_EXCERPT_LIMIT")
        fields = {"sessionId": self.session, "enterpriseId": self.enterprise,
                  "repositoryId": self.configuration["repositoryId"], "commit": self.configuration["commit"],
                  "role": role, "destination": self.configuration["destinations"][role],
                  "attempt": len(attempts) + 1, "expiresAt": expires_at}
        if self.routes:
            scope = request["requirement"]
            route = self.routes.get(scope["scopeId"])
            if not route or route_key(scope) != route_key(route) or scope["scope"] != route["scope"]:
                raise RegistryError("SUPERVISED_SCOPE_MISMATCH")
            route_calls = sum(item["scopeId"] == scope["scopeId"] for item in role_attempts)
            if route_calls >= ROLE_CALLS:
                raise RegistryError("SUPERVISED_EXCHANGE_LIMIT")
            fields.update(scopeId=scope["scopeId"], routeAttempt=route_calls + 1)
        if self.live:
            check_live_route(self.configuration, fields)
        fields["requestDigest"] = _digest((self.record["profileDigest"], fields, binding, request))
        waiting = {"exchange": fields, "request": request, "binding": binding,
                   "protectionDigest": _digest(sorted(set(self.protected_values)))}
        check_packet_protection(waiting, self.protected_values)
        wire = {}
        if self.routes:
            request_bytes = _wire_size({"exchange": fields, "supervisedRequest": request})
            if request_bytes > WIRE_BYTES:
                raise RegistryError("BUDGET_EXCEEDED")
            wire["requestBytes"] = request_bytes
        attempts.append({**fields, "outcome": "WAITING", "measurement": "UNKNOWN", "reservedTokens": RESERVED_TOKENS,
                         "payloadBytes": payload_bytes, "sourceExcerptBytes": source_bytes, **wire})
        self.record["waiting"] = waiting
        save()
        raise ExchangeWaiting

    def consume(self, role, binding, save):
        self.authorize(role)
        offline_pending = self.routes and "waiting" in self.record
        attempt = check_offline_packet(self.configuration, self.record, session_id=self.session) if offline_pending else None
        check_response(self.record, self.response)
        waiting = self.record["waiting"]
        check_packet_protection(waiting, self.protected_values)
        if waiting["binding"] != binding or waiting["exchange"]["role"] != role:
            raise RegistryError("SUPERVISED_RESPONSE_MISMATCH")
        if self.routes:
            check_offline_response(self.configuration, self.response)
            if self.live:
                # A host lookup can outlast its approval. Stage its receipt away from the active ledger.
                observed = deepcopy(self.record)
                usage = self.relay_accept(observed)
                self.require_current(role)
                self.record.update(observed)
                attempt = self.record["attempts"][-1]
                self.usage = usage
            attempt.update(responseBytes=_wire_size(self.response), planBytes=_wire_size(self.response["plan"]))
        else:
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
