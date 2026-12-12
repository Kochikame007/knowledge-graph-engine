"""Verify the independently staged Windows Ollama launch without starting a process tree."""

import ctypes
from ctypes import wintypes
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import socket
import stat
import subprocess

from kge_v5.execution import ModelProviderError
from kge_v5.local_go import reader_explanation as reader
from kge_v5.providers.model_ollama import _remaining

from . import planning
from .advice_protocol import parse


_RUNNER_SHA = "3b4a96a42fcc48fa9f08bd3607660b509dc4b979ff5f644200a28289cdc7b385"
_MANIFEST = Path("manifests/registry.ollama.ai/library/llama3.2/latest")
_SCHEMA = "kge-agent-task-ollama-launch/1"


class _Listener4(ctypes.Structure):
    _fields_ = [(name, wintypes.DWORD) for name in ("state", "address", "port", "remote", "remote_port", "pid")]


class _Listener6(ctypes.Structure):
    _fields_ = [("address", ctypes.c_ubyte * 16)] + [("scope", wintypes.DWORD), ("port", wintypes.DWORD),
                ("remote", ctypes.c_ubyte * 16)] + [(name, wintypes.DWORD) for name in
                                                    ("remote_scope", "remote_port", "state", "pid")]


def _listeners(ports):
    # TCP_TABLE_OWNER_PID_LISTENER. Include IPv6 so a widened bind cannot hide behind IPv4.
    table = ctypes.windll.iphlpapi.GetExtendedTcpTable
    rows = []
    for family, record in ((socket.AF_INET, _Listener4), (socket.AF_INET6, _Listener6)):
        size = wintypes.DWORD()
        if table(None, ctypes.byref(size), False, family, 3, 0) != 122 or not 4 <= size.value <= 1024 * 1024:
            raise ModelProviderError("TASK_OLLAMA_PROCESS_PROBE_UNAVAILABLE")
        size.value = min(size.value + 4096, 1024 * 1024)
        buffer = ctypes.create_string_buffer(size.value)
        if table(buffer, ctypes.byref(size), False, family, 3, 0) != 0:
            raise ModelProviderError("TASK_OLLAMA_PROCESS_PROBE_UNAVAILABLE")
        count = wintypes.DWORD.from_buffer(buffer).value
        if 4 + count * ctypes.sizeof(record) > size.value:
            raise ModelProviderError("TASK_OLLAMA_PROCESS_PROBE_UNAVAILABLE")
        for item in (record * count).from_buffer(buffer, 4):
            port = socket.ntohs(item.port & 0xFFFF)
            if port in ports:
                addr = item.address.to_bytes(4, "little") if family == socket.AF_INET else bytes(item.address)
                rows.append((socket.inet_ntop(family, addr), port, item.pid))
    return rows


def _birth(pid):
    kernel = ctypes.windll.kernel32
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetProcessTimes.argtypes = (wintypes.HANDLE, *(ctypes.POINTER(wintypes.FILETIME),) * 4)
    kernel.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        raise ModelProviderError("TASK_OLLAMA_PROCESS_CHANGED")
    try:
        created, exited, system, user = (wintypes.FILETIME() for _ in range(4))
        if not kernel.GetProcessTimes(handle, *(ctypes.byref(value) for value in (created, exited, system, user))):
            raise ModelProviderError("TASK_OLLAMA_PROCESS_CHANGED")
        status = wintypes.DWORD()
        if not kernel.GetExitCodeProcess(handle, ctypes.byref(status)) or status.value != 259:
            raise ModelProviderError("TASK_OLLAMA_PROCESS_CHANGED")
        return created.dwHighDateTime, created.dwLowDateTime
    finally:
        kernel.CloseHandle(handle)


def _current(port, runner_port, pid, runner_pid):
    if os.name != "nt":
        raise ModelProviderError("TASK_OLLAMA_PROCESS_PROBE_UNAVAILABLE")
    accepted = [("127.0.0.1", port, pid), ("127.0.0.1", runner_port, runner_pid)]
    if sorted(_listeners({port, runner_port})) != sorted(accepted):
        raise ModelProviderError("TASK_OLLAMA_PROCESS_CHANGED")
    return _birth(pid), _birth(runner_pid)


def _argv(command):
    split = ctypes.windll.shell32.CommandLineToArgvW
    split.argtypes = (wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int))
    split.restype = ctypes.POINTER(wintypes.LPWSTR)
    count = ctypes.c_int()
    argv = split(command, ctypes.byref(count))
    if not argv:
        raise ModelProviderError("TASK_OLLAMA_PROCESS_DENIED")
    try:
        return list(argv[:count.value])
    finally:
        free = ctypes.windll.kernel32.LocalFree
        free.argtypes = (ctypes.c_void_p,)
        free.restype = ctypes.c_void_p
        free(argv)


def _probe(port, runner_port, pid, runner_pid, deadline):
    if os.name != "nt":
        raise ModelProviderError("TASK_OLLAMA_PROCESS_PROBE_UNAVAILABLE")
    system = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    script = ("$ErrorActionPreference='Stop';[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false);"
              f"$process = @(Get-CimInstance -ClassName Win32_Process -Filter 'ProcessId = {pid} OR "
              f"ProcessId = {runner_pid}' | Select-Object ProcessId,ParentProcessId,ExecutablePath,CommandLine,"
              "@{n='Created';e={$_.CreationDate.ToUniversalTime().Ticks.ToString()}});"
              f"$listen = @(Get-NetTCPConnection -State Listen | Where-Object LocalPort -In @({port},{runner_port}) | "
              "Select-Object LocalAddress,LocalPort,OwningProcess);"
              "@{process=$process;listen=$listen} | ConvertTo-Json -Compress -Depth 4")
    ps = system / "WindowsPowerShell/v1.0/powershell.exe"
    try:
        raw = subprocess.check_output([str(ps), "-NoProfile", "-NonInteractive", "-Command", script],
                                      stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                      creationflags=subprocess.CREATE_NO_WINDOW, timeout=min(10, _remaining(deadline)))
        result = json.loads(raw.decode("utf-8"))
        listeners = {(row["LocalAddress"], row["LocalPort"], row["OwningProcess"]) for row in result["listen"]}
        expected = {("127.0.0.1", port, pid), ("127.0.0.1", runner_port, runner_pid)}
        processes = {row["ProcessId"]: row for row in result["process"]}
        daemon, runner = processes[pid], processes[runner_pid]
        if (listeners != expected or len(result["listen"]) != 2 or len(result["process"]) != 2
                or runner["ParentProcessId"] != pid
                or any(not re.fullmatch(r"[0-9]{12,20}", row["Created"]) for row in (daemon, runner))):
            raise ValueError
        return daemon, runner
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError):
        raise ModelProviderError("TASK_OLLAMA_PROCESS_DENIED") from None


def _file_digest(path, deadline, size=None):
    path = planning.local_path(path)
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or size is not None and before.st_size != size:
        raise ModelProviderError("TASK_OLLAMA_FILE_PIN_MISMATCH")
    digest = sha256()
    with path.open("rb") as stream:
        if not os.path.samestat(before, os.fstat(stream.fileno())):
            raise ModelProviderError("TASK_OLLAMA_FILE_PIN_MISMATCH")
        while chunk := stream.read(1024 * 1024):
            _remaining(deadline)
            digest.update(chunk)
        after = os.fstat(stream.fileno())
    current = planning.local_path(path).lstat()
    if (not os.path.samestat(before, current) or current.st_size != before.st_size
            or current.st_mtime_ns != before.st_mtime_ns or after.st_mtime_ns != before.st_mtime_ns):
        raise ModelProviderError("TASK_OLLAMA_FILE_PIN_MISMATCH")
    return digest.hexdigest(), (current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns)


class Launch:
    def __init__(self, value, provider_pin, admission_sha):
        fields = {"schemaVersion", "admissionSha256", "port", "daemonPid", "runnerPort", "runnerPid",
                  "modelStore", "installedWrapper", "beforeLaunch"}
        if (value.keys() != fields or value["schemaVersion"] != _SCHEMA or value["admissionSha256"] != admission_sha
                or any(type(value[k]) is not int or not 1 <= value[k] <= hi
                       for k, hi in (("port", 65535), ("runnerPort", 65535), ("daemonPid", 2**32-1),
                                     ("runnerPid", 2**32-1)))
                or value["port"] == value["runnerPort"] or value["daemonPid"] == value["runnerPid"]
                or any(type(value[k]) is not str or not Path(value[k]).is_absolute()
                       for k in ("modelStore", "installedWrapper"))):
            raise ModelProviderError("TASK_OLLAMA_LAUNCH_DENIED")
        resources = value["beforeLaunch"]
        if (type(resources) is not dict or resources.keys() != {"ramFreeMiB", "vramFreeMiB"}
                or any(type(resources[key]) is not int or resources[key] < floor
                       for key, floor in (("ramFreeMiB", 1600), ("vramFreeMiB", 4500)))):
            raise ModelProviderError("TASK_OLLAMA_LAUNCH_HEADROOM")
        self.value, self.pin = value, provider_pin
        self.address = f'http://127.0.0.1:{value["port"]}'
        self.identity = None
        self.files = {}

    def _pin(self, path, digest, deadline, size=None):
        observed, identity = _file_digest(path, deadline, size)
        if observed != digest:
            raise ModelProviderError("TASK_OLLAMA_FILE_PIN_MISMATCH")
        self.files[path] = identity

    def verify(self, deadline):
        value = self.value
        identity = (value["port"], value["runnerPort"], value["daemonPid"], value["runnerPid"])
        current_processes = _current(*identity)
        if self.identity is not None:
            if current_processes != self.identity:
                raise ModelProviderError("TASK_OLLAMA_PROCESS_CHANGED")
            for path, expected in self.files.items():
                current = planning.local_path(path).lstat()
                if (current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns) != expected:
                    raise ModelProviderError("TASK_OLLAMA_FILE_PIN_MISMATCH")
            _remaining(deadline)
            return
        daemon, runner = _probe(*identity, deadline)
        if _current(*identity) != current_processes:
            raise ModelProviderError("TASK_OLLAMA_PROCESS_CHANGED")
        executable = Path(daemon["ExecutablePath"] or "")
        runner_path = executable.parent / "lib/ollama/llama-server.exe"
        if (not executable.is_absolute() or Path(runner["ExecutablePath"] or "") != runner_path
                or _argv(daemon["CommandLine"] or "")[1:] != ["serve"]):
            raise ModelProviderError("TASK_OLLAMA_PROCESS_DENIED")
        self._pin(executable, self.pin["executableSha256"], deadline)
        self._pin(runner_path, _RUNNER_SHA, deadline)
        root = Path(value["modelStore"])
        registry = self._manifest(root / _MANIFEST, reader.MODEL_DIGEST, deadline)
        wrapper = self._manifest(Path(value["installedWrapper"]), self.pin["installedWrapperSha256"], deadline)
        if (wrapper["config"] != registry["config"] or wrapper["layers"][:-1] != registry["layers"]
                or wrapper["layers"][-1]["digest"] != "sha256:" + reader.MODEL_DIGEST):
            raise ModelProviderError("TASK_OLLAMA_FILE_PIN_MISMATCH")
        weights = []
        for row in (registry["config"], *registry["layers"]):
            digest = row["digest"].removeprefix("sha256:")
            if not re.fullmatch(r"[0-9a-f]{64}", digest) or type(row["size"]) is not int or row["size"] < 1:
                raise ModelProviderError("TASK_OLLAMA_FILE_PIN_MISMATCH")
            path = root / "blobs" / f"sha256-{digest}"
            self._pin(path, digest, deadline, row["size"])
            if row["mediaType"] == "application/vnd.ollama.image.model":
                weights.append(path)
        args = _argv(runner["CommandLine"] or "")
        if (len(weights) != 1 or "--offline" not in args
                or not all(args.count(flag) == 1 and args.index(flag) + 1 < len(args)
                           and args[args.index(flag) + 1] == expected
                           for flag, expected in (("--model", str(weights[0])), ("--host", "127.0.0.1"),
                                                  ("--port", str(value["runnerPort"])), ("-c", "8192"), ("-np", "1")))):
            raise ModelProviderError("TASK_OLLAMA_RUNNER_DENIED")
        self.identity = current_processes
        self.verify(deadline)

    def _manifest(self, path, expected, deadline):
        raw = planning._read_file(planning.local_path(path), 16 * 1024, "TASK_OLLAMA_FILE_PIN_MISMATCH")
        if sha256(raw).hexdigest() != expected:
            raise ModelProviderError("TASK_OLLAMA_FILE_PIN_MISMATCH")
        self._pin(path, expected, deadline, len(raw))
        return parse(raw, error="TASK_OLLAMA_FILE_PIN_MISMATCH")
