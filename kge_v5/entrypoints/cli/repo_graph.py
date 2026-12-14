"""Parse and dispatch the standalone repository and document commands."""

from pathlib import Path

from kge_v5.local_java import graph
from kge_v5.local_java.build_service import build as build_java, view as view_java
from kge_v5.sources.registry import RegistryError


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


def run(args):
    if args.command == "package":
        from kge_v5.local_intake import graph_package

        return graph_package.run(args)
    if args.command == "onboard":
        if args.onboarding_action == "serve":
            from kge_v5.entrypoints.http.local_workspace import serve

            return serve(args.output, args.agent_ollama_port, checkout=args.checkout,
                         graph_directory=args.existing_graph, graph_revision=args.existing_graph_revision,
                         resume=args.resume, legacy_ui=args.legacy_ui, read_go_graphs=args.read_go_graph)
        from kge_v5.local_intake import onboarding

        return onboarding.run(args)
    if args.command == "build":
        if args.input is not None:
            from kge_v5.local_intake.build_service import build

            return build(args)
        if not args.language or not args.commit or args.plan or args.plan_id or args.plan_only or args.objective is not None:
            raise RegistryError("INVALID_ARGUMENT")
        return build_java(args)
    if args.command == "view":
        return view_java(args)
    if args.command in {"trace-web", "read-web-trace"}:
        from kge_v5.local_java import web_flow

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
