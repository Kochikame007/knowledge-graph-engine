"""Exercise INT-02 with a synthetic JSONL stream and a mocked CLI boundary."""

from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from kge_v5.cli_host import LocalHost
from kge_v5.execution import diagnostic_request
from kge_v5.lifecycle import _guided_roles
from kge_v5.model_codex import CodexProvider, _parse_response
from kge_v5.registry import RegistryError


def wire(rows):
    return b"\n".join(json.dumps(row).encode("ascii") for row in rows)


def transcript(plan):
    return [
        {"type": "thread.started", "thread_id": "fixture-thread"},
        {"type": "turn.started"},
        {"type": "item.completed", "item": {"id": "reasoning-1", "type": "reasoning", "text": "fixture"}},
        {"type": "item.completed", "item": {"id": "message-1", "type": "agent_message", "text": json.dumps(plan)}},
        {"type": "turn.completed", "usage": {"input_tokens": 17, "cached_input_tokens": 6, "output_tokens": 4}},
    ]


def disposition(call):
    try:
        call()
    except RegistryError as error:
        return str(error)
    return "ACCEPTED"


def check_transcript():
    plan = diagnostic_request("generation")["planFields"]
    final = json.dumps(plan).encode("ascii")
    thread, start, reasoning, message, complete = transcript(plan)
    valid = wire([thread, start, reasoning, message, complete])
    invalid, denied = "MODEL_RESPONSE_INVALID", "MODEL_TOOL_EVENT_DENIED"
    cases = {
        "valid": (valid, "ACCEPTED"),
        "no starts": (wire([message, complete]), invalid),
        "message after completion": (wire([thread, start, reasoning, complete, message]), invalid),
        "duplicate thread": (wire([thread, thread, start, message, complete]), invalid),
        "duplicate turn start": (wire([thread, start, start, message, complete]), invalid),
        "duplicate completed message": (wire([thread, start, message, message, complete]), invalid),
        "duplicate completion": (wire([thread, start, message, complete, complete]), invalid),
        "reversed starts": (wire([start, thread, message, complete]), invalid),
        "no completion": (wire([thread, start, message]), invalid),
        "truncated completion": (valid[:-3], invalid),
        "post-completion reasoning": (wire([thread, start, message, complete, reasoning]), invalid),
        "unexpected tool": (wire([thread, start, {"type": "item.updated", "item": {"type": "web_search"}},
                                  message, complete]), denied),
        "malformed nonstandard JSON constant": (valid.replace(b'"cached_input_tokens": 6',
                                                               b'"cached_input_tokens": NaN'), invalid),
    }
    results = {
        name: {"expected": expected, "observed": disposition(lambda: _parse_response(stream, final, plan, 25))}
        for name, (stream, expected) in cases.items()
    }
    for name, expected, result_call in (
        ("missing usage", "MODEL_USAGE_UNAVAILABLE", lambda: _parse_response(
            wire([thread, start, message, {"type": "turn.completed"}]), final, plan, 25)),
        ("malformed usage", "INVALID_TRANSPORT_USAGE", lambda: _parse_response(
            wire([thread, start, message, {**complete, "usage": {"input_tokens": -1, "output_tokens": 4}}]),
            final, plan, 25)),
        ("usage reaches limit", "REPORTED_TOKEN_LIMIT", lambda: _parse_response(valid, final, plan, 21)),
        ("final plan mismatch", invalid, lambda: _parse_response(valid, b"{}", plan, 25)),
    ):
        results[name] = {"expected": expected, "observed": disposition(result_call)}
    return results


def check_host(root):
    binary = root / ("codex.exe" if os.name == "nt" else "codex")
    binary.touch()
    common = {"type": "codex-cli", "executable": str(binary), "model": "fixture-model", "version": "1"}
    generation = {**common, "identity": "fixture-planner", "destination": "codex:fixture-planner"}
    verification = {**common, "identity": "fixture-verifier", "destination": "codex:fixture-verifier"}
    token = "synthetic-credential-for-qa-only"
    credentials = {"tokenSha256": hashlib.sha256(token.encode()).hexdigest(),
                   "grants": {"diagnose_model": [["fixture"]]}}
    config = {"enterpriseId": "enterprise:qe", "workspace": str(root / "knowledge"),
              "stateDirectory": str(root / "state"), "principals": {"qe": credentials},
              "models": {"fixture": {"generation": generation, "verification": verification}}}
    turns = []

    def fake_cli(command, *, directory, environment, deadline, prompt=None):
        assert "KGE_ACCESS_TOKEN" not in environment
        if command[1:3] == ["login", "status"]:
            return 0, b"Logged in using ChatGPT", b""
        request = json.loads(prompt)
        plan = request["planFields"]
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_bytes())
        assert schema["required"] == list(plan) and set(schema["properties"]) == set(plan)
        assert schema["additionalProperties"] is False and "--ephemeral" in command
        Path(command[command.index("-o") + 1]).write_text(json.dumps(plan), encoding="utf-8")
        turns.append((directory, tuple(plan), request["role"]))
        return 0, wire(transcript(plan)), b""

    with patch.dict(os.environ, {"KGE_ACCESS_TOKEN": token}), patch("kge_v5.model_codex._run",
                                                                  side_effect=fake_cli) as cli:
        host = LocalHost(config, root / "knowledge")
        authorized = host.diagnose_model("fixture")
        assert authorized["sourceIncluded"] is False
        assert len(turns) == 2 and turns[0][0] != turns[1][0]
        assert turns[0][2] == "adaptive-planner" and "candidates" in turns[0][1]
        assert turns[1][2] == "adaptive-verifier" and "witnesses" in turns[1][1]
        for role in authorized["roles"].values():
            assert (role["promptTokens"], role["completionTokens"], role["reportedTokens"]) == (17, 4, 21)

        def diagnose_conflict(**change):
            conflicting = deepcopy(config)
            conflicting["models"]["fixture"]["verification"].update(change)
            return LocalHost(conflicting, root / "knowledge").diagnose_model("fixture")

        before = cli.call_count
        checks = {
            "same identity": disposition(lambda: diagnose_conflict(identity=generation["identity"])),
            "same destination": disposition(lambda: diagnose_conflict(destination=generation["destination"])),
            "ungranted profile": disposition(lambda: host.diagnose_model("ungranted")),
        }
        provider = CodexProvider(generation, "generation")
        bearing = {**diagnostic_request("generation"), "feedback": [{"text": "synthetic source sentinel"}]}
        checks["direct source-bearing request"] = disposition(lambda: provider.invoke(bearing))
        checks["wrong role request"] = disposition(lambda: provider.invoke(diagnostic_request("verification")))
        scope = SimpleNamespace(enterprise="enterprise:qe", repository_id="repo:fixture", commit="1" * 40)
        runtime = SimpleNamespace(adapter_factory=host.adapter_factory(), protected_values=())
        checks["guided source-bearing admission"] = disposition(lambda: _guided_roles(
            runtime, scope, {"mode": "adaptive", "profile": "fixture"}, "qe", lambda *_: True))
        assert checks["same identity"] == checks["same destination"] == "INDEPENDENT_VERIFICATION_REQUIRED"
        assert checks["ungranted profile"] == "ACCESS_DENIED"
        assert all(checks[name] == "MODEL_SOURCE_ISOLATION_UNVERIFIED" for name in (
            "direct source-bearing request", "wrong role request", "guided source-bearing admission"))
        assert cli.call_count == before

    return {"syntheticRoleTurns": len(turns), "negativeHostControls": checks, "negativeDispatches": 0,
            "syntheticRoleUsage": {"input": 17, "output": 4, "total": 21},
            "liveInferenceCalls": 0}


if __name__ == "__main__":
    rows = check_transcript()
    with TemporaryDirectory() as directory:
        host_checks = check_host(Path(directory))
    print(json.dumps({"transcript": rows, "host": host_checks}, indent=2))
    raise SystemExit(any(row["observed"] != row["expected"] for row in rows.values()))
