"""Developer replay against a fresh extraction of the shipped Windows ZIP."""

from hashlib import sha256
from http.client import HTTPConnection
import importlib.util
import json
import os
from pathlib import Path
from queue import Queue
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlparse
from unittest.mock import patch
from zipfile import ZipFile


ROLES = ("operator", "native-reviewer", "knowledge-reviewer", "publisher", "reader")


def snapshot(directory):
    return {str(path.relative_to(directory)): sha256(path.read_bytes()).hexdigest()
            for path in directory.rglob("*") if path.is_file()}


def pairing_request(pairing, route, *, method="GET", cookie=None):
    url = urlparse(pairing["url"])
    connection = HTTPConnection("127.0.0.1", url.port, timeout=3)
    headers = {"Origin": f"http://127.0.0.1:{url.port}"}
    if cookie:
        headers["Cookie"] = cookie
    body = None
    if method == "POST":
        headers["Content-Type"] = "application/json"
        body = json.dumps({"code": pairing["pairCode"]})
    try:
        connection.request(method, url.path + route, body=body, headers=headers)
        response = connection.getresponse()
        return response.status, response.read(), response.getheader("Set-Cookie")
    finally:
        connection.close()


def check_pairing(read_pairing):
    def paired(pairing, role):
        status, page, _ = pairing_request(pairing, "")
        assert status == 200 and f'data-demo-role="{role}"'.encode() in page
        assert pairing_request(pairing, "/status")[0] == 401
        status, body, cookie = pairing_request(pairing, "/pair", method="POST")
        assert status == 200 and json.loads(body) == {"paired": True} and cookie
        return cookie.split(";", 1)[0]

    def assert_status(pairing, cookie, role):
        status, body, _ = pairing_request(pairing, "/status", cookie=cookie)
        assert status == 200 and json.loads(body)["role"] == role

    operator = read_pairing("operator")
    operator_cookie = paired(operator, "operator")
    reader = read_pairing("reader")
    reader_cookie = paired(reader, "reader")
    assert read_pairing("operator") == operator, "Lookup replaced the operator listener or code"
    assert_status(operator, operator_cookie, "operator")
    status, body, _ = pairing_request(operator, "/pair", method="POST")
    assert status == 403 and json.loads(body)["error"] == "PAIR_UNAVAILABLE"

    replacement = read_pairing("operator", "restart operator")
    assert replacement["url"] != operator["url"] and replacement["pairCode"] != operator["pairCode"]
    try:
        status, _, _ = pairing_request(operator, "/status", cookie=operator_cookie)
    except OSError:
        pass
    else:
        assert status == 404, "The old pairing route survived restart"
    assert_status(replacement, paired(replacement, "operator"), "operator")
    assert read_pairing("reader") == reader, "Restart replaced another role's listener or code"
    assert_status(reader, reader_cookie, "reader")
    return (replacement, reader)


def check_first_request(package):
    spec = importlib.util.spec_from_file_location("packaged_launch", package / "launch.py")
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    events = []

    class RoleProbe:
        children = {}
        pairing = {"operator": {"url": "fixture URL", "pairCode": "fixture code"}}

        def start(self, role):
            events.append(("start", role))

        def close(self):
            events.append(("close",))

    commands = iter(("operator", "quit"))

    def read_command(_prompt):
        command = next(commands)
        events.append(("input", command))
        return command

    original_import_path = sys.path[:]
    try:
        with (patch.object(launcher, "prerequisites"), patch.object(launcher, "_prepare", return_value=()),
              patch.object(launcher.tempfile, "mkdtemp", return_value=str(package)),
              patch.object(launcher, "RoleLaunchers", return_value=RoleProbe()),
              patch("builtins.input", side_effect=read_command), patch("builtins.print")):
            assert launcher.main() == 0
    finally:
        sys.path[:] = original_import_path
    assert events == [("input", "operator"), ("start", "operator"), ("input", "quit"), ("close",)]


def check_collection(package, root, config, revisions):
    sys.path.insert(0, str(package))
    try:
        from kge_v5.graph.publication import RevisionStore
        from kge_v5.graph.query import GraphQuery

        store = RevisionStore(root / "state" / "publication", config["enterpriseId"])
        grants = config["principals"]["reader"]["grants"]
        for revision in revisions:
            graph = store._graph(revision)
            binding, = [row for row in graph["bindings"].values() if row.get("kind") == "conditionalHttp"]
            caller = graph["assertions"][binding["assertionId"]]["from"]
            collection, = [node["id"] for node in graph["concepts"].values()
                           if node["kind"] == "APIOperation" and node["properties"].get("path") == "/volumes"]
            query = GraphQuery(graph, allowed=lambda kind, _: grants.get("query_" + kind) is True)
            assert not query.paths(caller, collection, include_conditional=True)["paths"]
    finally:
        sys.path.pop(0)


def replay(archive_path, edge):
    with TemporaryDirectory(prefix="p05-") as scratch_path:
        scratch = Path(scratch_path).resolve()
        package, runtime = scratch / "k", scratch / "r"
        package.mkdir()
        runtime.mkdir()
        with ZipFile(archive_path) as archive:
            archive.extractall(package)
        freshness = (package / "FRESHNESS.md").is_file()
        files = snapshot(package)
        manifest = json.loads((package / "BUILD.json").read_bytes())
        assert files == {**{row["path"].replace("/", os.sep): row["sha256"] for row in manifest["files"]},
                         "BUILD.json": files["BUILD.json"]}
        if edge is None:
            check_first_request(package)
        environment = {**os.environ, "TEMP": str(runtime), "TMP": str(runtime)}
        missing_git = subprocess.run([sys.executable, "-I", "-B", "launch.py"], cwd=package,
                                     env={**environment, "PATH": str(runtime)}, text=True, capture_output=True)
        assert missing_git.returncode == 2 and "Install Git for Windows" in missing_git.stderr
        assert not list(runtime.iterdir()), "Prerequisite failure created run state"
        fixture_path = package / "fixtures" / "frontend" / "catalog.service.ts"
        original = fixture_path.read_bytes()
        try:
            fixture_path.write_bytes(original + b"\n")
            changed = subprocess.run([sys.executable, "-I", "-B", "launch.py"], cwd=package, env=environment,
                                     text=True, capture_output=True)
            assert changed.returncode == 2 and "The packaged frontend fixture changed" in changed.stderr
            assert not list(runtime.iterdir()), "Modified fixture created run state"
        finally:
            fixture_path.write_bytes(original)

        powershell = shutil.which("pwsh") or shutil.which("powershell")
        edge_replay = Path(__file__).with_name("native_browser_smoke.cjs")
        launch = [powershell, "-NoLogo", "-NoProfile", "-File", "Start-Demo.ps1"]
        process = subprocess.Popen(launch, cwd=package, env=environment, stdout=subprocess.PIPE,
                                   stdin=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
        lines = Queue()

        def consume():
            for line in process.stdout:
                lines.put(line)
            lines.put(None)

        thread = Thread(target=consume, daemon=True)
        thread.start()

        def expect(pattern):
            diagnostic = None
            while (line := lines.get(timeout=25)) is not None:
                if match := re.search(pattern, line):
                    return match[1]
                if line.startswith(("Fixture setup failed", "The packaged", "Local setup failed", "Install ")):
                    diagnostic = line.strip()
            raise AssertionError(diagnostic or "Launcher closed before the expected local readiness marker")

        def ask(command):
            process.stdin.write(command + "\n")
            process.stdin.flush()

        def read_pairing(role, command=None):
            ask(command or role)
            return {"url": expect(rf"{role} URL: (http://127\.0\.0\.1:\d+/pilot/\S+)"),
                    "pairCode": expect(rf"{role} pairing code: ([A-Za-z0-9_-]{{12}})")}

        def check_teardown(pairings):
            ask("quit")
            assert process.wait(timeout=20) == 0
            for pair in pairings:
                connection = HTTPConnection("127.0.0.1", urlparse(pair["url"]).port, timeout=2)
                try:
                    connection.connect()
                except OSError:
                    pass
                else:
                    raise AssertionError("A demo-owned listener survived quit")
                finally:
                    connection.close()
            assert snapshot(package) == files

        try:
            root = Path(expect(r"Run state: (.+)")).resolve()
            assert root.parent == runtime and root.name.startswith("kge-demo-")
            expect(r"(Roles: operator, native-reviewer, knowledge-reviewer, publisher, reader)")
            assert not (root / "state" / "sessions").exists()
            assert not (root / "state" / "publication").exists()
            config = json.loads((root / "host.json").read_bytes())
            assert set(config["principals"]) == set(ROLES)
            assert len({row["tokenSha256"] for row in config["principals"].values()}) == len(ROLES)
            assert "models" not in config and "getabreakExactHttp" not in config
            for _, role in config["browserNativeWorkspace"]["roles"].items():
                assert "model_egress" not in config["principals"][role]["grants"]
            if edge is None:
                assert freshness and config["demoPairingRecovery"] is True
                expect(r"(Its pairing code starts on first request\.)")
                pairings = check_pairing(read_pairing)
                assert not (root / "state" / "sessions").exists()
                assert not (root / "state" / "publication").exists()
                check_teardown(pairings)
                return {"engineCommit": manifest["engineCommit"], "pairingOnly": "PASS",
                        "rolesRequested": 2, "listenersClosed": True, "extractionUnchanged": True}
            pairings = {role: read_pairing(role) for role in ROLES}
            assert len({row["url"] for row in pairings.values()}) == len(ROLES)
            assert len({row["pairCode"] for row in pairings.values()}) == len(ROLES)
            result = subprocess.run(["node", str(edge_replay), edge, str(root), "", "freshness" if freshness else "package"], cwd=package,
                                    input=json.dumps(pairings), capture_output=True, text=True,
                                    encoding="utf-8", timeout=180)
            assert result.returncode == 0, result.stderr
            record = json.loads(result.stdout)
            expected = (5, 3, 17, 3, 0) if freshness else (5, 1, 8, 3, 0)
            assert (record["roles"], record["creations"], record["actions"], record["citations"],
                    record["externalRequests"]) == expected
            assert record["readerWithoutCheckouts"]
            def rehash(citations, profile, prefix=""):
                repositories = {profile[key]["repositoryId"]: (prefix + side, key)
                                for side, key in (("frontend", "caller"), ("backend", "provider"))}
                for citation in citations:
                    repository, pin, locator, digest = citation.split(" • ")
                    side, key = repositories[repository]
                    assert pin == profile[key]["commit"]
                    if locator.endswith(" (whole file)"):
                        data = (root / side / locator.removesuffix(" (whole file)")).read_bytes()
                    else:
                        filename, span = locator.rsplit(":", 1)
                        first, last = map(int, span.split("–"))
                        data = "\n".join((root / side / filename).read_text(encoding="utf-8")
                                         .split("\n")[first - 1:last]).encode()
                    assert digest == "SHA-256 " + sha256(data).hexdigest()

            rehash(record["citationLocators"], config["syntheticDirectHttp"])
            publication = json.loads((root / "state" / "publication" / "active.json").read_bytes())
            if freshness:
                refreshed = record["refreshed"]
                rehash(refreshed["views"][0]["citations"], config["syntheticDirectHttp"])
                rehash(refreshed["views"][1]["citations"], config["browserFreshnessDemo"]["profile"], "refresh-")
                assert refreshed["readerWithoutCheckouts"] and refreshed["staleToCurrent"]
                assert (publication["publicationId"], publication["revision"]) == (
                    refreshed["latest"], refreshed["latestRevision"])
                check_collection(package, root, config, (refreshed["baselineRevision"], refreshed["latestRevision"]))
            else:
                assert (publication["publicationId"], publication["revision"]) == (
                    record["publicationId"], record["revision"])
            check_teardown(pairings.values())
            return {**record, "engineCommit": manifest["engineCommit"], "prerequisiteDenial": True,
                    "modifiedFixtureDenied": True,
                    "citationsRehashed": True,
                    "collectionWithheldInBoth": freshness,
                    "launcherProcessesClosed": True, "extractionUnchanged": True,
                    "packageEntries": len(files), "fixturePins": [config["syntheticDirectHttp"][key]["commit"]
                                                                for key in ("caller", "provider")]}
        finally:
            if process.poll() is None:
                try:
                    ask("quit")
                    process.wait(timeout=25)
                except (OSError, subprocess.TimeoutExpired):
                    process.terminate()
                    process.wait(timeout=10)
            process.stdout.close()
            try:
                process.stdin.close()
            except OSError:
                pass
            thread.join(timeout=5)


if __name__ == "__main__":
    edge = None if sys.argv[2] == "--pairing-only" else str(Path(sys.argv[2]).resolve())
    print(json.dumps(replay(Path(sys.argv[1]).resolve(), edge), ensure_ascii=True))
