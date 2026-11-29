"""Host-side approvals and transcript evidence for the supervised relay candidate."""

from copy import deepcopy
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import re
from time import time
from typing import Callable

from kge_v5.providers.fixture_qualification import ROLES, ReportedUsage
from kge_v5.providers.supervised_exchange import (
    WIRE_BYTES, check_live_route, check_offline_packet, profile_digest,
)
from kge_v5.sources.evidence import reject_sensitive_intake
from kge_v5.sources.registry import RegistryError, _authorize, _digest


@dataclass(frozen=True)
class RelayAuthority:
    """Trusted host callbacks. They read grants and observed receipts and never send a turn."""

    engine_commit: str
    production_digest: str
    approval_for: Callable
    reply_for: Callable


def check_approval(authority, session, ready, actor, policy, protected_values):
    if not isinstance(authority, RelayAuthority):
        raise RegistryError("SUPERVISED_APPROVAL_REQUIRED")
    approval = deepcopy(authority.approval_for(session["id"]))
    if not isinstance(approval, dict):
        raise RegistryError("SUPERVISED_APPROVAL_REQUIRED")
    profile = session["intake"]["supervisedExchange"]
    job, = ready["jobs"]
    expected = {"engineCommit": authority.engine_commit, "productionDigest": authority.production_digest,
                "sessionId": session["id"], "operator": actor, "profileDigest": profile_digest(profile),
                "planDigest": ready["planDigest"], "sourceApproval": job["approvalId"],
                "checkoutBinding": job["bindingDigest"], "model": "gpt-6.2-sol", "reasoning": "medium",
                "expiresAt": profile["expiresAt"], "windowKind": "utc"}
    extras = {"account", "workspace", "chatIds", "notBefore", "framing"}
    if (approval.keys() != expected.keys() | extras or any(approval[key] != value for key, value in expected.items())
            or not isinstance(approval["chatIds"], dict) or approval["chatIds"].keys() != set(ROLES)
            or any(not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", value)
                   for value in (*approval["chatIds"].values(), approval["account"], approval["workspace"]))
            or len(set(approval["chatIds"].values())) != len(ROLES)
            or type(approval["notBefore"]) is not int or type(approval["expiresAt"]) is not int
            or approval["expiresAt"] - approval["notBefore"] != 1800
            or not isinstance(approval["framing"], str) or len(approval["framing"]) > 1024
            or not re.fullmatch(r"[0-9a-f]{40}", authority.engine_commit)
            or not re.fullmatch(r"[0-9a-f]{64}", authority.production_digest)
            or ready["limits"] != {"timeout": 120, "maxFiles": 500}):
        raise RegistryError("SUPERVISED_APPROVAL_MISMATCH")
    reject_sensitive_intake(approval, protected_values)
    if time() >= approval["expiresAt"]:
        raise RegistryError("SUPERVISED_EXPIRED")
    digest = _digest(approval)
    _authorize(actor, policy, "supervise_live_run", (profile["enterpriseId"], session["id"], digest))
    if ready.get("supervisedApprovalDigest", digest) != digest:
        raise RegistryError("SUPERVISED_APPROVAL_MISMATCH")
    return approval, digest


def require_window(approval, *, packet=None):
    now = time()
    if now < approval["notBefore"]:
        raise RegistryError("SUPERVISED_NOT_YET_AUTHORIZED")
    if now >= min(approval["expiresAt"], packet["expiresAt"] if packet else approval["expiresAt"]):
        raise RegistryError("SUPERVISED_EXPIRED")


def canonical_reply(response):
    return json.dumps(response, sort_keys=True, ensure_ascii=True, allow_nan=False,
                      separators=(",", ":")).encode("ascii")


def outgoing_message(framing, waiting):
    prefix = framing.encode("utf-8") + b"\n" if framing else b""
    return prefix + canonical_reply({"exchange": waiting["exchange"], "supervisedRequest": waiting["request"]})


def relay_ledger(record, digest):
    ledger = record.get("relay")
    if (not isinstance(ledger, dict) or ledger.get("approvalDigest") != digest
            or not isinstance(ledger.get("claims"), dict) or not isinstance(ledger.get("replies"), dict)):
        raise RegistryError("ADAPTIVE_CHECKPOINT_STALE")
    for name, field in (("claims", "sendClaimDigest"), ("replies", "replyReceiptDigest")):
        entries = ledger[name]
        expected = {str(row["attempt"]): row[field] for row in record["attempts"] if field in row}
        if entries.keys() != expected.keys() or any(_digest(value) != expected[key] for key, value in entries.items()):
            raise RegistryError("ADAPTIVE_CHECKPOINT_STALE")
    if any(str(row["attempt"]) not in ledger["replies"] for row in record["attempts"][:-1]):
        raise RegistryError("ADAPTIVE_CHECKPOINT_STALE")
    return ledger


def _claim(profile, waiting, approval, digest):
    fields = waiting["exchange"]
    check_live_route(profile, fields)
    expected = outgoing_message(approval["framing"], waiting)
    if len(expected) > WIRE_BYTES:
        raise RegistryError("BUDGET_EXCEEDED")
    return {"sessionId": fields["sessionId"], "role": fields["role"], "scopeId": fields["scopeId"],
            "attempt": fields["attempt"], "requestDigest": fields["requestDigest"], "approvalDigest": digest,
            "chatId": approval["chatIds"][fields["role"]], "messageDigest": sha256(expected).hexdigest(),
            "messageBytes": len(expected)}


def claim_send(profile, record, approval, digest, *, chat_id, message):
    row = check_offline_packet(profile, record, session_id=approval["sessionId"])
    waiting = record["waiting"]
    require_window(approval, packet=waiting["exchange"])
    ledger = relay_ledger(record, digest)
    claim = _claim(profile, waiting, approval, digest)
    key = str(claim["attempt"])
    if key in ledger["claims"]:
        raise RegistryError("SUPERVISED_SEND_ALREADY_CLAIMED")
    if (chat_id != claim["chatId"] or type(message) is not bytes
            or len(message) != claim["messageBytes"] or sha256(message).hexdigest() != claim["messageDigest"]):
        raise RegistryError("SUPERVISED_SEND_MISMATCH")
    claim["claimedAt"] = int(time())
    require_window(approval, packet=waiting["exchange"])
    ledger["claims"][key] = claim
    row["sendClaimDigest"] = _digest(claim)
    return claim


def check_reply(authority, profile, record, approval, digest, response):
    check_offline_packet(profile, record, session_id=approval["sessionId"])
    waiting = record["waiting"]
    require_window(approval, packet=waiting["exchange"])
    ledger = relay_ledger(record, digest)
    expected = _claim(profile, waiting, approval, digest)
    key = str(expected["attempt"])
    claim = ledger["claims"].get(key)
    if not claim:
        raise RegistryError("SUPERVISED_SEND_CLAIM_REQUIRED")
    claimed_at = claim.get("claimedAt")
    if (claim != {**expected, "claimedAt": claimed_at} or type(claimed_at) is not int
            or not approval["notBefore"] <= claimed_at < waiting["exchange"]["expiresAt"]
            or key in ledger["replies"]):
        raise RegistryError("ADAPTIVE_CHECKPOINT_STALE")
    if response["plan"].get("requirementId") != waiting["request"]["requirement"]["requirementId"]:
        raise RegistryError("INVALID_INVESTIGATION_PLAN")
    observed = deepcopy(authority.reply_for(_digest(claim)))
    fields = {**claim, "responseDigest": sha256(canonical_reply(response)).hexdigest(),
              "account": approval["account"], "workspace": approval["workspace"], "model": approval["model"],
              "reasoning": approval["reasoning"], "projectless": True, "contextClean": True,
              "auditComplete": True, "toolCalls": 0}
    ids = ("outboundId", "replyId")
    times = ("sentAt", "replyAt")
    if (not isinstance(observed, dict) or observed.keys() - {"usage"} != fields.keys() | set(ids + times)
            or any(type(observed[name]) is not type(value) or observed[name] != value for name, value in fields.items())
            or any(not isinstance(observed[name], str) or not re.fullmatch(
                r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", observed[name]) for name in ids)
            or observed["outboundId"] == observed["replyId"]
            or any(type(observed[name]) is not int for name in times)
            or not claimed_at <= observed["sentAt"] <= observed["replyAt"] <= int(time())
            or observed["replyAt"] >= waiting["exchange"]["expiresAt"]
            or any(previous["chatId"] == observed["chatId"]
                   and any(observed[name] in (previous["outboundId"], previous["replyId"]) for name in ids)
                   for previous in ledger["replies"].values())):
        raise RegistryError("SUPERVISED_REPLY_UNVERIFIED")
    usage = observed.get("usage")
    if usage is not None:
        if not isinstance(usage, ReportedUsage):
            raise RegistryError("INVALID_TRANSPORT_USAGE")
        usage.checked()
    receipt = {**fields, **{name: observed[name] for name in ids + times},
               **({"usage": asdict(usage)} if usage else {})}
    reject_sensitive_intake(receipt)
    return key, receipt, usage
