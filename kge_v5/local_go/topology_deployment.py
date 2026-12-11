"""A bounded Compose local build and exec-form Gunicorn launch proof."""

import ast
from fnmatch import fnmatchcase
import json
from pathlib import PurePosixPath
import posixpath
import re

from kge_v5.local_go.flask_topology import Unsupported
from kge_v5.yaml_subset import documents


_PATH = re.compile(r"[A-Za-z0-9_./-]+")
_ENTRY = re.compile(r"([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*):([A-Za-z_]\w*)", re.ASCII)
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
_ACCOUNT = re.compile(r"[a-z_][a-z0-9_-]{0,31}")
_OS_PACKAGES = re.compile(r"apt-get update && apt-get install (?:-y --no-install-recommends|--no-install-recommends -y)"
                          r"(?: [a-z0-9][a-z0-9+.-]*)+ && rm -rf /var/lib/apt/lists/\*")
_PYTHON_BASE = re.compile(r"(?:docker\.io/library/)?python:[0-9][A-Za-z0-9_.-]*(?:@sha256:[0-9a-f]{64})?")
_SERVICE_OPTIONS = {"build", "image", "container_name", "ports", "expose", "restart", "environment", "env_file",
                    "networks", "depends_on", "labels", "healthcheck", "profiles", "init", "tty", "stdin_open", "volumes"}


def relative(parent, value):
    if (not isinstance(value, str) or not _PATH.fullmatch(value) or value.startswith("/")):
        raise Unsupported("unsupported_local_path")
    path = posixpath.normpath(posixpath.join(parent, value))
    if path == ".." or path.startswith("../"):
        raise Unsupported("path_outside_checkout")
    return "" if path == "." else path


def compose(path, text):
    locations = {}
    try:
        parsed = list(documents(text, locations=locations))
    except (ValueError, RecursionError):
        raise Unsupported("unsupported_compose_yaml") from None
    if (len(parsed) != 1 or set(parsed[0]) - {"services", "networks", "volumes", "name", "version"}
            or not isinstance(parsed[0].get("services"), dict) or not isinstance(parsed[0].get("volumes", {}), dict)):
        raise Unsupported("unsupported_compose_document")
    lines = text.splitlines()
    ordinary_volumes = {}
    for name, value in parsed[0].get("volumes", {}).items():
        if not _NAME.fullmatch(name):
            continue
        declaration, _ = locations["volumes", name]
        section, _ = locations[("volumes",)]
        proof = ((path, section, section), (path, declaration, declaration))
        bare = re.fullmatch(rf"\s*(?:{name}|'{name}'|\"{name}\"):\s*(?:(?:null|~)\s*)?(?:#.*)?",
                            lines[declaration - 1])
        if value == {} or value in ("", "null", "~") and bare:
            ordinary_volumes[name] = proof
        elif value == {"driver": "local"}:
            driver, _ = locations["volumes", name, "driver"]
            ordinary_volumes[name] = (*proof, (path, driver, driver))
    return parsed[0]["services"], locations, ordinary_volumes


def _overlap(left, right):
    return left.is_relative_to(right) or right.is_relative_to(left)


def _host_file(manifest, source, inventory):
    if not source.startswith(("./", "../")) or source.endswith("/") or posixpath.basename(source) in {".", ".."}:
        return False
    path = relative(posixpath.dirname(manifest), source)
    if path in inventory:
        return inventory[path]["ordinary"]
    basename = posixpath.basename(path)
    # The short form must look like a file when Git cannot establish its type.
    # Neither its existence nor any contents are part of the static proof.
    return bool(re.fullmatch(r"\.[A-Za-z0-9_-][A-Za-z0-9_.-]*|[A-Za-z0-9_-][A-Za-z0-9_.-]*\.[A-Za-z0-9_-]+", basename)
                and not any(item.startswith(path + "/") for item in inventory))


def service_mounts(path, key, entries, locations, volumes, inventory):
    if not isinstance(entries, list) or len(entries) > 64:
        raise Unsupported("unsupported_service_mount")
    targets, proof = [], []
    for index, item in enumerate(entries):
        fields = item.split(":") if isinstance(item, str) else ()
        if len(fields) not in {2, 3}:
            raise Unsupported("unsupported_service_mount")
        source, destination = fields[:2]
        mode = fields[2] if len(fields) == 3 else None
        if (not destination.startswith("/") or not _PATH.fullmatch(destination) or ".." in destination.split("/")):
            raise Unsupported("unsupported_service_mount_target")
        target = PurePosixPath("/" + destination.lstrip("/"))
        if any(_overlap(target, other) for other in targets):
            raise Unsupported("conflicting_service_mounts")
        if source in volumes and mode in {None, "ro", "rw"}:
            proof.extend(volumes[source])
        elif mode != "ro" or not _host_file(path, source, inventory):
            raise Unsupported("unsupported_service_mount_source")
        scope = ("services", key, "volumes")
        number, multiline = locations.get((*scope, index), locations[scope])
        if multiline:
            raise Unsupported("unsupported_service_mount")
        proof.append((path, number, number))
        targets.append(target)
    return tuple(targets), tuple(proof)


def mount_boundary(targets, working, context, decisive, uncertain):
    if not targets:
        return
    root = PurePosixPath("/" + working)
    exact = [root / posixpath.relpath(path, context or ".") for path in decisive]
    unresolved = [root / posixpath.relpath(path, context or ".") for path in uncertain]
    protected = (*exact, *unresolved, PurePosixPath("/usr/local/bin"), PurePosixPath("/usr/local/lib"))
    if any(root.is_relative_to(target) or any(_overlap(target, path) for path in protected) for target in targets):
        raise Unsupported("service_mount_shadows_proof")


def service(path, key, row, locations):
    if (not _NAME.fullmatch(key) or not isinstance(row, dict) or set(row) - _SERVICE_OPTIONS or "build" not in row):
        raise Unsupported("service_launch_override_or_no_local_build")
    if "env_file" in row:
        raise Unsupported("service_environment_override")
    env = row.get("environment", {})
    if isinstance(env, list) and all(isinstance(item, str) for item in env):
        env = {item.partition("=")[0]: item.partition("=")[2] for item in env}
    if (not isinstance(env, dict) or any(not re.fullmatch(r"[A-Za-z_]\w*", name, re.ASCII)
            or name.startswith(("FLASK_", "PYTHON", "GUNICORN", "LD_")) or name in {"PATH", "BASH_ENV", "ENV", "HOME"}
            for name in env)):
        raise Unsupported("service_environment_override")
    build = row["build"]
    if isinstance(build, str):
        context, docker = build, "Dockerfile"
    elif isinstance(build, dict) and "context" in build and not set(build) - {"context", "dockerfile"}:
        context, docker = build["context"], build.get("dockerfile", "Dockerfile")
    else:
        raise Unsupported("ambiguous_build_context")
    context = relative(posixpath.dirname(path), context)
    docker = relative(context, docker)
    if not docker or context and not docker.startswith(context + "/"):
        raise Unsupported("dockerfile_outside_context")
    scope = ("services", key)
    proof = tuple((path, number, number) for field, (number, _) in locations.items()
                  if field == ("services",) or field == scope or field[:len(scope) + 1] == (*scope, "build"))
    return context, docker, proof


def _exec(value):
    try:
        args = json.loads(value)
    except (ValueError, RecursionError):
        raise Unsupported("unsupported_docker_exec") from None
    if not isinstance(args, list) or not args or any(not isinstance(arg, str) or not arg for arg in args):
        raise Unsupported("unsupported_docker_exec")
    return args


def _gunicorn(args):
    if args[0] != "gunicorn" or len(args) < 2 or not (target := _ENTRY.fullmatch(args[-1])):
        raise Unsupported("unproved_gunicorn_entry")
    switches = {"-b", "--bind", "-w", "--workers", "--threads", "--timeout", "--access-logfile", "--error-logfile",
                "-c", "--config"}
    config = None
    values = iter(args[1:-1])
    for item in values:
        label, equal, value = item.partition("=")
        value = value if equal else next(values, None)
        if label not in switches or not value or value.startswith("-") and not (
                label in {"--access-logfile", "--error-logfile"} and value == "-"):
            raise Unsupported("unproved_gunicorn_options")
        if label in {"-c", "--config"}:
            if config is not None or not value.endswith(".py") or not _PATH.fullmatch(value) or value.startswith("/"):
                raise Unsupported("unproved_gunicorn_config_path")
            config = value
    return target.groups(), config


_CONFIG_IMPORTS = {"os", "multiprocessing", "resource"}
_WORKER_FIELDS = {"resource", "resource_limit", "rlimit", "soft_limit", "hard_limit", "max_requests", "threads"}


def config_support(path, text, context, inventory, *, declared=False):
    settings = {"bind", "workers", "worker_class", "threads", "worker_connections", "timeout", "graceful_timeout",
                "keepalive", "accesslog", "errorlog", "loglevel", "capture_output", "max_requests", "max_requests_jitter",
                "preload_app", "backlog"}
    hooks = {"on_starting", "when_ready", "post_fork", "post_worker_init", "worker_exit", "on_exit"}
    imports_to_check = _CONFIG_IMPORTS | ({"gevent"} if declared else set())
    if any(posixpath.join(context, module + suffix) in inventory
           for module in imports_to_check for suffix in (".py", "/__init__.py")):
        raise Unsupported("gunicorn_config_import_shadowed")
    try:
        rows = ast.parse(text).body
        imports, seen, opaque = set(), set(), []
        for row in rows:
            if isinstance(row, ast.Expr) and isinstance(row.value, ast.Constant) and isinstance(row.value.value, str):
                continue
            if isinstance(row, ast.Import) and all(alias.name in {"os", "multiprocessing"} and not alias.asname
                                                   for alias in row.names):
                imports.update(alias.name for alias in row.names)
                continue
            if (isinstance(row, ast.Assign) and len(row.targets) == 1 and isinstance(row.targets[0], ast.Name)
                    and row.targets[0].id in settings):
                if declared and row.targets[0].id in seen:
                    raise ValueError("ambiguous Gunicorn setting")
                seen.add(row.targets[0].id)
                _worker_value(row.value, imports)
                continue
            if (isinstance(row, ast.FunctionDef) and not row.decorator_list and row.name in hooks and not row.type_params
                    and not row.returns and not row.args.defaults and not any(row.args.kw_defaults)
                    and all(arg.annotation is None for arg in (*row.args.args, *row.args.posonlyargs, *row.args.kwonlyargs))
                    and not row.args.vararg and not row.args.kwarg):
                if declared:
                    if row.name in seen:
                        raise ValueError("ambiguous Gunicorn hook")
                    seen.add(row.name)
                    _reject_hook_launch_override(row)
                    opaque.append((path, row.lineno, row.end_lineno))
                else:
                    _gunicorn_hook(row)
                continue
            raise ValueError("unsupported Gunicorn setting")
    except (SyntaxError, ValueError, RecursionError):
        raise Unsupported("unproved_gunicorn_config") from None
    lines = text.splitlines()
    return (((path, 1, len(lines)),) if lines else ()), tuple(opaque)


def _reject_hook_launch_override(hook):
    fields = {"wsgi_app", "wsgi", "app", "app_uri", "pythonpath", "chdir", "raw_env", "default_proc_name"}
    environment = {"GUNICORN_CMD_ARGS", "PYTHONPATH", "PYTHONHOME", "FLASK_APP", "PATH"}
    launch_calls = {"chdir", "execve", "execv", "execvp", "execvpe", "execl", "execle", "execlp", "execlpe"}
    setting_calls = {"setattr", "delattr", "set", "pop", "putenv", "update", "setdefault", "unsetenv"}
    path_aliases = {alias.asname or alias.name for node in ast.walk(hook) if isinstance(node, ast.ImportFrom)
                    and node.module == "sys" for alias in node.names if alias.name in {"path", "modules"}}
    sys_aliases = {"sys", *(alias.asname or alias.name for node in ast.walk(hook) if isinstance(node, ast.Import)
                            for alias in node.names if alias.name == "sys")}
    os_functions = {alias.asname or alias.name: alias.name for node in ast.walk(hook) if isinstance(node, ast.ImportFrom)
                    and node.module == "os" for alias in node.names if alias.name in launch_calls | setting_calls}
    for node in ast.walk(hook):
        if isinstance(node, ast.Attribute) and (
                node.attr in fields and isinstance(node.ctx, (ast.Store, ast.Del))
                or node.attr in {"path", "modules"} and isinstance(node.value, ast.Name) and node.value.id in sys_aliases):
            raise ValueError("explicit Gunicorn launch override in hook")
        if isinstance(node, ast.Name) and node.id in path_aliases:
            raise ValueError("explicit Gunicorn import override in hook")
        if isinstance(node, ast.Subscript) and isinstance(node.ctx, (ast.Store, ast.Del)) and isinstance(node.slice, ast.Constant):
            if isinstance(node.slice.value, str) and node.slice.value in fields | environment:
                raise ValueError("explicit Gunicorn launch override in hook")
        if isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Delete)):
            targets = node.targets if isinstance(node, (ast.Assign, ast.Delete)) else (node.target,)
            if any(isinstance(item, ast.Attribute) and item.attr in fields for target in targets for item in ast.walk(target)):
                raise ValueError("explicit Gunicorn target override in hook")
        if isinstance(node, ast.Call):
            member = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", None)
            if isinstance(node.func, ast.Name):
                member = os_functions.get(member, member)
            if member in launch_calls | {"exec", "eval"}:
                raise ValueError("explicit Gunicorn entry override in hook")
            if member in setting_calls:
                selectors = (*node.args, *(keyword.value for keyword in node.keywords))
                keys = {value.value for selector in selectors for value in ast.walk(selector)
                        if isinstance(value, ast.Constant) and isinstance(value.value, str)}
                if keys.intersection(fields | environment) or any(keyword.arg in fields | environment for keyword in node.keywords):
                    raise ValueError("explicit Gunicorn launch override in hook")


def _worker_value(node, imports):
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv)):
        _worker_value(node.left, imports)
        _worker_value(node.right, imports)
    elif isinstance(node, ast.Call) and not node.keywords:
        function = ast.unparse(node.func)
        if function not in {"int", "str", "float", "max", "min"} | (
                {"os.getenv"} if "os" in imports else set()) | (
                {"multiprocessing.cpu_count"} if "multiprocessing" in imports else set()):
            raise ValueError("unsupported worker configuration call")
        for value in node.args:
            _worker_value(value, imports)
    else:
        ast.literal_eval(node)


def _gunicorn_hook(row):
    parameters = {arg.arg for arg in row.args.args}
    worker_hooks = {"post_fork": 1, "post_worker_init": 0, "worker_exit": 1}
    index = worker_hooks.get(row.name)
    worker = row.args.args[index].arg if index is not None and index < len(row.args.args) else None
    imports, local = set(), set()
    for item in row.body:
        if isinstance(item, (ast.Pass, ast.Return)) and getattr(item, "value", None) is None:
            continue
        if isinstance(item, ast.Expr) and isinstance(item.value, ast.Constant) and isinstance(item.value.value, str):
            continue
        if worker and isinstance(item, ast.Import) and all(alias.name in _CONFIG_IMPORTS and not alias.asname
                                                           and alias.name not in parameters | local
                                                           for alias in item.names):
            imports.update(alias.name for alias in item.names)
            continue
        if worker and isinstance(item, ast.Assign) and len(item.targets) == 1:
            target = item.targets[0]
            if (isinstance(target, ast.Name) and target.id not in parameters | imports | local
                    and not target.id.startswith("__")):
                _hook_value(item.value, worker, imports, local)
                local.add(target.id)
                continue
            if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) and (
                    target.value.id == worker and target.attr in _WORKER_FIELDS):
                _hook_value(item.value, worker, imports, local)
                continue
        if not isinstance(item, ast.Expr) or not isinstance(item.value, ast.Call) or item.value.keywords:
            raise ValueError("unproved Gunicorn hook effect")
        target = ast.unparse(item.value.func).split(".")
        if target != ["print"] and (len(target) != 3 or target[0] not in parameters or target[1] != "log"
                                    or target[2] not in {"debug", "info", "warning", "error", "critical"}):
            raise ValueError("unproved Gunicorn hook effect")
        for value in item.value.args:
            _hook_value(value, worker, imports, local)


def _hook_value(node, worker, imports, local):
    if isinstance(node, ast.Name) and node.id in local:
        return
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        if node.value.id == worker and node.attr == "pid":
            return
        if node.value.id == "resource" and "resource" in imports and re.fullmatch(r"RLIMIT_[A-Z]+", node.attr):
            return
    if isinstance(node, ast.Call) and not node.keywords and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
        authority = node.func.value.id, node.func.attr
        if authority in {("resource", "getrlimit"), ("os", "getpid")} and authority[0] in imports:
            for value in node.args:
                _hook_value(value, worker, imports, local)
            return
    if isinstance(node, (ast.Tuple, ast.List, ast.JoinedStr)):
        for value in node.values if isinstance(node, ast.JoinedStr) else node.elts:
            if isinstance(value, ast.FormattedValue) and value.conversion == -1 and value.format_spec is None:
                value = value.value
            _hook_value(value, worker, imports, local)
        return
    ast.literal_eval(node)


def ignore_rules(file, text):
    rules, proof = [], []
    for number, raw in enumerate(text.splitlines(), 1):
        value = raw.strip().strip("/")
        if not value or value.startswith("#") or value == ".":
            continue
        if (not re.fullmatch(r"[A-Za-z0-9_./*?-]+", value) or ".." in value.split("/")
                or any("**" in part and part != "**" for part in value.split("/")) or value.count("**") > 1):
            raise Unsupported("unproved_docker_ignore_pattern")
        rules.append(value)
        proof.append((file, number, number))
    return tuple(rules), tuple(proof)


def excluded(path, context, rules):
    local = posixpath.relpath(path, context or ".").split("/")
    if local[0] == "..":
        return True
    for pattern in rules:
        if "/" not in pattern and any(fnmatchcase(part, pattern) for part in local):
            return True
        if "/" in pattern:
            parts = pattern.split("/")
            alternatives = [parts]
            if "**" in parts:
                index = parts.index("**")
                alternatives = [parts[:index] + ["*"] * count + parts[index + 1:] for count in range(len(local) + 1)]
            if any(len(items) <= len(local) and all(fnmatchcase(part, item) for part, item in zip(local, items))
                   for items in alternatives):
                return True
    return False


def _docker_instructions(text):
    pending = []
    first = None
    for line, raw in enumerate(text.splitlines(), 1):
        value = raw.strip()
        if not value or value.startswith("#"):
            if pending or re.match(r"#\s*(?:syntax|escape)\s*=", value, re.I):
                raise Unsupported("unsupported_docker_directive")
            continue
        if value.endswith("\\"):
            if not pending:
                if not re.match(r"RUN[ \t]", value, re.I):
                    raise Unsupported("unsupported_docker_continuation")
                first = line
            pending.append(value[:-1].rstrip())
            if len(pending) > 32:
                raise Unsupported("unsupported_docker_continuation")
            continue
        if pending:
            value = " ".join((*pending, value))
        operation, _, value = value.partition(" ")
        if "\\" in value or not value.strip():
            raise Unsupported("unsupported_docker_instruction")
        yield operation.upper(), value.strip(), first or line, line
        pending.clear()
        first = None
    if pending:
        raise Unsupported("unfinished_docker_continuation")


def _account(value):
    return _ACCOUNT.fullmatch(value) and value != "root"


def _account_setup(value, groups, users, working, data_paths=None):
    for command in value.split(" && "):
        args = command.split()
        if len(args) < 2:
            raise Unsupported("unsupported_docker_setup")
        family, account = args[0], args[-1]
        if data_paths is not None and family == "mkdir" and args[1] in {"-p", "--parents"} and len(args) > 2:
            data_paths.update(_data_directory(path, working) for path in args[2:])
            continue
        if data_paths is not None and family == "chown" and len(args) >= 3 and _owned_by(args[1], users):
            if not all(_data_directory(path, working) in data_paths for path in args[2:]):
                raise Unsupported("unproved_docker_data_ownership")
            continue
        if family == "chown":
            if (working is None or len(args) != 4 or args[1] not in {"-R", "--recursive"}
                    or account != "/" + working or not _owned_by(args[2], users)):
                raise Unsupported("unsupported_docker_ownership")
            continue
        if family not in {"groupadd", "useradd", "addgroup", "adduser"} or not _account(account):
            raise Unsupported("unsupported_docker_setup")
        options = iter(args[1:-1])
        group, account_id = None, None
        for item in options:
            option, equals, inline = item.partition("=")
            if option in {"-r", "--system"} or family in {"useradd", "adduser"} and option in {
                    "-m", "--create-home", "-M", "--no-create-home", "--disabled-password",
                    "--disabled-login"}:
                if equals:
                    raise Unsupported("unsupported_docker_account_option")
                continue
            argument = inline if equals else next(options, "")
            if option in {"-g", "--gid"} and family in {"groupadd", "addgroup"} or option in {"-u", "--uid"} and family in {
                    "useradd", "adduser"}:
                if account_id or not re.fullmatch(r"[1-9][0-9]{0,8}", argument):
                    raise Unsupported("unsupported_docker_account_id")
                account_id = argument
            elif option in {"-g", "--gid", "--ingroup"} and family in {"useradd", "adduser"}:
                if group is not None:
                    raise Unsupported("ambiguous_docker_user_group")
                group = argument if argument in groups else next((key for key, id_ in groups.items() if id_ == argument), None)
                if group is None:
                    raise Unsupported("unproved_docker_user_group")
            elif option in {"-s", "--shell"} and family in {"useradd", "adduser"} and argument in {
                    "/usr/sbin/nologin", "/sbin/nologin", "/bin/false", *({"/bin/bash"} if data_paths is not None else set())}:
                continue
            else:
                raise Unsupported("unsupported_docker_account_option")
        if family in {"groupadd", "addgroup"} and account not in groups:
            if account_id and account_id in groups.values():
                raise Unsupported("ambiguous_docker_account_id")
            groups[account] = account_id
        elif family in {"useradd", "adduser"} and account not in users and group is not None:
            users[account] = group
        else:
            raise Unsupported("unproved_docker_account")


def _owned_by(value, users):
    user, marker, group = value.partition(":")
    return user in users and (not marker or users[user] == group)


def _data_directory(value, working):
    if (working is None or not value.startswith("/") or not _PATH.fullmatch(value)
            or ".." in value.split("/")):
        raise Unsupported("unproved_docker_data_directory")
    target = PurePosixPath("/" + value.lstrip("/"))
    root = PurePosixPath("/" + working)
    if not target.is_relative_to(root) or target == root:
        raise Unsupported("unproved_docker_data_directory")
    return target


def docker_launch(path, text, context, inventory, *, declared=False):
    instructions = list(_docker_instructions(text))
    if not instructions or instructions[0][0] != "FROM" or not _PYTHON_BASE.fullmatch(instructions[0][1]):
        raise Unsupported("unsupported_docker_base")
    working, copies, launch, ran, requirements = None, 0, None, False, False
    groups, users, account, os_setup = {}, {}, None, False
    data_paths = set() if declared else None
    for operation, value, first, last in instructions[1:]:
        if operation == "WORKDIR" and working is None and not copies and not launch and value.startswith("/"):
            working = relative("", value[1:])
        elif operation == "COPY" and working is not None and not launch:
            if value.startswith("--chown="):
                owner, _, value = value.removeprefix("--chown=").partition(" ")
                if not _owned_by(owner, users):
                    raise Unsupported("unsupported_docker_ownership")
                value = value.lstrip()
            args = _exec(value) if value.startswith("[") else value.split()
            if len(args) != 2:
                raise Unsupported("unsupported_docker_copy")
            source, dest = args
            if source in {".", "./"} and (dest in {".", "./"} or dest.rstrip("/") == "/" + working):
                copies += 1
            elif copies or relative("", source) != "requirements.txt" or dest not in {".", "./", "requirements.txt"}:
                raise Unsupported("unsupported_docker_copy")
            else:
                requirements = True
        elif operation == "RUN" and not account and first == last and requirements and not copies and not ran and not launch and re.fullmatch(
                r"(?:pip3?|python(?:3)? -m pip) install (?:--no-cache-dir )?-r requirements\.txt", value):
            ran = True
        elif operation == "RUN" and not account and not launch:
            value = " ".join(value.split())
            if not os_setup and not copies and _OS_PACKAGES.fullmatch(value):
                os_setup = True
            else:
                _account_setup(value, groups, users, working, data_paths)
        elif operation == "USER" and not account and not launch and _owned_by(value, users):
            account = value
        elif operation in {"CMD", "ENTRYPOINT"} and launch is None:
            launch = _gunicorn(_exec(value))
        elif operation == "EXPOSE" and re.fullmatch(r"[0-9]+(?:/(?:tcp|udp))?(?: [0-9]+(?:/(?:tcp|udp))?)*", value):
            continue
        elif operation == "ENV" and re.fullmatch(r"PYTHON(?:UNBUFFERED|DONTWRITEBYTECODE)=[01]", value):
            continue
        else:
            raise Unsupported("unsupported_docker_instruction")
    if working is None or copies != 1 or launch is None:
        raise Unsupported("unproved_docker_launch")
    if requirements and not inventory.get(posixpath.join(context, "requirements.txt"), {}).get("ordinary"):
        raise Unsupported("docker_copy_source_unavailable")
    launch, config = launch
    if config is None and posixpath.join(context, "gunicorn.conf.py") in inventory:
        raise Unsupported("unproved_implicit_gunicorn_config")
    root = PurePosixPath("/" + working)
    for target in data_paths or ():
        for step in (target, *target.parents):
            if step == root:
                break
            if posixpath.join(context, str(step.relative_to(root))) in inventory:
                raise Unsupported("docker_data_directory_overlays_source")
    return launch, relative(context, config) if config else None, requirements, working, tuple(
        (path, first, last) for _, _, first, last in instructions), tuple(sorted(data_paths or ()))
