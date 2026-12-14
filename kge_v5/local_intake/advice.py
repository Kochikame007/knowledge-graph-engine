"""Explicit local export and import for an independently reviewed synthetic case."""

from hashlib import sha256
import os
from pathlib import Path
import re
from secrets import token_hex
from tempfile import TemporaryDirectory

from kge_v5.local.source_identity import repository_identity
from kge_v5.local_go.bundle import _id
from kge_v5.sources.registry import RegistryError

from . import advice_protocol as wire, planning


ENROLLMENT_SCHEMA = "kge-plan-advice-enrollment/1"
MAX_ENROLLMENT_BYTES = 4096
MAX_SYNTHETIC_PATHS = 32
MAX_SYNTHETIC_FILE_BYTES = 16 * 1024
MAX_SYNTHETIC_TOTAL_BYTES = 128 * 1024
_SHA = re.compile(r"[0-9a-f]{64}")
_MANIFESTS = {"go": "go.mod", "java": "pom.xml"}


def _outside(path, root):
    if path.absolute().is_relative_to(root):
        raise RegistryError("ADVICE_ARTIFACT_WITHIN_SOURCE")


def _read(path, maximum, budget):
    return planning._read_file(planning.local_path(path), maximum, budget)


def _record(raw, error):
    record = wire.parse(raw, error=error)
    try:
        if raw != wire._encode(record):
            raise ValueError
    except (ValueError, RecursionError):
        raise RegistryError(error) from None
    return record


def _read_enrollment(path, expected_sha, root):
    _outside(path, root)
    if not _SHA.fullmatch(expected_sha):
        raise RegistryError("INVALID_ADVICE_ENROLLMENT")
    raw = _read(path, MAX_ENROLLMENT_BYTES, "ADVICE_ENROLLMENT_BUDGET_EXCEEDED")
    if sha256(raw).hexdigest() != expected_sha:
        raise RegistryError("ADVICE_ENROLLMENT_MISMATCH")
    record = wire.parse(raw, error="INVALID_ADVICE_ENROLLMENT")
    source = record.get("source")
    if (record.keys() != {"schemaVersion", "source", "planId", "objective"}
            or record["schemaVersion"] != ENROLLMENT_SCHEMA or record["objective"] not in wire.OBJECTIVES
            or type(source) is not dict or source.get("kind") != "git" or source.get("path") != str(root)
            or type(record["planId"]) is not str or not re.fullmatch(r"plan:[0-9a-f]{64}", record["planId"])):
        raise RegistryError("INVALID_ADVICE_ENROLLMENT")
    return record


def _read_plan(path, enrollment, root):
    _outside(path, root)
    plan = planning.read_plan(path, enrollment["planId"], root, status="ambiguous")
    if (plan["source"] != enrollment["source"] or plan.get("reason") != "MULTIPLE_LOCAL_ADAPTERS"
            or "adapter" not in plan or plan["adapter"] is not None):
        raise RegistryError("ADVICE_PLAN_NOT_ENROLLED")
    inventory = plan.get("inventory")
    if (type(inventory) is not list or not 1 <= len(inventory) <= MAX_SYNTHETIC_PATHS
            or any(type(item) is not dict or item.get("kind") != "blob" or item.get("mode") != "100644"
                   or type(item.get("bytes")) is not int or not 0 <= item["bytes"] <= MAX_SYNTHETIC_FILE_BYTES
                   for item in inventory)
            or sum(item["bytes"] for item in inventory) > MAX_SYNTHETIC_TOTAL_BYTES):
        raise RegistryError("ADVICE_SYNTHETIC_ENVELOPE_EXCEEDED")
    return plan


def _preflight(root, plan):
    """Host-owned reads derive every offer regardless of the advice outcome."""
    checkout = planning.local_path(root)
    current = planning.discover(checkout, plan["objective"], expected=plan)
    if current.plan != plan or current.pinned is None:
        raise RegistryError("ADVICE_STALE_PLAN")
    offers = {}
    failures = []
    inventory = {entry["path"]: entry for entry in current.plan["inventory"]}
    for lane, manifest in _MANIFESTS.items():
        entry = inventory[manifest]
        limits = dict(current.plan["limits"])
        adapter, reason = planning.qualify_git_lane(checkout, lane, (entry["objectId"].encode(), entry["bytes"]),
                                                     limits)
        if reason:
            failures.extend((lane, reason))
        else:
            offers[lane] = {"adapter": adapter, "limits": limits, "manifest": entry,
                            "sourceCount": current.plan["discovery"]["eligibleSourcePaths"][lane]}
    if failures:
        raise RegistryError("ADVICE_OFFERS_INCOMPLETE", tuple(failures))
    planning.check_checkout(checkout, current.pinned[1], current.plan["inventory"])
    if repository_identity(checkout) != current.repository:
        raise RegistryError("ADVICE_STALE_PLAN")
    return offers


def _publish(output, files):
    if os.path.lexists(output):
        raise RegistryError("OUTPUT_NOT_EMPTY")
    with TemporaryDirectory(prefix=".kge-plan-advice-", dir=output.parent) as staging:
        ready = Path(staging) / "result"
        ready.mkdir(mode=0o700)
        for name, raw in files.items():
            (ready / name).write_bytes(raw)
        try:
            ready.rename(output)
        except OSError:
            if os.path.lexists(output):
                raise RegistryError("OUTPUT_NOT_EMPTY") from None
            raise


def export(args):
    root = args.input.absolute()
    _outside(args.output, root)
    output = planning.local_path(args.output, fresh=True)
    if os.path.lexists(output):
        raise RegistryError("OUTPUT_NOT_EMPTY")
    enrollment = _read_enrollment(args.enrollment, args.enrollment_sha256, root)
    plan = _read_plan(args.plan, enrollment, root)
    offers = _preflight(root, plan)
    request = wire.build_request("request:" + token_hex(16), enrollment["objective"], offers)
    binding = {"schemaVersion": wire.BINDING_SCHEMA, "packetDirectory": str(output),
               "enrollmentSha256": args.enrollment_sha256, "source": plan["source"], "planId": plan["planId"],
               "objective": enrollment["objective"], "requestId": request["requestId"],
               "requestDigest": request["requestDigest"], "offers": offers}
    binding["bindingId"] = _id("advice-binding", binding)
    raw_binding = wire._encode(binding)
    if len(raw_binding) > wire.MAX_BINDING_BYTES:
        raise RegistryError("ADVICE_BINDING_BUDGET_EXCEEDED")
    _publish(output, {"request.json": wire._encode(request), "binding.json": raw_binding})
    return {"status": "exported", "requestId": request["requestId"], "requestDigest": request["requestDigest"],
            "bindingId": binding["bindingId"], "artifacts": {"relayPacket": "request.json",
                                                             "privateBinding": "binding.json"}}


def _bound_request(packet, binding_id, root, enrollment_sha):
    binding = _record(_read(packet / "binding.json", wire.MAX_BINDING_BYTES, "ADVICE_BINDING_BUDGET_EXCEEDED"),
                      "INVALID_ADVICE_BINDING")
    try:
        if (binding["schemaVersion"] != wire.BINDING_SCHEMA or binding["packetDirectory"] != str(packet)
                or binding["source"]["path"] != str(root) or binding["enrollmentSha256"] != enrollment_sha
                or binding["bindingId"] != binding_id
                or _id("advice-binding", {key: value for key, value in binding.items() if key != "bindingId"}) != binding_id
                or binding["offers"].keys() != _MANIFESTS.keys()):
            raise ValueError
        request = wire.build_request(binding["requestId"], binding["objective"], binding["offers"])
        if request["requestDigest"] != binding["requestDigest"]:
            raise ValueError
    except (KeyError, TypeError, ValueError, AttributeError):
        raise RegistryError("INVALID_ADVICE_BINDING") from None
    raw = _read(packet / "request.json", wire.MAX_REQUEST_BYTES, "ADVICE_REQUEST_BUDGET_EXCEEDED")
    if raw != wire._encode(request):
        raise RegistryError("ADVICE_REQUEST_MISMATCH")
    return binding, request


def import_reply(args):
    root = args.input.absolute()
    for path in (args.packet, args.enrollment, args.plan, args.reply):
        if path is not None:
            _outside(path, root)
    packet = planning.local_path(args.packet)
    binding, request = _bound_request(packet, args.binding_id, root, args.enrollment_sha256)
    output = packet / "reply"
    if os.path.lexists(output):
        raise RegistryError("ADVICE_REPLY_ALREADY_RECORDED")
    raw, advice = None, None
    validation, reason = "unavailable", "ADVICE_REPLY_MISSING"
    detail = []
    if args.reply is not None:
        try:
            raw = _read(args.reply, wire.MAX_REPLY_BYTES, "ADVICE_REPLY_BUDGET_EXCEEDED")
            if args.unobservable:
                reason = "ADVICE_REPLY_UNOBSERVABLE"
            else:
                pending = wire.validate_reply(raw, request)
                enrollment = _read_enrollment(args.enrollment, args.enrollment_sha256, root)
                plan = _read_plan(args.plan, enrollment, root)
                if (enrollment["objective"] != binding["objective"] or plan["source"] != binding["source"]
                        or plan["planId"] != binding["planId"]):
                    raise RegistryError("ADVICE_STALE_PLAN")
                try:
                    offers = _preflight(root, plan)
                except RegistryError as error:
                    raise RegistryError("ADVICE_STALE_PLAN", (error.code, *error.fields)) from None
                if offers != binding["offers"]:
                    raise RegistryError("ADVICE_STALE_PLAN")
                validation, reason, advice = "validated", "ADVISORY_ONLY", pending
        except RegistryError as error:
            validation = "unavailable" if error.code == "SOURCE_NOT_FOUND" and raw is None else "rejected"
            reason = error.code
            detail = list(error.fields)
    else:
        if args.unobservable:
            reason = "ADVICE_REPLY_UNOBSERVABLE"
    result = {"schemaVersion": wire.RESULT_SCHEMA, "validation": validation, "reason": reason, "detail": detail,
              "requestId": request["requestId"], "requestDigest": request["requestDigest"],
              "planId": binding["planId"], "authority": "advisory_only", "advice": advice,
              "rawReplySha256": sha256(raw).hexdigest() if raw is not None else None,
              "deterministicClarification": {"question": wire.QUESTIONS[0],
                                             "families": [item["family"] for item in request["options"]]}}
    files = {"result.json": wire._encode(result)}
    if raw is not None:
        files["raw-reply.bin"] = raw
    _publish(output, files)
    return result
