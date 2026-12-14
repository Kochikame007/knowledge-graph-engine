"""Build pinned Go graph artifacts and expose local traversal, readers, and viewer export."""

import json
import re
import sys
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from kge_v5.graph.compiler import canonical_json
from kge_v5.graph.explorer import render_data
from kge_v5.graph.query import TraversalBudget
from kge_v5.local_go import answer, build_profile, bundle, coverage, declarations, proof, source, topology, viewer_preview
from kge_v5.sources.registry import RegistryError


def load_parser(parser_class):
    root = parser_class(prog="python -m kge_v5 go-graph", description="Build and inspect a pinned Go source graph.")
    actions = root.add_subparsers(dest="action", required=True)
    build = actions.add_parser("build", help="Create the bundle, coverage and offline viewer")
    origin = build.add_mutually_exclusive_group(required=True)
    origin.add_argument("--checkout", type=Path)
    origin.add_argument("--github-url", metavar="URL")
    build.add_argument("--commit", metavar="FULL_OID", help="Require an exact local HEAD or fetch an exact public commit")
    build.add_argument("--output", required=True, type=Path)
    build.add_argument("--include-tests", action="store_true")
    build.add_argument("--include-examples", action="store_true")
    build.add_argument("--target", metavar="GOOS/GOARCH", help="Select one explicit Go build target")
    build.add_argument("--go-release", metavar="1.MINOR", help="Release tags for the explicit build target")
    build.add_argument("--tag", action="append", default=[], help="Opt in to a custom build tag")
    accounting = actions.add_parser("coverage-union", help="Count each pinned file once across multiple profile summaries")
    accounting.add_argument("summaries", nargs="+", type=Path)
    query = actions.add_parser("traverse", help="Follow links using only a bundle")
    query.add_argument("bundle", type=Path)
    query.add_argument("seed")
    query.add_argument("--direction", choices=("incoming", "outgoing", "both"), default="both")
    query.add_argument("--relation", choices=bundle.RELATIONS)
    for key, value in vars(TraversalBudget(depth=1)).items():
        if key != "paths":
            query.add_argument("--" + key, type=int, default=value)
    cited = actions.add_parser("answer", help="Read cited paths, direct callers or runtime evidence availability")
    _answer_arguments(cited)
    reader = actions.add_parser("read", help="Export canonical JSON and an offline reader for a structured query")
    reader.add_argument("--output", required=True, type=Path)
    reader.add_argument("--ollama-url", help="Optionally request one explanation from the pinned local Ollama profile")
    reader.add_argument("--allow-public-labels", action="store_true",
                        help="Authorize offering verified public symbol names to local Ollama")
    reader.add_argument("--retain-model-evidence", action="store_true", help="Keep the request and raw reply separately")
    _answer_arguments(reader)
    topology_reader = actions.add_parser("read-topology", help="Export a cited answer from a pinned topology artifact")
    topology_reader.add_argument("artifact", type=Path, help="Directory containing bundle, declarations and topology JSON")
    topology_reader.add_argument("--revision", required=True, help="Expected topology revision")
    topology_reader.add_argument("--output", type=Path, required=True)
    topology_reader.add_argument("--limit", type=int, default=8, help="Maximum number of complete paths")
    topology_reader.add_argument("--prepare-explanation", action="store_true",
                                 help="Write a bounded public-label context and exact choices for separate review")
    topology_reader.add_argument("--reply", type=Path, help="Verify a previously captured JSON model response offline")
    topology_modes = topology_reader.add_subparsers(dest="mode", required=True)
    topology_path = topology_modes.add_parser("path", help="Read canonical paths from a page or backwards from a service")
    topology_path.add_argument("seed", help="Exact page ID or service ID")
    topology_path.add_argument("--target", help="Optional exact opposite endpoint of the full path")
    topology_path.add_argument("--direction", choices=("outgoing", "incoming"), default="outgoing")
    topology_request = topology_modes.add_parser("request", help="Check an exact page, HTTP method and route")
    topology_request.add_argument("seed", help="Exact page ID")
    topology_request.add_argument("method")
    topology_request.add_argument("route")
    topology_runtime = topology_modes.add_parser("runtime", help="Report whether runtime evidence is available")
    topology_runtime.add_argument("--seed", help="Optional exact page or service ID for citation context")
    topology_runtime.add_argument("--direction", choices=("outgoing", "incoming"), default="outgoing")
    tools = actions.add_parser("graph-tool-session", help="Run or replay one bounded model-selected graph-tool session")
    tools.add_argument("artifact", type=Path)
    tools.add_argument("--revision", required=True)
    tools.add_argument("--question", required=True, type=Path, help="File containing the exact UTF-8 question")
    tools.add_argument("--output", required=True, type=Path)
    transport = tools.add_mutually_exclusive_group(required=True)
    transport.add_argument("--ollama-url", help="Explicit approved native Ollama loopback route")
    transport.add_argument("--replay", type=Path, help="Previously captured exact session directory")
    tools.add_argument("--template-sha256", help="Exact template digest established in the source-free probe")
    probe = actions.add_parser("graph-tool-probe", help="Check the approved Ollama route with source-free render only")
    probe.add_argument("--ollama-url", required=True)
    probe.add_argument("--output", required=True, type=Path)
    root.set_defaults(json=True)
    return root


def _answer_arguments(parser):
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--revision", required=True, help="Expected revision from the frozen artifact's summary")
    modes = parser.add_subparsers(dest="mode", required=True)
    path = modes.add_parser("path", help="Find ordered directed paths between two exact node IDs")
    path.add_argument("seed")
    path.add_argument("target")
    path.add_argument("--direction", choices=("incoming", "outgoing"), default="outgoing")
    path.add_argument("--relation", choices=bundle.RELATIONS, default="CALLS")
    callers = modes.add_parser("callers", help="List direct observed callers of an exact node ID")
    callers.add_argument("seed")
    callers.add_argument("--file", help="Limit callers to a tracked relative file in the artifact")
    modes.add_parser("runtime", help="Report runtime evidence availability for this static artifact")
    for key, value in vars(TraversalBudget()).items():
        path.add_argument("--" + key, type=int, default=value)
        if key in ("nodes", "edges", "work"):
            callers.add_argument("--" + key, type=int, default=value)


def _output_ready(directory):
    if directory.is_symlink() or directory.exists() and (
            not directory.is_dir() or any(directory.iterdir())):
        raise RegistryError("OUTPUT_NOT_EMPTY")
    if not directory.parent.is_dir():
        raise RegistryError("OUTPUT_PARENT_MISSING")


def _build(args, *, pinned=None, repository_name=None, module_hint=None):
    output = args.output.absolute()
    _output_ready(output)
    output = output.resolve()
    profile = build_profile.Profile.from_args(args.target, args.go_release, args.tag,
                                               args.include_tests, args.include_examples)
    go_parser = proof.parser()
    if pinned is None:
        snapshot = source.load_snapshot(args.checkout, args.github_url, output, args.commit,
                                        include_examples=profile.examples)
    else:
        snapshot = source._snapshot(pinned[0], repository_name, include_examples=profile.examples, pinned=pinned)
    commit, tree, name, go, manifests, skipped, total, inventory, declaration_inputs, topology_inputs = snapshot
    audit = {}
    files, definitions, calls, paths, definition_counts, call_counts, module, field_proofs = proof.analyze(
        go, manifests, skipped, go_parser, profile=profile, audit=audit)
    document, proved, field_witnesses = bundle.build(module_hint or module or name, commit, files, definitions, calls,
                                                       field_proofs)
    bundle.validate(document, files=files, proven=proved)
    serialized = (canonical_json(document) + "\n").encode()
    if len(serialized) > bundle.MAX_BUNDLE:
        raise RegistryError("GO_GRAPH_BUDGET_EXCEEDED")
    ledger, categories = coverage.account(inventory, files, paths, audit, document)
    addition, delta = declarations.build(document, tree, inventory, declaration_inputs)
    summary = {"schemaVersion": "1.0", "revision": bundle.revision(document), "snapshot": document["snapshot"],
               "tree": tree, "schemaSha256": bundle.SCHEMA_SHA, "python": sys.version.split()[0],
               "dependencies": proof.DEPENDENCIES, "goGrammarAbi": 15,
               "declarations": {"revision": addition["revision"], "vocabulary": declarations.vocabulary(), **delta},
               "coverage": {"scope": "bounded_static_go", "fullCallCoverage": False, "trackedEntries": total,
                            "profile": profile.summary(), "pathCoverage": ledger, "categoryCounts": categories,
                            "nodeCounts": bundle.counts(document["nodes"], "kind"),
                            "edgeCounts": bundle.counts(document["edges"], "type"),
                            "fileOutcomes": dict(sorted(paths.items())), "definitionOutcomes": dict(definition_counts),
                            "callOutcomes": dict(call_counts),
                            "limits": {"gitEntries": source.MAX_ENTRIES, "blobBytes": source.MAX_BLOB,
                                       "totalBlobBytes": source.MAX_BYTES, "gitMetadataEntries": source.MAX_GIT_METADATA}}}
    if field_witnesses:
        summary["fieldReceiverProofs"] = field_witnesses
    viewer_payload = {"bundle": document, "revision": summary["revision"], "tree": tree,
                      "profile": profile.summary(), "declarations": addition, "trackedEntries": total}
    artifacts = {"bundle": "bundle.json", "declarations": "declarations.json", "summary": "summary.json",
                 "viewer": "viewer.html"}
    if topology_inputs is not None:
        application, topology_report = topology.build(document, addition, tree, inventory, topology_inputs)
        summary["topology"] = {"revision": application["revision"], **topology_report}
        viewer_payload["topology"] = application
        artifacts["topology"] = "topology.json"
    viewer = _render_viewer(viewer_payload)
    with TemporaryDirectory(prefix=".kge-go-", dir=output.parent) as staging:
        ready = Path(staging) / "result"
        ready.mkdir()
        (ready / "bundle.json").write_bytes(serialized)
        (ready / "declarations.json").write_bytes((canonical_json(addition) + "\n").encode())
        if "topology" in artifacts:
            (ready / artifacts["topology"]).write_bytes((canonical_json(application) + "\n").encode())
        (ready / "summary.json").write_bytes((canonical_json(summary) + "\n").encode())
        (ready / "viewer.html").write_text(viewer, encoding="utf-8")
        _output_ready(output)
        if output.exists():
            output.rmdir()
        ready.rename(output)
    console_summary = {**summary, "coverage": {key: value for key, value in summary["coverage"].items()
                                               if key != "pathCoverage"}}
    console_summary["declarations"] = {key: value for key, value in summary["declarations"].items() if key != "paths"}
    if "topology" in summary:
        console_summary["topology"] = {key: value for key, value in summary["topology"].items()
                                       if key != "representedFiles"}
    return {**console_summary, "artifacts": {key: str(output / filename) for key, filename in artifacts.items()}}


def _render_viewer(payload, *, static_preview=None):
    """Bundle the browser sources and escaped graph data into one offline HTML file."""
    directory = Path(__file__).parent
    template = (directory / "viewer.html").read_text(encoding="utf-8")
    assets = {
        "GO_STYLE": "viewer.css",
        "GO_VIEWER": "viewer.js",
        "GO_LAYOUT": "graph_layout.js",
        "FULL_GRAPH": "full_graph.js",
    }
    embedded = {
        f"__KGE_{marker}__": (directory / name).read_text(encoding="utf-8")
        for marker, name in assets.items()
    }
    embedded["__KGE_GO_DATA__"] = render_data(payload)
    embedded["__KGE_GO_PREVIEW__"] = viewer_preview.render_preview(payload) if static_preview is None else static_preview
    embedded.update({f"__KGE_GO_{key}__": escape(value) for key, value in viewer_preview.snapshot(payload).items()})
    # Replace only placeholders in the template. Source text can contain a marker verbatim.
    return re.sub("|".join(embedded), lambda match: embedded[match[0]], template)


def _read_bundle(path):
    with path.open("rb") as stream:
        data = stream.read(bundle.MAX_BUNDLE + 1)
    if len(data) > bundle.MAX_BUNDLE:
        raise RegistryError("GO_GRAPH_BUDGET_EXCEEDED")

    def unique_object(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("duplicate keys")
        return result

    try:
        return json.loads(data, object_pairs_hook=unique_object)
    except (ValueError, RecursionError):
        raise RegistryError("INVALID_GO_GRAPH_BUNDLE") from None


def run(args):
    if args.action == "build":
        return _build(args)
    if args.action == "coverage-union":
        if len(args.summaries) > 16:
            raise RegistryError("GO_COVERAGE_PROFILE_LIMIT")
        return coverage.union([_read_bundle(path) for path in args.summaries])
    if args.action == "read-topology":
        return _read_topology(args)
    if args.action in ("graph-tool-session", "graph-tool-probe"):
        return _graph_tools(args)
    document = _read_bundle(args.bundle)
    if args.action in ("answer", "read"):
        result = _answer(document, args)
        if args.action == "answer":
            return result
        from kge_v5.local_go.reader import export

        _output_ready(args.output)
        scope_nodes = {result["query"].get(key) for key in ("seed", "target")}
        labels = {node["id"]: node.get("name", node.get("path"))
                  for node in document["nodes"] if node["id"] in scope_nodes}
        return export(result, args.output.resolve(), ollama_url=args.ollama_url,
                      retain_model_evidence=args.retain_model_evidence, public_labels=args.allow_public_labels,
                      labels=labels)
    budget = TraversalBudget(depth=args.depth, nodes=args.nodes, edges=args.edges, work=args.work)
    return bundle.traverse(document, args.seed, direction=args.direction, relation=args.relation, budget=budget)


def _read_topology(args):
    from kge_v5.local_go.topology_answer_view import export

    reader, output = _topology_inputs(args)
    scope = {key: getattr(args, key) for key in ("seed", "target", "direction", "method", "route") if hasattr(args, key)}
    result = reader.project(args.mode, limit=args.limit, **scope)
    return export(result, output, prepare=args.prepare_explanation, reply=args.reply)


def _topology_inputs(args):
    from kge_v5.local_go.topology_reader import DeclaredTopology

    _output_ready(args.output)
    output = args.output.resolve()
    artifact = args.artifact.resolve()
    if output.is_relative_to(artifact):
        raise RegistryError("TOPOLOGY_OUTPUT_OVERLAPS_INPUT")
    base, addition, graph = (_read_bundle(artifact / name) for name in ("bundle.json", "declarations.json", "topology.json"))
    return DeclaredTopology(base, addition, graph, args.revision), output


def _graph_tools(args):
    from kge_v5.local_go.graph_tool_session import Replay, live, probe, question_bytes, run

    if args.action == "graph-tool-probe":
        _output_ready(args.output)
        return probe(args.ollama_url, args.output.resolve())
    reader, output = _topology_inputs(args)
    question = question_bytes(args.question)
    if args.replay is not None:
        source = args.replay.resolve()
        if output.is_relative_to(source) or args.template_sha256 is not None:
            raise RegistryError("GRAPH_TOOL_REPLAY_SCOPE_DENIED")
        replay = Replay(source)
        return run(reader, question, output, replay, session=replay.binding.get("session"))
    return live(reader, question, output, args.ollama_url, args.template_sha256)


def _answer(document, args):
    if args.mode == "runtime":
        return answer.project(document, args.revision, args.mode)
    if args.mode == "callers":
        budget = TraversalBudget(nodes=args.nodes, edges=args.edges, work=args.work)
        return answer.project(document, args.revision, args.mode, seed=args.seed, budget=budget, file=args.file)
    budget = TraversalBudget(depth=args.depth, nodes=args.nodes, edges=args.edges, work=args.work, paths=args.paths)
    return answer.project(document, args.revision, args.mode, seed=args.seed, target=args.target,
                          direction=args.direction, relation=args.relation, budget=budget)
