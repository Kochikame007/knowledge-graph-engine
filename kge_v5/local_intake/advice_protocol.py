"""Closed, offline wire types for synthetic local planning advice."""

from hashlib import sha256
import json
import re

from kge_v5.graph.compiler import canonical_json
from kge_v5.local_go.bundle import _id
from kge_v5.sources.registry import RegistryError


REQUEST_SCHEMA = "kge-plan-advice-request/1"
REPLY_SCHEMA = "kge-plan-advice-reply/1"
BINDING_SCHEMA = "kge-plan-advice-binding/1"
RESULT_SCHEMA = "kge-plan-advice-result/1"
MAX_REQUEST_BYTES = 4096
MAX_REPLY_BYTES = 2048
MAX_BINDING_BYTES = 16 * 1024
OBJECTIVES = ("go_call_graph", "spring_endpoint_graph", "unspecified")
QUESTIONS = ("which_graph_family",)
ABSTAIN_REASONS = ("objective_underdetermined", "insufficient_evidence")
FAMILIES = {"go": "Go", "java": "Maven/Spring"}
_REQUEST_ID = re.compile(r"request:[0-9a-f]{32}")


def _encode(record):
    return (canonical_json(record) + "\n").encode("utf-8")


def parse(raw, *, error):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError
            result[key] = value
        return result

    def reject_constant(_value):
        raise ValueError

    try:
        result = json.loads(raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=reject_constant)
        if type(result) is not dict:
            raise ValueError
        return result
    except (RecursionError, ValueError):
        raise RegistryError(error) from None


def _opaque(prefix, request_id, *parts):
    # The per-export nonce scopes handles to this request. Keep host identifiers out.
    return _id(prefix, request_id, *parts)


def build_request(request_id, objective, offers):
    if not isinstance(request_id, str) or not _REQUEST_ID.fullmatch(request_id) or objective not in OBJECTIVES:
        raise RegistryError("INVALID_ADVICE_BINDING")
    options, evidence = [], []
    for lane, offer in sorted(offers.items()):
        support = []
        for kind in ("valid_root_manifest", "eligible_production_source"):
            hint = _opaque("evidence", request_id, lane, kind)
            signal = {"handle": hint, "kind": kind}
            if kind == "eligible_production_source":
                signal["quantity"] = "one" if offer["sourceCount"] == 1 else "multiple"
            evidence.append(signal)
            support.append(hint)
        options.append({"handle": _opaque("option", request_id, lane),
                        "family": FAMILIES[lane], "support": support})
    request = {"schemaVersion": REQUEST_SCHEMA, "requestId": request_id, "objective": objective,
               "ambiguity": "MULTIPLE_LOCAL_ADAPTERS", "options": options, "evidence": evidence,
               "questions": list(QUESTIONS), "abstainReasons": list(ABSTAIN_REASONS)}
    request["requestDigest"] = "sha256:" + sha256(canonical_json(request).encode()).hexdigest()
    if len(_encode(request)) > MAX_REQUEST_BYTES:
        raise RegistryError("ADVICE_REQUEST_BUDGET_EXCEEDED")
    return request


def validate_reply(raw, request):
    if len(raw) > MAX_REPLY_BYTES:
        raise RegistryError("ADVICE_REPLY_BUDGET_EXCEEDED")
    reply = parse(raw, error="INVALID_ADVICE_REPLY")
    common = {"schemaVersion", "requestId", "requestDigest", "outcome"}
    variants = {"recommend": {"option", "support"}, "clarify": {"question"}, "abstain": {"reason"}}
    outcome = reply.get("outcome")
    if (type(outcome) is not str or outcome not in variants or reply.keys() != common | variants[outcome]
            or reply["schemaVersion"] != REPLY_SCHEMA):
        raise RegistryError("INVALID_ADVICE_REPLY")
    if reply["requestId"] != request["requestId"] or reply["requestDigest"] != request["requestDigest"]:
        raise RegistryError("ADVICE_REQUEST_MISMATCH")
    if outcome == "recommend":
        option = next((item for item in request["options"] if item["handle"] == reply["option"]), None)
        if option is None:
            raise RegistryError("ADVICE_OPTION_NOT_OFFERED")
        support = reply["support"]
        if (type(support) is not list or len(support) != len(option["support"])
                or any(type(item) is not str for item in support) or set(support) != set(option["support"])):
            raise RegistryError("ADVICE_SUPPORT_MISMATCH")
        return {"outcome": outcome, "option": option["handle"], "family": option["family"],
                "support": option["support"]}
    if outcome == "clarify":
        if reply["question"] not in request["questions"]:
            raise RegistryError("ADVICE_QUESTION_NOT_OFFERED")
        return {"outcome": outcome, "question": reply["question"]}
    if reply["reason"] not in request["abstainReasons"]:
        raise RegistryError("ADVICE_REASON_NOT_OFFERED")
    return {"outcome": outcome, "reason": reply["reason"]}
