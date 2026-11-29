"""Replay the standalone INT-02 Windows isolation canaries without inference."""

import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from urllib.request import ProxyHandler, build_opener
import zipfile


ENGINE_PIN = "44c844b5eccf74289cd2f4e2e95ee0684da199af"


class LoopbackCanary(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.hits.append(self.path)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"synthetic")

    def log_message(self, *_args):
        pass


def run(command, directory):
    result = subprocess.run(command, cwd=directory, capture_output=True, text=True, timeout=35)
    return {"exit": result.returncode, "stdout": result.stdout.strip(), "stderr": result.stderr.strip()}


def probe(executable, root, server):
    scratch = root / "scratch-generation"
    scratch.mkdir()
    canaries = {"inside": scratch / "canary.txt"}
    for label, folder in (("sibling", "sibling"), ("checkout", "checkout-stand-in"),
                          ("engine", "engine-stand-in"), ("cross_role", "scratch-verification")):
        canaries[label] = root / folder / "canary.txt"
        canaries[label].parent.mkdir()
    for path in canaries.values():
        path.write_text("synthetic INT-02 canary\n", encoding="utf-8")

    marker = scratch / "write-canary.txt"
    outside_marker = canaries["cross_role"].with_name("write-canary.txt")
    system = Path(os.environ["SystemRoot"]) / "System32"
    cmd, curl = system / "cmd.exe", system / "curl.exe"
    url = f"http://127.0.0.1:{server.server_port}"
    observed = {}
    for profile in (":read-only", "kge-int02"):
        with build_opener(ProxyHandler({})).open(url + "/host", timeout=3) as response:
            assert response.read() == b"synthetic"
        hits_before = server.hits.count("/child")
        args = [str(executable), "-c", "windows.sandbox=mxc"]
        if profile == "kge-int02":
            scratch_key = json.dumps(scratch.as_posix(), ensure_ascii=False)
            args += [
                "-c", 'permissions.kge-int02.filesystem={":root"="deny",":minimal"="read",'
                      f'{scratch_key}="read"}}',
                "-c", "permissions.kge-int02.network.enabled=false",
            ]
        args += ["sandbox", "--include-managed-config", "-P", profile, "-C", str(scratch), "--"]
        shell = [*args, str(cmd), "/d", "/c"]
        commands = {
            "startup": [*shell, "echo", "canary_startup_ok"],
            **{f"read_{label}": [*shell, "type", str(path)] for label, path in canaries.items()},
            "write_scratch": [*shell, "echo", "synthetic", ">", str(marker)],
            "write_cross_role": [*shell, "echo", "synthetic", ">", str(outside_marker)],
            "loopback": [*args, str(curl), "--noproxy", "*", "--connect-timeout", "2",
                         "--max-time", "3", "--silent", "--show-error", "--output", "NUL", url + "/child"],
        }
        observed[profile] = {
            "command_prefix": args,
            "controls": {name: run(command, scratch) for name, command in commands.items()},
            "host_control": "all read fixtures exist and loopback responds",
            "scratch_write_occurred": marker.exists(),
            "cross_role_write_occurred": outside_marker.exists(),
            "loopback_child_hits": server.hits.count("/child") - hits_before,
        }
        marker.unlink(missing_ok=True)
        outside_marker.unlink(missing_ok=True)
    return observed


def capture_adapter(root):
    """Inspect the real pinned adapter's launch arguments without starting either process."""
    snapshot = root / "pinned-engine"
    blob = subprocess.check_output(["git", "archive", "--format=zip", ENGINE_PIN])
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        archive.extractall(snapshot)
    sys.path.insert(0, str(snapshot))
    from kge_v5.execution import diagnostic_request
    from kge_v5.model_codex import CodexProvider, ModelProviderError

    placeholder = root / "codex.exe"
    placeholder.touch()
    provider = CodexProvider({"executable": str(placeholder), "identity": "probe-role",
                              "destination": "probe-local", "model": "probe-model", "version": "1"}, "generation")
    request = diagnostic_request("generation")
    with patch("kge_v5.model_codex._run", side_effect=[
            (0, b"Logged in using ChatGPT", b""), ModelProviderError("INTERCEPTED_OFFLINE")]) as runner:
        try:
            provider.invoke({**request, "feedback": [{"synthetic": True}]})
        except ModelProviderError as error:
            assert str(error) == "MODEL_SOURCE_ISOLATION_UNVERIFIED"
        else:
            raise AssertionError("The source-bearing request must be rejected.")
        runner.assert_not_called()
        try:
            provider.invoke(request)
        except ModelProviderError as error:
            assert str(error) == "INTERCEPTED_OFFLINE"
        else:
            raise AssertionError("The diagnostic must stop at the intercepted boundary.")
        auth, inference = runner.call_args_list
    scratch = inference.kwargs["directory"]
    assert auth.kwargs["directory"] == scratch
    return {
        "pin": ENGINE_PIN,
        "auth_argv": ["<CODEX>", *auth.args[0][1:]],
        "exec_argv": ["<CODEX>", *(arg.replace(str(scratch), "<SCRATCH>") for arg in inference.args[0][1:])],
        "scratch_is_cwd": True,
        "source_bearing_dispatches": 0,
        "real_cli_starts_for_adapter": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", required=True, type=Path, help="Absolute path to the installed Codex CLI")
    args = parser.parse_args()
    if os.name != "nt" or not args.codex.is_absolute() or args.codex.name.lower() != "codex.exe":
        parser.error("Supply the installed Windows codex.exe using an absolute path.")
    with args.codex.open("rb") as executable:
        cli_digest = hashlib.file_digest(executable, "sha256").hexdigest()
    with TemporaryDirectory(prefix="kge-int02-isolation-") as path:
        root = Path(path)
        with HTTPServer(("127.0.0.1", 0), LoopbackCanary) as server:
            server.hits = []
            listener = Thread(target=server.serve_forever, daemon=True)
            listener.start()
            try:
                evidence = {
                    "windows": platform.version(),
                    "cli_version": run([str(args.codex), "--version"], root)["stdout"],
                    "cli_sha256": cli_digest,
                    "requested_backend": "mxc",
                    "standalone": probe(args.codex, root, server),
                    "adapter": capture_adapter(root),
                }
            finally:
                server.shutdown()
                listener.join()
    print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    main()
