"""Prepare a disposable fabricated pair and launch the existing browser roles."""

from hashlib import sha256
import json
import os
from pathlib import Path
from queue import Empty, Queue
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from threading import Thread


PACKAGE = Path(__file__).resolve().parent
ENTERPRISE = "enterprise:local-demo"
OBJECTIVE = "Trace one volume lookup."
FIXTURES = (("frontend", "repo:catalog-ui", "catalog.service.ts",
             "f4e5773e95dd00e6251a05940461b4f6f79932bc804372b65427f187a129ca47",
             "adabda5db8cc7274284a78390fa0ae83a501a1e2"),
            ("backend", "repo:catalog-api", "VolumeController.java",
             "af3c95eaaa4f8c64108fb39d586d543b8d3502b269fceeb9a4ff74127dca137a",
             "99080f325a5281c716bb6888ad874420564d61e4"))
REFRESH_FIXTURES = (("frontend", "repo:catalog-ui", "catalog.service.ts",
                     "6f05b5a881ebab93db9ffbe23b5ac8ccb8425ebdd20c074621f29a15d4c5fe12",
                     "9abdf03accfbe297fdc5a14ab5763a026e177807"),
                    ("backend", "repo:catalog-api", "VolumeController.java",
                     "1f7a58a45d144500948ecb2b713cf9658b80b602afe62bdae82e3d1ad9038671",
                     "638562dd5ddd579069d8dd3ff6433fc467f43268"))
ROLES = ("operator", "native-reviewer", "knowledge-reviewer", "publisher", "reader")
WINDOWS_ENVIRONMENT = {"SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "PATH", "PATHEXT",
                       "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA", "APPDATA",
                       "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA"}


class DemoError(Exception):
    """A sanitized error suitable for the local setup terminal."""


def prerequisites(*, freshness=False):
    if os.name != "nt":
        raise DemoError("Use Windows to run the local demo.")
    if sys.version_info < (3, 11):
        raise DemoError("Install Python 3.11 or newer, then open a new PowerShell window.")
    git = shutil.which("git")
    if not git:
        raise DemoError("Install Git for Windows with Git available on PATH, then reopen PowerShell.")
    try:
        version = subprocess.check_output([git, "--version"], stderr=subprocess.DEVNULL, timeout=10)
    except (OSError, subprocess.SubprocessError):
        raise DemoError("Git could not start. Check the Git for Windows installation.") from None
    match = re.match(rb"git version (\d+)\.(\d+)", version)
    if not match or tuple(map(int, match.groups())) < (2, 29):
        raise DemoError("Use Git for Windows 2.29 or newer.")
    edge = shutil.which("msedge")
    roots = [os.environ.get(name) for name in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
    if not edge and not any((Path(root) / "Microsoft" / "Edge" / "Application" / "msedge.exe").is_file()
                            for root in roots if root):
        raise DemoError("Install Microsoft Edge, then run the launcher again.")
    if not (PACKAGE / "kge_v5" / "__main__.py").is_file():
        raise DemoError("Extract the entire demo ZIP into one folder before starting.")
    for side, _, filename, digest, _ in FIXTURES:
        _verified_fixture(side, filename, digest)
    if freshness:
        for side, _, filename, digest, _ in REFRESH_FIXTURES:
            _verified_fixture("refresh/" + side, filename, digest)
    return git


def _environment():
    return {name: value for name, value in os.environ.items() if name.upper() in WINDOWS_ENVIRONMENT}


def _verified_fixture(side, filename, digest):
    try:
        contents = (PACKAGE / "fixtures" / side / filename).read_bytes()
    except OSError:
        contents = b""
    if sha256(contents).hexdigest() != digest:
        raise DemoError(f"The packaged {side} fixture changed. Extract a fresh copy of the ZIP.")
    return contents


def _fixture(run, git, side, repository, filename, digest, expected_commit, *, baseline=None):
    from kge_v5.sources.source import _git_environment

    root = run / ("refresh-" + side if baseline else side)
    if baseline:
        shutil.copytree(baseline, root)
    else:
        root.mkdir()
    (root / filename).write_bytes(_verified_fixture("refresh/" + side if baseline else side, filename, digest))
    origin = f"https://fixture.invalid/catalog/{'caller' if side == 'frontend' else 'provider'}.git"
    environment = {**_git_environment(), "GIT_AUTHOR_NAME": "Fixture", "GIT_COMMITTER_NAME": "Fixture",
                   "GIT_AUTHOR_EMAIL": "fixture@example.invalid", "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
                   **dict.fromkeys(("GIT_AUTHOR_DATE", "GIT_COMMITTER_DATE"),
                                   "2025-01-02T00:00:00Z" if baseline else "2025-01-01T00:00:00Z")}

    def local_git(*args):
        try:
            return subprocess.check_output([git, "-C", str(root), *args], env=environment,
                                           stderr=subprocess.DEVNULL, timeout=15).decode("ascii").strip()
        except (OSError, subprocess.SubprocessError):
            raise DemoError(f"Could not prepare the fabricated {side} Git repository.") from None

    if not baseline:
        local_git("init", "--quiet", "--object-format=sha1", "--initial-branch=main", "--template=")
        local_git("config", "core.autocrlf", "false")
        local_git("config", "remote.origin.url", origin)
    local_git("add", "--", filename)
    local_git("-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "Fixture refresh" if baseline else "Fixture")
    commit = local_git("rev-parse", "HEAD")
    if commit != expected_commit:
        raise DemoError(f"The generated {side} commit did not match the approved fixture pin.")
    return ({"repositoryId": repository, "commit": commit,
             "tree": local_git("rev-parse", "HEAD^{tree}"), "origin": origin}, root)


def _prepare(run, git, *, freshness=False):
    from kge_v5.graph.conditional_http import literal_service_key
    from kge_v5.orchestration.direct_http_profile import SyntheticDirectHttp
    from kge_v5.sources.onboarding import SourceOnboarding
    from kge_v5.sources.registry import approve_registry, setup
    from kge_v5.sources.source import LocalBinding, propose_source_scope

    (caller, caller_root), (provider, provider_root) = (_fixture(run, git, *item) for item in FIXTURES)
    workspace, state = run / "workspace", run / "state"
    workspace.mkdir()
    service = literal_service_key("localhost", 8080)
    enrollment = {"version": 1, "caller": caller, "provider": provider,
                  "callerPath": FIXTURES[0][2], "objective": OBJECTIVE, "serviceKey": service,
                  "limits": {"maxFiles": 50, "timeout": 30}}
    profile = SyntheticDirectHttp.from_host(ENTERPRISE, enrollment)
    provisioning = {"fixture-preparer": {"propose_registry", "bind_local_source", "propose_source_scope"},
                    "fixture-source-reviewer": {"approve_registry", "approve_source_scope"}}

    def setup_policy(actor, operation, scope):
        enterprise = scope[0] if isinstance(scope, tuple) else scope
        return enterprise == ENTERPRISE and operation in provisioning.get(actor, ())

    preparer = {"actor": "fixture-preparer", "policy": setup_policy}
    reviewer = {"actor": "fixture-source-reviewer", "policy": setup_policy}
    proposal = setup(workspace, {"enterpriseId": ENTERPRISE,
                                "repositories": [{"id": row["repositoryId"], "name": name}
                                                 for row, name in ((caller, "Volume UI"), (provider, "Volume API"))],
                                "providerMappings": [{"serviceKey": service, "repositoryId": provider["repositoryId"]}]},
                     **preparer)
    registry = approve_registry(workspace, proposal, proposal["digest"], **reviewer)
    def approve_sources(directory, bindings):
        onboarding = SourceOnboarding(workspace, state / directory, ENTERPRISE)
        approvals = []
        for row, root in bindings:
            repository = row["repositoryId"]
            onboarding.bind(LocalBinding(repository, root, row["origin"]), **preparer)
            request = propose_source_scope(workspace, ENTERPRISE, repository, row["commit"], **preparer)
            approvals.append(onboarding.approve(request, request["digest"], **reviewer))
        return approvals

    approvals = approve_sources("source", ((caller, caller_root), (provider, provider_root)))

    pairs = [list(profile.caller), list(profile.provider)]
    grants = {
        "operator": {**dict.fromkeys(("guide_ingestion", "use_guided_session", "review_change",
                                     "read_publication_history", "include_registry_revision"), True),
                     "resume_source_onboarding": [[approval] for approval in approvals],
                     "read_local_source": pairs, "stage_change": pairs,
                     "qualify_guided_http": [[*pair, profile.digest] for pair in pairs]},
        "native-reviewer": dict.fromkeys(("review_native_http_selection", "approve_native_http_selection"), True),
        "knowledge-reviewer": dict.fromkeys(("review_change", "approve_change", "read_publication_history"), True),
        "publisher": {"publish_change": True, "publish_source_revision": pairs},
        "reader": dict.fromkeys(("query_knowledge", "query_concept", "query_assertion", "query_binding",
                                 "query_evidence", "query_reference_state", "read_publication_history"), True),
    }
    catalog = {"catalogId": "volume-pair", "sourceApprovals": approvals,
               "mappingApproval": registry["providerMappings"][0]["approvalId"], "roles": {role: role for role in ROLES}}
    extra = {}
    if freshness:
        newer = [_fixture(run, git, *item, baseline=root)
                 for item, root in zip(REFRESH_FIXTURES, (caller_root, provider_root))]
        target_enrollment = {**enrollment, "caller": newer[0][0], "provider": newer[1][0]}
        target = SyntheticDirectHttp.from_host(ENTERPRISE, target_enrollment)
        target_approvals = approve_sources("refresh-source", newer)
        target_pairs = [list(target.caller), list(target.provider)]
        for operation in ("read_local_source", "stage_change"):
            grants["operator"][operation] = pairs + target_pairs
        grants["operator"]["resume_source_onboarding"] += [[approval] for approval in target_approvals]
        grants["operator"]["qualify_guided_http"] += [[*pair, target.digest] for pair in target_pairs]
        grants["publisher"]["publish_source_revision"] = pairs + target_pairs
        for role in ROLES:
            grants[role]["read_publication_history"] = True
        for role in ("operator", "reader"):
            grants[role]["read_freshness"] = [[repo] for repo, _ in pairs]
        extra["browserFreshnessDemo"] = {"profile": target_enrollment, "catalog": {
            **catalog, "catalogId": "volume-pair-refresh", "sourceApprovals": target_approvals}}
    tokens = {role: secrets.token_hex(32) for role in ROLES}
    auth_path = run / "host.json"
    with auth_path.open("x", encoding="utf-8") as output:
        json.dump({"enterpriseId": ENTERPRISE, "workspace": str(workspace), "stateDirectory": str(state),
                   "principals": {role: {"tokenSha256": sha256(tokens[role].encode()).hexdigest(),
                                         "grants": grants[role]} for role in ROLES},
                   "syntheticDirectHttp": enrollment, "browserNativeWorkspace": catalog,
                   "demoPairingRecovery": True, **extra}, output)
    return workspace, auth_path, tokens


class RoleLaunchers:
    def __init__(self, workspace, host, tokens):
        self.workspace, self.host, self.tokens = workspace, host, tokens
        self.children = {}
        self.pairing = {}

    def start(self, role):
        entry = "import sys; sys.path.insert(0, sys.argv.pop(1)); from kge_v5.__main__ import main; sys.exit(main())"
        args = [sys.executable, "-I", "-B", "-c", entry, str(PACKAGE), "--workspace", str(self.workspace),
                "--host-config", str(self.host), "--json", "guide", "serve-native-workspace", role]
        process = subprocess.Popen(args, cwd=PACKAGE, env={**_environment(), "KGE_ACCESS_TOKEN": self.tokens[role]},
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   text=True, encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW)
        self.children[role] = process
        ready = Queue(1)
        Thread(target=lambda: ready.put(process.stdout.readline()), daemon=True).start()
        try:
            pairing = json.loads(ready.get(timeout=20))
            if (not re.fullmatch(r"http://127\.0\.0\.1:[0-9]+/pilot/[A-Za-z0-9_-]{16}", pairing["url"])
                    or not re.fullmatch(r"[A-Za-z0-9_-]{12}", pairing["pairCode"])):
                raise ValueError
        except (Empty, ValueError, KeyError, TypeError):
            raise DemoError(f"The {role} launcher did not start. Check that local loopback is available.") from None
        self.pairing[role] = pairing

    def stop(self, role):
        process = self.children.pop(role, None)
        self.pairing.pop(role, None)
        if process is None:
            return
        try:
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=10)
        finally:
            process.stdout.close()

    def close(self):
        for role in tuple(self.children):
            self.stop(role)


def _console(launchers):
    print("Roles: " + ", ".join(ROLES), flush=True)
    print("Type a role name when you need it. Its pairing code starts on first request.", flush=True)
    print("For an unavailable code or session, type restart followed by the role name. Type quit when done.", flush=True)
    while True:
        command = input("Demo> ").strip().lower()
        if command == "quit":
            return
        role = command.removeprefix("restart ")
        if role not in ROLES:
            print("Enter a role name, restart followed by a role name, or quit.")
            continue
        if command.startswith("restart "):
            launchers.stop(role)
            launchers.start(role)
        elif role not in launchers.children:
            launchers.start(role)
        elif launchers.children[role].poll() is not None:
            print(f"The {role} launcher is no longer running. Type restart {role}.", flush=True)
            continue
        else:
            print(f"Use the existing {role} tab if it is paired. Lookup does not renew the code. "
                  f"If pairing is unavailable, type restart {role}.", flush=True)
        pairing = launchers.pairing[role]
        print(f"{role} URL: {pairing['url']}\n{role} pairing code: {pairing['pairCode']}", flush=True)


def main():
    try:
        freshness = (PACKAGE / "fixtures" / "refresh").is_dir()
        git = prerequisites(freshness=freshness)
    except DemoError as error:
        print(error, file=sys.stderr)
        return 2
    sys.path.insert(0, str(PACKAGE))
    from kge_v5.sources.registry import RegistryError

    launchers = None
    try:
        run = Path(tempfile.mkdtemp(prefix="kge-demo-")).resolve()
        print(f"Run state: {run}", flush=True)
        launchers = RoleLaunchers(*_prepare(run, git, freshness=freshness))
        _console(launchers)
        return 0
    except (EOFError, KeyboardInterrupt):
        return 0
    except (DemoError, RegistryError, OSError, subprocess.SubprocessError) as error:
        detail = (str(error) if isinstance(error, DemoError)
                  else f"Fixture setup failed ({error.code})." if isinstance(error, RegistryError)
                  else "Local setup failed. Check the prerequisites and available temporary space.")
        print(detail, file=sys.stderr)
        return 1
    finally:
        if launchers:
            launchers.close()
            print("Demo launchers closed. Run state remains at the printed path.", flush=True)


if __name__ == "__main__":
    sys.exit(main())
