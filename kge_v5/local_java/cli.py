"""Ordinary single-user static Java repository graph command."""

from collections import Counter
import json
import os
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from kge_v5.graph.compiler import canonical_json
from kge_v5.graph.explorer import render_data
from kge_v5.local_go import source
from kge_v5.local_go.bundle import MAX_BUNDLE, _id
from kge_v5.local_go.cli import _output_ready
from kge_v5.sources.registry import RegistryError
from kge_v5.sources.source import _checked_commit, _excluded, _git

from . import graph, proof


def load_parser(parser_class):
    root = parser_class(prog="python -m kge_v5 repo-graph", description="Build and inspect a pinned repository graph.")
    commands = root.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build", help="Build a standalone repository graph from an exact clean checkout")
    origin = build.add_mutually_exclusive_group(required=True)
    origin.add_argument("--input", type=Path, help="Automatically plan a local checkout or standalone Markdown file")
    origin.add_argument("--checkout", type=Path, help="Use the explicit standalone Java checkout lane")
    build.add_argument("--language", choices=("java",))
    build.add_argument("--commit")
    build.add_argument("--output", type=Path, required=True)
    build.add_argument("--objective", help="Optional intent to record in the automatic plan")
    build.add_argument("--plan-only", action="store_true", help="Write the automatic plan without executing it")
    build.add_argument("--plan", type=Path, help="Replay this saved plan against the explicit --input")
    build.add_argument("--plan-id", help="Require the exact status planId during replay")
    from kge_v5.local_intake import onboarding

    onboarding.add_commands(commands)
    from kge_v5.local_intake import graph_package

    graph_package.add_commands(commands)
    traverse = commands.add_parser("traverse", help="Read one directed neighborhood from a standalone artifact")
    traverse.add_argument("directory", type=Path)
    traverse.add_argument("seed")
    traverse.add_argument("--revision", required=True)
    traverse.add_argument("--direction", choices=("outgoing", "incoming"), required=True)
    traverse.add_argument("--relation", choices=tuple(graph.RELATIONS), required=True)
    view = commands.add_parser("view", help="Render a validated standalone graph and its coverage summary")
    view.add_argument("directory", type=Path)
    view.add_argument("--revision", required=True)
    view.add_argument("--output", type=Path, required=True)
    web = commands.add_parser("trace-web", help="Build the cited ThingsBoard Get Device overlay")
    web.add_argument("--checkout", type=Path, required=True)
    web.add_argument("--base", type=Path, required=True)
    web.add_argument("--revision", required=True)
    web.add_argument("--output", type=Path, required=True)
    read_web = commands.add_parser("read-web-trace", help="Read both cited links from an exact web overlay")
    read_web.add_argument("directory", type=Path)
    read_web.add_argument("--revision", required=True)
    read_web.add_argument("--direction", choices=("outgoing", "incoming"), required=True)
    read_document = commands.add_parser("read-document", help="Read a standalone Markdown graph without its source")
    read_document.add_argument("directory", type=Path)
    read_document.add_argument("--revision", required=True)
    read_document.add_argument("--node", help="Read the facts and citations adjacent to one exact node ID")
    advice_export = commands.add_parser("advice-export", help="Export an enrolled synthetic recommendation packet")
    advice_import = commands.add_parser("advice-import", help="Validate a returned synthetic recommendation")
    for command in (advice_export, advice_import):
        command.add_argument("--input", type=Path, required=True, help="Exact enrolled synthetic checkout")
        command.add_argument("--plan", type=Path, required=True, help="Original ambiguous local plan")
        command.add_argument("--enrollment", type=Path, required=True, help="Private reviewed synthetic case record")
        command.add_argument("--enrollment-sha256", required=True, help="Exact independently frozen enrollment digest")
    advice_export.add_argument("--output", type=Path, required=True, help="Fresh private packet directory")
    advice_import.add_argument("--packet", type=Path, required=True, help="Original private packet directory")
    advice_import.add_argument("--binding-id", required=True, help="Exact locally retained export binding ID")
    advice_import.add_argument("--reply", type=Path, help="Exact original reply bytes when available")
    advice_import.add_argument("--unobservable", action="store_true", help="Record a reply without validating advice")
    from kge_v5.local_intake.attachment import RELATIONS

    inspect_attachment = commands.add_parser("inspect-attachment", help="Inspect an exact Markdown attachment plan")
    confirm_attachment = commands.add_parser("confirm-attachment", help="Confirm a previously inspected attachment")
    for command in (inspect_attachment, confirm_attachment):
        command.add_argument("--base", type=Path, required=True, help="Accepted standalone Java artifact directory")
        command.add_argument("--document", type=Path, required=True, help="Explicit local Markdown file")
        command.add_argument("--output", type=Path, required=True, help="Fresh output directory")
    inspect_attachment.add_argument("--revision", required=True, help="Exact accepted Java graph revision")
    inspect_attachment.add_argument("--target", required=True, help="Exact MavenModule node ID")
    inspect_attachment.add_argument("--relation", required=True, choices=("RELATED_TO",))
    inspect_attachment.add_argument("--lines", required=True, help="Inclusive start:end lines of one paragraph")
    confirm_attachment.add_argument("--plan", type=Path, required=True, help="Original inspected plan.json")
    confirm_attachment.add_argument("--plan-id", required=True, help="Exact originally inspected plan ID")
    traverse_attachment = commands.add_parser("traverse-attachment", help="Read a directed attachment neighborhood")
    traverse_attachment.add_argument("directory", type=Path)
    traverse_attachment.add_argument("seed")
    traverse_attachment.add_argument("--revision", required=True, help="Exact overlay revision")
    traverse_attachment.add_argument("--direction", choices=("outgoing", "incoming"), required=True)
    traverse_attachment.add_argument("--relation", choices=RELATIONS, required=True)
    task = commands.add_parser("agent-task", help="Run a local typed task using stdin JSONL or exact replay")
    task.add_argument("--task", required=True, choices=("markdown-attachment/1",))
    task.add_argument("--base", type=Path, required=True)
    task.add_argument("--revision", required=True)
    task.add_argument("--document", type=Path, required=True)
    task.add_argument("--output", type=Path, required=True)
    task.add_argument("--objective")
    task.add_argument("--replay", type=Path, help="Replay the captured peer and verify every decision")
    task.add_argument("--capture-id", help="Require the exact capture ID during replay")
    task.add_argument("--treatment", choices=("host-run",), help="Resolve and inspect evidence before a decision")
    task.add_argument("--decision-stdin", action="store_true", help="Read one offline host-run decision from stdin")
    task.add_argument("--ollama-admission", type=Path, help="Exact reviewed local adapter enrollment")
    task.add_argument("--ollama-case", choices=("clear", "ambiguous", "absent"), help="One enrolled objective")
    task.add_argument("--ollama-launch", type=Path, help="Private exact disposable launch record")
    task.add_argument("--ollama-launch-sha256", help="Pin the launch record before use")
    task.add_argument("--host-admission", type=Path, help="Separate host-run Ollama checkpoint enrollment")
    task.add_argument("--host-admission-sha256", help="Exact independently frozen host-run enrollment digest")
    mixed = commands.add_parser("mixed-agent", help="Plan and extract disjoint scopes from one exact local repository")
    mixed.add_argument("--checkout", type=Path, required=True)
    mixed.add_argument("--commit", required=True)
    mixed.add_argument("--output", type=Path, required=True)
    mixed.add_argument("--decision-stdin", action="store_true")
    mixed.add_argument("--replay", type=Path)
    mixed.add_argument("--capture-sha256")
    mixed.add_argument("--ollama-admission", type=Path)
    mixed.add_argument("--ollama-admission-sha256")
    mixed.add_argument("--ollama-launch", type=Path)
    mixed.add_argument("--ollama-launch-sha256")
    mixed.add_argument("--json", action="store_true")
    mixed.set_defaults(json=True)
    for command in (build, traverse, view, web, read_web, read_document, advice_export, advice_import,
                    inspect_attachment, confirm_attachment, traverse_attachment, task):
        command.add_argument("--json", action="store_true")
    task.set_defaults(json=True)
    return root


def _identity(root):
    # Inspect local configuration only. An origin is an identity label, never a transport destination here.
    try:
        origin = _git(root, "config", "--local", "--no-includes", "--get", "remote.origin.url")
        normalized, name = source.github_url(origin.decode().rstrip("\r\n"))
        return _id("repo", normalized.casefold()), name
    except (RegistryError, UnicodeError):
        return _id("repo", root.as_uri()), root.name


def _eligible(parts, category, regular):
    if category == "other":
        return "outside_java_maven_scope"
    if not regular:
        return "nonregular_git_entry"
    if _excluded(parts) or any(part.startswith(".") for part in parts):
        return "excluded_path"
    if category == "java":
        ordinary = any(parts[index:index + 3] == ["src", "main", "java"] for index in range(len(parts) - 3))
        if not ordinary:
            return "outside_maven_main_java_layout"
    return None


def _category(path):
    if path.rsplit("/", 1)[-1] == "pom.xml":
        return "maven"
    return "java" if path.endswith(".java") else "other"


def _read(root, rows):
    texts, blobs, coverage = {}, {}, {}
    used = 0
    for parts, path, kind, object_id, raw_size, regular in source.tracked_entries(rows):
        category = _category(path)
        excluded = _eligible(parts, category, regular)
        size = None if raw_size == b"-" else int(raw_size)
        details = {"category": category, "kind": kind.decode(), "bytes": size, "eligible": excluded is None,
                   "attempted": False, "represented": False, "linked": False, "outcome": excluded}
        coverage[path] = details
        if excluded:
            continue
        if size > source.MAX_BLOB or used + size > source.MAX_BYTES:
            details["outcome"] = "blob_budget"
            continue
        details["attempted"] = True
        blob = source._blob(root, object_id, size)
        used += len(blob)
        try:
            decoded = blob.decode("utf-8-sig")
            if "\0" in decoded or "\r" in decoded.replace("\r\n", ""):
                raise ValueError("unsupported text boundaries")
        except (ValueError, UnicodeError):
            details["outcome"] = "unsupported_text"
            continue
        texts[path] = decoded
        blobs[path] = blob
        details["outcome"] = "inspected"
    return texts, blobs, coverage, used


def _summary(document, coverage, used, boundaries):
    for record_type, flag in (("nodes", "represented"), ("edges", "linked")):
        for record in document[record_type].values():
            for item in record["citations"]:
                coverage[document["citations"][item]["path"]][flag] = True
    unresolved = {"unsupported_text", "unsupported_manifest", "unsupported_module_declaration",
                  "unsupported_controller", "unsupported_java_authority", "route_inventory_budget",
                  "route_inventory_unresolved",
                  "unsupported_route", "unresolved_owner", "ambiguous_handler", "incomplete_module_inventory",
                  "blob_budget"}
    categories = {}
    for category in ("java", "maven", "other"):
        details = [item for item in coverage.values() if item["category"] == category]
        categories[category] = {
            "tracked": len(details), **{key: sum(record[key] for record in details)
                                       for key in ("eligible", "attempted", "represented", "linked")},
            "unresolved": sum(record["outcome"] in unresolved for record in details),
            "outcomes": dict(Counter(record["outcome"] for record in details)),
        }
    return {"schemaVersion": graph.SCHEMA, "snapshot": document["snapshot"], "revision": document["revision"],
            "runtime": graph.RUNTIME, "scope": "literal Maven declarations and supported static Spring controllers",
            "coverage": {"trackedEntries": len(coverage), "categoryCounts": categories, "pathCoverage": coverage,
                         "blobBytesRead": used, "limits": {"gitEntries": source.MAX_ENTRIES,
                                                           "gitMetadataEntries": source.MAX_GIT_METADATA,
                                                           "blobBytes": source.MAX_BLOB,
                                                           "totalBlobBytes": source.MAX_BYTES,
                                                           "javaRouteAnnotationsPerFile": proof.MAX_MAPPINGS,
                                                           "extractedFacts": proof.MAX_FACTS,
                                                           "graphArtifactBytes": MAX_BUNDLE}},
            "proof": {"nodes": dict(Counter(node["kind"] for node in document["nodes"].values())),
                      "edges": dict(Counter(edge["relation"] for edge in document["edges"].values())),
                      "ambiguousEndpoints": len(document["ambiguousEndpointIds"]),
                      "unprovedModulePaths": sorted(path.as_posix() for path, proof in boundaries.items()
                                                    if not proof),
                      "citations": len(document["citations"])}}


def _viewer_coverage(document, summary):
    if (summary["schemaVersion"] != document["schemaVersion"] or summary["snapshot"] != document["snapshot"]
            or summary["revision"] != document["revision"] or summary["runtime"] != document["runtime"]):
        raise RegistryError("JAVA_SUMMARY_MISMATCH")
    coverage = summary["coverage"]
    paths = coverage["pathCoverage"]
    represented = {document["citations"][citation]["path"]
                   for node in document["nodes"].values() for citation in node["citations"]}
    counts = {category: {"tracked": 0, "represented": 0} for category in ("java", "maven", "other")}
    for path, record in paths.items():
        category = _category(path)
        visible = path in represented
        if record["category"] != category or record["represented"] is not visible:
            raise RegistryError("INVALID_JAVA_SUMMARY")
        counts[category]["tracked"] += 1
        counts[category]["represented"] += visible
    if (type(coverage["trackedEntries"]) is not int or coverage["trackedEntries"] != len(paths)
            or not represented <= paths.keys()
            or any(type(coverage["categoryCounts"][category][field]) is not int
                   or coverage["categoryCounts"][category][field] != count
                   for category, fields in counts.items() for field, count in fields.items())):
        raise RegistryError("INVALID_JAVA_SUMMARY")
    return {"trackedEntries": len(paths), "categories": counts}


def _render_viewer(document, summary):
    coverage = _viewer_coverage(document, summary)
    template = Path(__file__).with_name("viewer.html").read_text(encoding="utf-8")
    return (template.replace("__KGE_JAVA_COVERAGE__", render_data(coverage), 1)
            .replace("__KGE_JAVA_DATA__", render_data(document), 1))


def _view(args):
    document = graph.load(args.directory, args.revision)
    try:
        with (args.directory / "summary.json").open("rb") as handle:
            raw = handle.read(MAX_BUNDLE + 1)
        if len(raw) > MAX_BUNDLE:
            raise RegistryError("INVALID_JAVA_SUMMARY")
        summary = json.loads(raw)
        if raw != (canonical_json(summary) + "\n").encode():
            raise RegistryError("INVALID_JAVA_SUMMARY")
        html = _render_viewer(document, summary)
    except RegistryError:
        raise
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
        raise RegistryError("INVALID_JAVA_SUMMARY") from None
    try:
        with args.output.open("x", encoding="utf-8") as output:
            output.write(html)
    except FileExistsError:
        raise RegistryError("OUTPUT_NOT_EMPTY") from None
    return {"revision": document["revision"], "snapshot": document["snapshot"], "viewer": str(args.output)}


def _build(args, *, pinned=None, repository=None, reactor_root=PurePosixPath(".")):
    if not source._OID.fullmatch(args.commit.encode("ascii", errors="replace")):
        raise RegistryError("INVALID_COMMIT")
    output = args.output.absolute()
    _output_ready(output)
    output = output.resolve()
    root = Path(os.path.abspath(args.checkout))
    if output.is_relative_to(root.resolve()):
        raise RegistryError("OUTPUT_WITHIN_SOURCE")
    root, commit, tree, rows = pinned if pinned is not None else source.pinned_tree(
        root, expected=args.commit, require_clean=True)
    repository_id, name = repository if repository is not None else _identity(root)
    snapshot = {"repositoryId": repository_id, "repository": name, "commit": commit, "tree": tree}
    texts, blobs, coverage, used = _read(root, rows)

    def cite(path, offsets):
        text = texts[path]
        span = None if offsets is None else tuple(text.count("\n", 0, offset) + 1 for offset in offsets)
        return graph.citation(snapshot, path, blobs[path], span)

    witnesses = proof.extract(texts, coverage, cite, reactor_root=reactor_root)
    document = graph.validate(graph.project(snapshot, witnesses, reactor_root=reactor_root), pinned_bytes=blobs)
    serialized = (canonical_json(document) + "\n").encode()
    if len(serialized) > MAX_BUNDLE:
        raise RegistryError("JAVA_GRAPH_BUDGET_EXCEEDED")
    summary = _summary(document, coverage, used, witnesses[3])
    html = _render_viewer(document, summary)
    _checked_commit(root, commit, None)
    with TemporaryDirectory(prefix=".kge-java-", dir=output.parent) as staging:
        ready = Path(staging) / "result"
        ready.mkdir()
        (ready / "graph.json").write_bytes(serialized)
        (ready / "summary.json").write_bytes((canonical_json(summary) + "\n").encode())
        (ready / "viewer.html").write_text(html, encoding="utf-8")
        _output_ready(output)
        if output.exists():
            output.rmdir()
        ready.rename(output)
    return {"revision": document["revision"], "snapshot": snapshot, "proof": summary["proof"],
            "artifacts": {"graph": "graph.json", "coverage": "summary.json", "viewer": "viewer.html"}}


def run(args):
    if args.command == "package":
        from kge_v5.local_intake import graph_package

        return graph_package.run(args)
    if args.command == "onboard":
        from kge_v5.local_intake import onboarding

        return onboarding.run(args)
    if args.command == "build":
        if args.input is not None:
            from kge_v5.local_intake.cli import build

            return build(args)
        if not args.language or not args.commit or args.plan or args.plan_id or args.plan_only or args.objective is not None:
            raise RegistryError("INVALID_ARGUMENT")
        return _build(args)
    if args.command == "view":
        return _view(args)
    if args.command in {"trace-web", "read-web-trace"}:
        from . import web_flow

        return web_flow.build(args) if args.command == "trace-web" else web_flow.read_trace(args)
    if args.command == "read-document":
        from kge_v5.local_intake.document import read

        return read(args.directory, args.revision, args.node)
    if args.command in {"advice-export", "advice-import"}:
        from kge_v5.local_intake import advice

        return advice.export(args) if args.command == "advice-export" else advice.import_reply(args)
    if args.command in {"inspect-attachment", "confirm-attachment", "traverse-attachment"}:
        from kge_v5.local_intake import attachment

        actions = {"inspect-attachment": attachment.inspect, "confirm-attachment": attachment.confirm,
                   "traverse-attachment": attachment.traverse}
        return actions[args.command](args)
    if args.command == "agent-task":
        from kge_v5.local_intake.task_cli import run

        return run(args)
    if args.command == "mixed-agent":
        from kge_v5.local_intake.mixed_cli import run

        return run(args)
    document = graph.load(args.directory, args.revision)
    return graph.traverse(document, args.seed, args.direction, args.relation)
