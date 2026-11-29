"""Subscription-authenticated Codex CLI transport, currently limited to diagnostics."""

import json
import os
from pathlib import Path
import re
import signal
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic

from kge_v5.acquisition.adaptive import AdaptiveReply
from kge_v5.agents import RoleAdapter
from kge_v5.execution import ModelProviderError, diagnostic_request
from kge_v5.sources.registry import _digest
from kge_v5.semantic import valid_name


_ENVIRONMENT = frozenset({
    "APPDATA", "CODEX_HOME", "HOME", "HOMEDRIVE", "HOMEPATH", "LANG", "LOCALAPPDATA", "LOGNAME",
    "PATH", "PATHEXT", "SYSTEMDRIVE", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR", "USER", "USERNAME",
    "USERPROFILE", "WINDIR", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_RUNTIME_DIR",
})
_DISABLED = ("shell_tool", "unified_exec", "plugins", "apps", "hooks", "browser_use", "computer_use",
             "multi_agent", "multi_agent_v2", "skill_search")
_MAX_CAPTURE = 1024 * 1024


def _exec_arguments(executable, model, schema, response):
    command = [executable, "exec", "--ignore-user-config", "--ephemeral", "--skip-git-repo-check",
               "--sandbox", "read-only", "-m", model, "-c", 'forced_login_method="chatgpt"',
               "-c", 'approval_policy="never"', "-c", 'web_search="disabled"']
    for feature in _DISABLED:
        command.extend(("--disable", feature))
    return [*command, "--json", "--output-schema", str(schema), "-o", str(response), "-"]


def _json(data):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError
        return result

    def reject_constant(_literal):
        raise ValueError

    try:
        value = json.loads(data, object_pairs_hook=unique, parse_constant=reject_constant)
    except (UnicodeError, ValueError, RecursionError):
        raise ModelProviderError("MODEL_RESPONSE_INVALID") from None
    if not isinstance(value, dict):
        raise ModelProviderError("MODEL_RESPONSE_INVALID")
    return value


class _WindowsJob:
    def __init__(self):
        import ctypes
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        handle, flag = wintypes.HANDLE, wintypes.DWORD
        for function, arguments, result in (
            ("CreateJobObjectW", (wintypes.LPVOID, wintypes.LPCWSTR), handle),
            ("OpenProcess", (flag, wintypes.BOOL, flag), handle),
            ("AssignProcessToJobObject", (handle, handle), wintypes.BOOL),
            ("TerminateJobObject", (handle, wintypes.UINT), wintypes.BOOL),
            ("CloseHandle", (handle,), wintypes.BOOL),
        ):
            method = getattr(kernel, function)
            method.argtypes, method.restype = arguments, result
        self.kernel = kernel
        self.handle = kernel.CreateJobObjectW(None, None)
        if not self.handle:
            raise ModelProviderError("MODEL_PROCESS_ISOLATION_UNAVAILABLE")

    def attach(self, pid):
        process = self.kernel.OpenProcess(0x0100 | 0x0001, False, pid)  # SET_QUOTA | TERMINATE
        if not process:
            raise ModelProviderError("MODEL_PROCESS_ISOLATION_UNAVAILABLE")
        try:
            if not self.kernel.AssignProcessToJobObject(self.handle, process):
                raise ModelProviderError("MODEL_PROCESS_ISOLATION_UNAVAILABLE")
        finally:
            self.kernel.CloseHandle(process)

    def close(self):
        self.kernel.TerminateJobObject(self.handle, 1)
        self.kernel.CloseHandle(self.handle)


def _run(command, *, directory, environment, deadline, prompt=b""):
    """Contain the subprocess before giving it stdin and clean up its descendants."""
    with TemporaryDirectory(dir=directory, prefix="capture-") as capture:
        with (Path(capture) / "stdout").open("w+b") as stdout, (Path(capture) / "stderr").open("w+b") as stderr:
            job = _WindowsJob() if os.name == "nt" else None
            child = None
            attached = False
            try:
                if monotonic() >= deadline:
                    raise ModelProviderError("MODEL_TIMEOUT")
                options = ({"creationflags": subprocess.CREATE_NO_WINDOW} if job else {"start_new_session": True})
                child = subprocess.Popen(command, cwd=directory, env=environment, stdin=subprocess.PIPE,
                                         stdout=stdout, stderr=stderr, **options)
                if job:
                    job.attach(child.pid)
                    attached = True
                child.communicate(prompt, timeout=max(0, deadline - monotonic()))
            except subprocess.TimeoutExpired:
                raise ModelProviderError("MODEL_TIMEOUT") from None
            except OSError:
                raise ModelProviderError("MODEL_PROVIDER_UNAVAILABLE") from None
            finally:
                if job:
                    job.close()
                    if child and not attached:
                        child.kill()
                elif child:
                    try:
                        os.killpg(child.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                if child:
                    child.wait(timeout=5)
            output = []
            for stream in (stdout, stderr):
                stream.seek(0)
                data = stream.read(_MAX_CAPTURE + 1)
                if len(data) > _MAX_CAPTURE:
                    raise ModelProviderError("BUDGET_EXCEEDED")
                output.append(data)
            return child.returncode, *output


def _parse_response(events, final, expected, token_limit):
    rows = [_json(line) for line in events.splitlines() if line.strip()]
    if (len(rows) < 3 or rows[0].get("type") != "thread.started"
            or rows[1].get("type") != "turn.started" or rows[-1].get("type") != "turn.completed"):
        raise ModelProviderError("MODEL_RESPONSE_INVALID")
    messages = []
    for row in rows[2:-1]:
        event = row.get("type")
        if event not in ("item.started", "item.updated", "item.completed"):
            raise ModelProviderError("MODEL_RESPONSE_INVALID")
        item = row.get("item")
        if not isinstance(item, dict) or item.get("type") not in ("agent_message", "reasoning"):
            raise ModelProviderError("MODEL_TOOL_EVENT_DENIED")
        if event == "item.completed" and item["type"] == "agent_message":
            messages.append(item.get("text"))
    plan = _json(final)
    if (len(messages) != 1 or not isinstance(messages[0], str)
            or _json(messages[0]) != plan or plan != expected):
        raise ModelProviderError("MODEL_RESPONSE_INVALID")
    usage = rows[-1].get("usage")
    if usage is None:
        raise ModelProviderError("MODEL_USAGE_UNAVAILABLE")
    if not isinstance(usage, dict):
        raise ModelProviderError("INVALID_TRANSPORT_USAGE")
    counts = (usage.get("input_tokens"), usage.get("output_tokens"))
    if any(type(count) is not int or count < 0 for count in counts):
        raise ModelProviderError("INVALID_TRANSPORT_USAGE")
    total = sum(counts)
    if total >= token_limit:
        raise ModelProviderError("REPORTED_TOKEN_LIMIT", ("reportedTokens", str(total)))
    return AdaptiveReply(plan, total, *counts)


class CodexProvider:
    def __init__(self, settings, role):
        executable = settings.get("executable")
        path = Path(executable) if isinstance(executable, str) else None
        identity, version, destination, model = (settings.get(key) for key in ("identity", "version", "destination", "model"))
        timeout = settings.get("timeoutSeconds", 25)
        token_limit = settings.get("diagnosticTokenLimit", 24000)
        if (role not in {"generation", "verification"} or not path or not path.is_absolute()
                or path.name.lower() not in {"codex", "codex.exe"} or not path.is_file()
                or not all(valid_name(value) for value in (identity, version, model))
                or not isinstance(destination, str) or not destination.strip() or len(destination) > 256
                or type(timeout) is not int or not 1 <= timeout <= 60
                or type(token_limit) is not int or not 1 <= token_limit <= 64000
                or settings.keys() - {"type", "executable", "identity", "version", "destination", "model",
                                       "timeoutSeconds", "diagnosticTokenLimit"}):
            raise ModelProviderError("INVALID_HOST_CONFIG")
        self.executable, self.model = str(path.resolve()), model
        self.identity, self.destination = identity, destination
        self.timeout, self.token_limit, self.role = timeout, token_limit, role
        self.version = "codex-cli:" + _digest((self.executable, model, version, timeout, token_limit, role))

    def adapter(self):
        return RoleAdapter(self.identity, self.destination, self.invoke, self.version, adaptive_only=True,
                           diagnostics_only=True, run_until=self.invoke)

    def invoke(self, payload, deadline=None):
        if payload != diagnostic_request(self.role):
            raise ModelProviderError("MODEL_SOURCE_ISOLATION_UNVERIFIED")
        limit = monotonic() + self.timeout
        deadline = min(limit, deadline) if deadline is not None else limit
        environment = {name: value for name, value in os.environ.items() if name.upper() in _ENVIRONMENT}
        with TemporaryDirectory(prefix="kge-codex-") as name:
            directory = Path(name)
            auth, stdout, stderr = _run([self.executable, "login", "status"], directory=directory,
                                         environment=environment, deadline=deadline)
            if auth or not re.search(rb"logged in (?:with|using) chatgpt", stdout + stderr, re.I):
                raise ModelProviderError("CODEX_CHATGPT_AUTH_REQUIRED")
            expected = payload["planFields"]
            claim = "candidates" if self.role == "generation" else "witnesses"
            empty = {"type": "array", "items": {"type": "string"}}
            schema = {"type": "object", "required": list(expected), "additionalProperties": False,
                      "properties": {"requirementId": {"type": "string"}, "status": {"type": "string", "enum": ["DEFER"]},
                                     "actions": empty, claim: empty}}
            schema_path, response_path = directory / "schema.json", directory / "response.json"
            schema_path.write_text(json.dumps(schema), encoding="utf-8")
            command = _exec_arguments(self.executable, self.model, schema_path, response_path)
            rc, stdout, stderr = _run(command, directory=directory, environment=environment, deadline=deadline,
                                      prompt=json.dumps(payload, ensure_ascii=True).encode("ascii"))
            if rc:
                message = (stdout + stderr).lower()
                if any(marker in message for marker in (b"usage limit", b"usage_limit_reached", b"out of credits")):
                    raise ModelProviderError("CODEX_USAGE_LIMIT")
                raise ModelProviderError("MODEL_PROVIDER_FAILED")
            if not response_path.is_file():
                raise ModelProviderError("MODEL_RESPONSE_INVALID")
            with response_path.open("rb") as response:
                raw = response.read(_MAX_CAPTURE + 1)
            if len(raw) > _MAX_CAPTURE:
                raise ModelProviderError("BUDGET_EXCEEDED")
            return _parse_response(stdout, raw, expected, self.token_limit)
