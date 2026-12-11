"""A bounded Compose local build and exec-form Gunicorn launch proof."""

import ast
from fnmatch import fnmatchcase
import json
import posixpath
import re

from kge_v5.local_go.flask_topology import Unsupported
from kge_v5.yaml_subset import documents


_PATH = re.compile(r"[A-Za-z0-9_./-]+")
_ENTRY = re.compile(r"([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*):([A-Za-z_]\w*)", re.ASCII)
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
_PYTHON_BASE = re.compile(r"(?:docker\.io/library/)?python:[0-9][A-Za-z0-9_.-]*(?:@sha256:[0-9a-f]{64})?")
_SERVICE_OPTIONS = {"build", "image", "container_name", "ports", "expose", "restart", "environment", "env_file",
                    "networks", "depends_on", "labels", "healthcheck", "profiles", "init", "tty", "stdin_open"}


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
            or not isinstance(parsed[0].get("services"), dict)):
        raise Unsupported("unsupported_compose_document")
    return parsed[0]["services"], locations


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


def config_support(path, text):
    settings = {"bind", "workers", "worker_class", "threads", "worker_connections", "timeout", "graceful_timeout",
                "keepalive", "accesslog", "errorlog", "loglevel", "capture_output", "max_requests", "max_requests_jitter",
                "preload_app", "backlog"}
    hooks = {"on_starting", "when_ready", "post_fork", "post_worker_init", "worker_exit", "on_exit"}
    try:
        rows = ast.parse(text).body
        imports = set()
        for row in rows:
            if isinstance(row, ast.Expr) and isinstance(row.value, ast.Constant) and isinstance(row.value.value, str):
                continue
            if isinstance(row, ast.Import) and all(alias.name in {"os", "multiprocessing"} and not alias.asname
                                                   for alias in row.names):
                imports.update(alias.name for alias in row.names)
                continue
            if (isinstance(row, ast.Assign) and len(row.targets) == 1 and isinstance(row.targets[0], ast.Name)
                    and row.targets[0].id in settings):
                _worker_value(row.value, imports)
                continue
            if (isinstance(row, ast.FunctionDef) and not row.decorator_list and row.name in hooks and not row.type_params
                    and not row.returns and not row.args.defaults and not any(row.args.kw_defaults)
                    and all(arg.annotation is None for arg in (*row.args.args, *row.args.posonlyargs, *row.args.kwonlyargs))
                    and not row.args.vararg and not row.args.kwarg):
                _gunicorn_hook(row)
                continue
            raise ValueError("unsupported Gunicorn setting")
    except (SyntaxError, ValueError, RecursionError):
        raise Unsupported("unproved_gunicorn_config") from None
    return ((path, 1, len(text.splitlines())),) if text.splitlines() else ()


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
    for item in row.body:
        if isinstance(item, (ast.Pass, ast.Return)) and getattr(item, "value", None) is None:
            continue
        if isinstance(item, ast.Expr) and isinstance(item.value, ast.Constant) and isinstance(item.value.value, str):
            continue
        if not isinstance(item, ast.Expr) or not isinstance(item.value, ast.Call) or item.value.keywords:
            raise ValueError("unproved Gunicorn hook effect")
        target = ast.unparse(item.value.func).split(".")
        if target != ["print"] and (len(target) != 3 or target[0] not in parameters or target[1] != "log"
                                    or target[2] not in {"debug", "info", "warning", "error", "critical"}):
            raise ValueError("unproved Gunicorn hook effect")
        for value in item.value.args:
            ast.literal_eval(value)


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


def docker_launch(path, text, context, inventory):
    instructions = []
    for line, raw in enumerate(text.splitlines(), 1):
        value = raw.strip()
        if not value or value.startswith("#"):
            if re.match(r"#\s*(?:syntax|escape)\s*=", value, re.I):
                raise Unsupported("unsupported_docker_directive")
            continue
        operation, _, value = value.partition(" ")
        if "\\" in value or not value.strip():
            raise Unsupported("unsupported_docker_instruction")
        instructions.append((operation.upper(), value.strip(), line))
    if not instructions or instructions[0][0] != "FROM" or not _PYTHON_BASE.fullmatch(instructions[0][1]):
        raise Unsupported("unsupported_docker_base")
    working, copies, launch, ran, requirements = None, 0, None, False, False
    for operation, value, line in instructions[1:]:
        if operation == "WORKDIR" and working is None and not copies and not launch and value.startswith("/"):
            working = relative("", value[1:])
        elif operation == "COPY" and working is not None and not launch:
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
        elif operation == "RUN" and requirements and not copies and not ran and not launch and re.fullmatch(
                r"(?:pip3?|python(?:3)? -m pip) install (?:--no-cache-dir )?-r requirements\.txt", value):
            ran = True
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
    return launch, relative(context, config) if config else None, requirements, tuple((path, line, line)
                                                                                     for _, _, line in instructions)
