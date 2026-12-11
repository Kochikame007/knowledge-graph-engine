"""Validate one bounded explanation over the reader's already verified facts."""

import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
from time import monotonic

from kge_v5.execution import ModelProviderError
from kge_v5.graph.compiler import canonical_json
from kge_v5.local_go.reader import identity
from kge_v5.providers.model_ollama import OllamaProvider, _digest_value, _json, _remaining
from kge_v5.sources.registry import RegistryError


MODEL = "llama3.2:latest"
MODEL_DIGEST = "a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72"
DAEMON = "0.40.21"
OPTIONS = {"temperature": 0, "seed": 41, "num_ctx": 8192, "num_predict": 384, "num_gpu": 999}
MAX_CHOICES = 24
MAX_SENTENCES = 2
MAX_SENTENCE_LENGTH = 320
MAX_PROMPT_TOKENS = 6000
MAX_WIRE_BYTES = 10_000
MAX_RESPONSE_BYTES = 16_384
_INSTRUCTION = (
    "Explain this verified static result in one or two short sentences. Choose useful claims and "
    "order them for the reader. For each claim, copy one offered sentence exactly with its claimId "
    "and complete supports in the given order. For a path, explain how adjacent calls connect. "
    "For callers, explain why the caller is included or the number of observed call sites. "
    "Return only JSON with the exact resultId and requestId. Use status explain and a sentences "
    "array of objects with claimId, sentence, and supports, or status abstain with sentences []."
)
_IDENT = r"[A-Za-z_][A-Za-z0-9_]*"
_LABEL = re.compile(rf"(?:{_IDENT}|\(\*?{_IDENT}\)\.{_IDENT})")


def _options(result, labels):
    if result["status"] != "supported" or result.get("coverage", {}).get("completeWithinScope") is not True:
        return {}, "scope_not_supported"
    paths = result.get("paths")
    if paths is not None and len(paths) != 1:
        return {}, "ambiguous_path"
    groups = [row["calls"] for row in result.get("callers", ())]
    rows = paths[0]["steps"] if paths is not None else [step for group in groups for step in group]
    if not 2 <= len(rows) <= MAX_CHOICES:
        return {}, "selection_size"
    if any(row["edge"]["type"] != "CALLS" for row in rows):
        return {}, "relation_not_supported"

    names = dict(labels or {})
    for node in (paths[0]["nodes"] if paths is not None else (row["caller"] for row in result["callers"])):
        names[node["id"]] = node.get("name")
    endpoints = {row["edge"][key] for row in rows for key in ("from", "to")}
    if any(not isinstance(names.get(key), str) or len(names[key]) > 64 or not _LABEL.fullmatch(names[key])
           for key in endpoints) or len({names[key] for key in endpoints}) != len(endpoints):
        return {}, "public_labels_unavailable"
    supports = {row["edge"]["id"]: f"s{index}" for index, row in enumerate(rows, 1)}
    claims = {}

    def add(statements, proof):
        claims[f"k{len(claims) + 1}"] = {"sentences": statements, "rows": tuple(proof),
                                        "supports": [supports[row["edge"]["id"]] for row in proof]}

    if paths is not None:
        for first, second in zip(rows, rows[1:]):
            left, right = first["edge"], second["edge"]
            if left["to"] != right["from"]:
                return {}, "disconnected_path"
            start, middle, end = (names[key] for key in (left["from"], left["to"], right["to"]))
            add([f"In this path, {start} calls {middle} and {middle} calls {end}.",
                 f"The path links {start} to {end} through two calls that meet at {middle}."], (first, second))
    else:
        for group in groups:
            edge = group[0]["edge"]
            caller, target = names[edge["from"]], names[edge["to"]]
            scope = "this file's caller list" if "file" in result["query"] else "the caller list"
            sites = "one recorded call site" if len(group) == 1 else f"{len(group)} distinct recorded call sites"
            add([f"{caller} appears in {scope} because it calls {target}.",
                 f"The scoped graph records {sites} from {caller} to {target}."], group)
    return claims, None


def _envelope(result, claims):
    result_id = identity(result)
    offered = [{"claimId": key, "sentences": value["sentences"], "supports": value["supports"]}
               for key, value in claims.items()]
    packet = {"resultId": result_id, "mode": result["query"]["mode"], "claims": offered}
    packet["requestId"] = "request:" + sha256(canonical_json(
        [packet, secrets.token_hex(16), MODEL_DIGEST, DAEMON, OPTIONS, _INSTRUCTION]).encode()).hexdigest()
    support_ids = list(dict.fromkeys(handle for claim in offered for handle in claim["supports"]))
    sentence = {"claimId": {"enum": list(claims)}, "sentence": {"type": "string", "maxLength": MAX_SENTENCE_LENGTH},
                "supports": {"type": "array", "minItems": 1, "maxItems": MAX_CHOICES,
                             "items": {"enum": support_ids}}}
    fields = {"resultId": {"const": result_id}, "requestId": {"const": packet["requestId"]},
              "status": {"enum": ["explain", "abstain"]},
              "sentences": {"type": "array", "maxItems": MAX_SENTENCES, "items":
                            {"type": "object", "properties": sentence, "required": list(sentence),
                             "additionalProperties": False}}}
    schema = {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}
    prompt = ("<|begin_of_text|><|start_header_id|>system<|end_header_id|>\n\n"
              + _INSTRUCTION + "<|eot_id|><|start_header_id|>user<|end_header_id|>\n\n"
              + canonical_json(packet) + "<|eot_id|><|start_header_id|>assistant<|end_header_id|>\n\n")
    # The pinned Llama byte-level BPE merges input bytes. Special markers
    # cannot increase that count. Allow two additional automatic tokens.
    bound = len(prompt.encode("ascii")) + 2
    envelope = {"model": MODEL, "prompt": prompt, "format": schema, "stream": False,
                "raw": True, "truncate": False, "shift": False, "options": dict(OPTIONS)}
    wire = json.dumps(envelope, ensure_ascii=True, allow_nan=False).encode("ascii")
    if bound > MAX_PROMPT_TOKENS or len(wire) > MAX_WIRE_BYTES:
        raise ModelProviderError("READER_EXPLANATION_BUDGET")
    return envelope, packet["requestId"], bound, wire


def _free_ram():
    if os.name != "nt":
        raise ModelProviderError("READER_HEADROOM_UNAVAILABLE")
    state = (ctypes.c_ulonglong * 8)()
    state[0] = ctypes.sizeof(state)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(state)):
        raise ModelProviderError("READER_HEADROOM_UNAVAILABLE")
    return state[2] // (1024 * 1024)


def _headroom(deadline):
    ram = _free_ram()
    candidates = (
        Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/nvidia-smi.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "NVIDIA Corporation/NVSMI/nvidia-smi.exe",
    )
    program = next((path for path in candidates if path.is_absolute() and path.is_file()), None)
    if program is None:
        raise ModelProviderError("READER_HEADROOM_UNAVAILABLE")
    try:
        # The original qualified profile uses one NVIDIA GPU.
        sample = subprocess.check_output([str(program), "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                                         timeout=min(5, _remaining(deadline)), stderr=subprocess.DEVNULL)
        vram = int(sample.strip())
    except (OSError, ValueError, subprocess.SubprocessError):
        raise ModelProviderError("READER_HEADROOM_UNAVAILABLE") from None
    return {"ramFreeMiB": ram, "vramFreeMiB": vram}


def _authorize_write():
    if _free_ram() < 600:
        raise ModelProviderError("READER_HEADROOM_LIMIT")


def _provider(url):
    return OllamaProvider({"url": url, "allowLoopbackHttp": True, "localOnly": True,
                           "model": MODEL, "modelDigest": MODEL_DIGEST, "contextTokens": OPTIONS["num_ctx"],
                           "timeoutSeconds": 120, "identity": "kge-verified-reader", "version": "1.0",
                           "destination": "ollama-local:verified-reader"})


def _admit(provider, deadline, outcome):
    resources = _headroom(deadline)
    outcome["resourcesBefore"] = resources
    if resources["ramFreeMiB"] < 1600 or resources["vramFreeMiB"] < 4500:
        raise ModelProviderError("READER_HEADROOM_LIMIT")
    cloud = provider._request("/api/status", deadline).get("cloud")
    if (provider._request("/api/version", deadline).get("version") != DAEMON
            or not isinstance(cloud, dict) or cloud.get("disabled") is not True):
        raise ModelProviderError("READER_DEPLOYMENT_MISMATCH")
    provider._admit_model(deadline)


def _check_loaded(provider, deadline, outcome):
    loaded = provider._request("/api/ps", deadline).get("models")
    if not isinstance(loaded, list) or len(loaded) != 1 or not isinstance(loaded[0], dict):
        raise ModelProviderError("READER_DEPLOYMENT_MISMATCH")
    item = loaded[0]
    size, vram = item.get("size"), item.get("size_vram")
    if (item.get("model", item.get("name")) != MODEL or _digest_value(item.get("digest")) != MODEL_DIGEST
            or item.get("context_length") != OPTIONS["num_ctx"] or item.get("remote_model")
            or item.get("remote_host") or type(size) is not int or type(vram) is not int or size < 1
            or 5 * vram < 4 * size):
        raise ModelProviderError("READER_DEPLOYMENT_MISMATCH")
    outcome["loaded"] = {"contextTokens": item["context_length"], "digest": MODEL_DIGEST,
                         "bytes": size, "vramBytes": vram}


def _validate(raw, result_id, request_id, claims):
    reply = _json(raw)
    if (set(reply) != {"resultId", "requestId", "status", "sentences"}
            or reply["resultId"] != result_id or reply["requestId"] != request_id):
        raise ModelProviderError("READER_EXPLANATION_MISMATCH")
    sentences = reply["sentences"]
    if reply["status"] == "abstain" and sentences == []:
        return []
    if reply["status"] != "explain" or not isinstance(sentences, list) or not 1 <= len(sentences) <= MAX_SENTENCES:
        raise ModelProviderError("READER_EXPLANATION_UNSUPPORTED")
    validated, seen = [], set()
    for item in sentences:
        if (not isinstance(item, dict) or set(item) != {"claimId", "sentence", "supports"}
                or not isinstance(item["claimId"], str) or item["claimId"] in seen):
            raise ModelProviderError("READER_EXPLANATION_UNSUPPORTED")
        key = item["claimId"]
        claim = claims.get(key)
        if claim is None or item["sentence"] not in claim["sentences"] or item["supports"] != claim["supports"]:
            raise ModelProviderError("READER_EXPLANATION_UNSUPPORTED")
        seen.add(key)
        validated.append({**item, "rows": claim["rows"]})
    return validated


def explain(result, url, output, *, retain=False, public_labels=False, labels=None):
    result_id = identity(result)
    outcome = {"resultId": result_id, "status": "withheld", "providerRequestAttempted": False}
    if not public_labels:
        return {**outcome, "reason": "public_labels_not_authorized"}, None
    claims, reason = _options(result, labels)
    if reason is not None:
        return {**outcome, "reason": reason}, None
    dispatched = False
    try:
        provider = _provider(url)
        envelope, request_id, bound, wire = _envelope(result, claims)
        outcome.update(requestId=request_id, requestSha256=sha256(wire).hexdigest(), promptTokenUpperBound=bound,
                       ollamaVersion=DAEMON, model=MODEL, modelDigest=MODEL_DIGEST)
        deadline = monotonic() + provider.timeout
        _admit(provider, deadline, outcome)
        if retain:
            (output / "model-request.json").write_bytes(wire)
        _authorize_write()
        _remaining(deadline)
        dispatched = True
        response = provider._request("/api/generate", deadline, envelope, live_response_limit=MAX_RESPONSE_BYTES,
                                     authorize=_authorize_write)
        raw = response.get("response")
        if isinstance(raw, str):
            content = raw.encode("utf-8", errors="surrogatepass")
            outcome["rawResponseSha256"] = sha256(content).hexdigest()
            if retain:
                (output / "raw-model.txt").write_bytes(content)
        usage = provider._live_usage(response)
        if usage is not None:
            outcome["usage"] = {"inputTokens": usage.input_tokens, "outputTokens": usage.output_tokens}
        if (response.get("done") is not True or response.get("done_reason") != "stop" or not isinstance(raw, str)
                or response.get("thinking") or response.get("tool_calls") or usage is None
                or not 1 <= usage.input_tokens <= bound or not 1 <= usage.output_tokens <= OPTIONS["num_predict"]):
            raise ModelProviderError("READER_REPLY_INVALID")
        _check_loaded(provider, deadline, outcome)
        try:
            validated = _validate(raw, result_id, request_id, claims)
        except ModelProviderError as error:
            return {**outcome, "reason": error.code, "providerRequestAttempted": True}, None
        if not validated:
            return {**outcome, "status": "abstained", "providerRequestAttempted": True}, None
        assertions = [{"claimId": item["claimId"], "sentence": item["sentence"],
                       "supports": [{"handle": handle, "edgeId": row["edge"]["id"], "citationId": row["citation"]["id"]}
                                    for handle, row in zip(item["supports"], item["rows"])]} for item in validated]
        return {**outcome, "status": "validated", "providerRequestAttempted": True,
                "sentences": assertions}, validated
    except (OSError, RegistryError) as error:
        if isinstance(error, ModelProviderError) and error.usage is not None:
            outcome["usage"] = {"inputTokens": error.usage.input_tokens, "outputTokens": error.usage.output_tokens}
        return {**outcome, "status": "unavailable", "providerRequestAttempted": dispatched,
                "reason": error.code if isinstance(error, RegistryError) else "READER_EVIDENCE_UNAVAILABLE"}, None
