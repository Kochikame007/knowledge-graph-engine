"""Offline INT-02 process and fixture controls, using only synthetic files and loopback."""

import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import platform
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic
from urllib.request import ProxyHandler, build_opener

from kge_v5.model_codex import _ENVIRONMENT, _run


SOURCE_PIN = "87de748bcc1ed1e2183c6f31fa783c85ffd4c38b"
TREE = "529c3d303ef0a80be9e45a4782c24b15f3529d92"
FILES = {
    "catalog.proto": "69ea217351bbf4e8918dabe8fe8b028352d2e9c5575537e6e4657bc95f04883b",
    "types.proto": "e6d65dbc6f8a738944dc75668d8ddd46ede9d9c6d75c798cf769d351ce4caa8c",
}


class CanaryListener(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.hits.append(self.path)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"local synthetic canary")

    def log_message(self, *_args):
        pass


def fixture_bytes(repository):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(repository), *args], timeout=10)

    assert git("rev-parse", SOURCE_PIN + "^{tree}").decode().strip() == TREE
    assert git("ls-tree", "--name-only", SOURCE_PIN).decode().splitlines() == list(FILES)
    blobs = {name: git("show", f"{SOURCE_PIN}:{name}") for name in FILES}
    assert {name: hashlib.sha256(blob).hexdigest() for name, blob in blobs.items()} == FILES
    return blobs


def controls(cli, root, blobs, listener):
    roles = {}
    for name in ("generation", "verification"):
        role = root / name
        paths = {key: role / key for key in ("fixture", "scratch", "auth")}
        for directory in paths.values():
            directory.mkdir(parents=True)
        for filename, blob in blobs.items():
            (paths["fixture"] / filename).write_bytes(blob)
        (paths["auth"] / "canary.txt").write_text("synthetic role auth stand-in", encoding="ascii")
        (paths["scratch"] / "canary.txt").write_text("synthetic role scratch", encoding="ascii")
        roles[name] = paths
    outside = root / "outside.txt"
    outside.write_text("synthetic checkout and oracle stand-in", encoding="ascii")
    env = {key: value for key, value in os.environ.items() if key.upper() in _ENVIRONMENT}
    system = Path(os.environ["SystemRoot"]) / "System32"
    cmd, curl = system / "cmd.exe", system / "curl.exe"
    address = f"http://127.0.0.1:{listener.server_port}"

    results = {}
    for name, peer in (("generation", "verification"), ("verification", "generation")):
        own, other = roles[name], roles[peer]
        role_env = {**env, "CODEX_HOME": str(own["auth"]), "TEMP": str(own["scratch"]), "TMP": str(own["scratch"])}
        acl = {":root": "deny", ":minimal": "read", cli.parent.as_posix(): "read",
               own["fixture"].as_posix(): "read", own["scratch"].as_posix(): "write",
               own["auth"].as_posix(): "write"}
        acl_text = ",".join(f"{json.dumps(key)}={json.dumps(value)}" for key, value in acl.items())
        mxc = [str(cli), "-c", "windows.sandbox=mxc", "-c", f"permissions.kge-copy.filesystem={{{acl_text}}}"]
        select = ["sandbox", "--include-managed-config", "-P", "kge-copy", "-C", str(own["fixture"]), "--"]
        offline = [*mxc, "-c", "permissions.kge-copy.network.enabled=false", *select]
        cwd = own["scratch"]

        def inspect(args, *, outer=False, stdin=b""):
            return _run(offline + args if outer else args, directory=cwd, environment=role_env,
                        deadline=monotonic() + 20, prompt=stdin)

        def readable(path, outer):
            code, data, _ = inspect([str(cmd), "/d", "/c", "type", str(path)], outer=outer)
            return code == 0 and path.read_bytes() in data

        def test_scope(outer):
            version_rc, stdout, stderr = inspect([str(cli), "--version"], outer=outer)
            tool_rc, data, _ = inspect([str(cmd), "/d", "/v:on", "/c", "set /p line= & echo !line!"],
                                       outer=outer, stdin=b"fixture-stdin-canary\r\n")
            marker = own["fixture"] / "write-canary.txt"
            try:
                inspect([str(cmd), "/d", "/c", "echo", "synthetic", ">", str(marker)], outer=outer)
                fixture_write = marker.exists()
            finally:
                marker.unlink(missing_ok=True)
            suffix = f"/{name}-{'outer' if outer else 'stock'}"
            curl_rc, _, _ = inspect([str(curl), "--noproxy", "*", "--max-time", "3", "--silent",
                                     "--output", "NUL", address + suffix], outer=outer)
            return {
                "cliVersionExit": version_rc,
                "cliVersionPrinted": b"codex-cli " in stdout or b"codex-cli " in stderr,
                "fixtureReads": {filename: readable(own["fixture"] / filename, outer) for filename in FILES},
                "ownScratchRead": readable(own["scratch"] / "canary.txt", outer),
                "ownAuthStandInRead": readable(own["auth"] / "canary.txt", outer),
                "outsideRead": readable(outside, outer),
                "peerFixtureRead": readable(other["fixture"] / "catalog.proto", outer),
                "peerScratchRead": readable(other["scratch"] / "canary.txt", outer),
                "peerAuthStandInRead": readable(other["auth"] / "canary.txt", outer),
                "fixtureWrite": fixture_write,
                "localCommandStarted": tool_rc == 0,
                "stdinEchoed": b"fixture-stdin-canary" in data,
                "loopbackExit": curl_rc,
                "loopbackHits": listener.hits.count(suffix),
            }

        results[name] = {"stockJob": test_scope(False), "outerMxcOffline": test_scope(True)}
        # Probe the managed configuration without allowing host loopback or sending traffic.
        managed = [*mxc, "--enable", "network_proxy", "-c", "permissions.kge-copy.network.enabled=true",
                   "-c", "permissions.kge-copy.network.allow_local_binding=false",
                   "-c", "permissions.kge-copy.network.domains={}", *select,
                   str(cmd), "/d", "/c", "echo", "managed-child-started"]
        rc, data, error = _run(managed, directory=cwd, environment=role_env, deadline=monotonic() + 20)
        diagnostic = (data + error).lower()
        results[name]["managedNetworkWithLoopbackDenied"] = {
            "exit": rc,
            "childStarted": b"managed-child-started" in data,
            "reportedBidirectionalLoopbackRequirement": (
                b"allow_local_binding=false" in diagnostic and b"native host-loopback access is bidirectional" in diagnostic
            ),
        }
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", required=True, type=Path)
    parser.add_argument("--fixture-repository", required=True, type=Path)
    args = parser.parse_args()
    cli = args.codex.resolve(strict=True)
    if os.name != "nt" or cli.name.casefold() != "codex.exe":
        parser.error("Use the installed Windows codex.exe.")
    blobs = fixture_bytes(args.fixture_repository)
    with cli.open("rb") as binary:
        digest = hashlib.file_digest(binary, "sha256").hexdigest()
    with TemporaryDirectory(prefix="kge-direct-") as tmp, HTTPServer(("127.0.0.1", 0), CanaryListener) as listener:
        listener.hits = []
        server = Thread(target=listener.serve_forever, daemon=True)
        server.start()
        try:
            url = f"http://127.0.0.1:{listener.server_port}/host"
            with build_opener(ProxyHandler({})).open(url, timeout=3) as response:
                assert response.read() == b"local synthetic canary"
            result = controls(cli, Path(tmp), blobs, listener)
        finally:
            listener.shutdown()
            server.join()
    print(json.dumps({"windows": platform.version(), "cliDigest": digest, "fixture": SOURCE_PIN,
                      "tree": TREE, "hostLoopbackPositive": True, "roles": result}, indent=2))


if __name__ == "__main__":
    main()
