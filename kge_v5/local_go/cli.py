"""Local CLI entry and standalone artifact export."""

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from kge_v5.graph.compiler import canonical_json
from kge_v5.graph.explorer import render_data
from kge_v5.graph.query import TraversalBudget
from kge_v5.local_go import bundle, proof, source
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
    query = actions.add_parser("traverse", help="Follow links using only a bundle")
    query.add_argument("bundle", type=Path)
    query.add_argument("seed")
    query.add_argument("--direction", choices=("incoming", "outgoing", "both"), default="both")
    query.add_argument("--relation", choices=bundle.RELATIONS)
    for key, value in vars(TraversalBudget(depth=1)).items():
        if key != "paths":
            query.add_argument("--" + key, type=int, default=value)
    root.set_defaults(json=True)
    return root


def _output_ready(directory):
    if directory.is_symlink() or directory.exists() and (
            not directory.is_dir() or any(directory.iterdir())):
        raise RegistryError("OUTPUT_NOT_EMPTY")
    if not directory.parent.is_dir():
        raise RegistryError("OUTPUT_PARENT_MISSING")


def _build(args):
    output = args.output.absolute()
    _output_ready(output)
    output = output.resolve()
    go_parser = proof.parser()
    commit, tree, name, go, manifests, skipped, total = source.load_snapshot(
        args.checkout, args.github_url, output, args.commit)
    files, definitions, calls, paths, definition_counts, call_counts, module, field_proofs = proof.analyze(
        go, manifests, skipped, go_parser)
    document, proved, field_witnesses = bundle.build(module or name, commit, files, definitions, calls, field_proofs)
    bundle.validate(document, files=files, proven=proved)
    serialized = (canonical_json(document) + "\n").encode()
    if len(serialized) > bundle.MAX_BUNDLE:
        raise RegistryError("GO_GRAPH_BUDGET_EXCEEDED")
    summary = {"schemaVersion": "1.0", "revision": bundle.revision(document), "snapshot": document["snapshot"],
               "tree": tree, "schemaSha256": bundle.SCHEMA_SHA, "python": sys.version.split()[0],
               "dependencies": proof.DEPENDENCIES, "goGrammarAbi": 15,
               "coverage": {"scope": "bounded_static_go", "fullCallCoverage": False, "trackedEntries": total,
                            "nodeCounts": bundle.counts(document["nodes"], "kind"),
                            "edgeCounts": bundle.counts(document["edges"], "type"),
                            "fileOutcomes": dict(sorted(paths.items())), "definitionOutcomes": dict(definition_counts),
                            "callOutcomes": dict(call_counts),
                            "limits": {"gitEntries": source.MAX_ENTRIES, "blobBytes": source.MAX_BLOB,
                                       "totalBlobBytes": source.MAX_BYTES, "gitMetadataEntries": source.MAX_GIT_METADATA}}}
    if field_witnesses:
        summary["fieldReceiverProofs"] = field_witnesses
    viewer_data = render_data({"bundle": document, "revision": summary["revision"], "tree": tree})
    template = Path(__file__).with_name("viewer.html").read_text(encoding="utf-8")
    with TemporaryDirectory(prefix=".kge-go-", dir=output.parent) as staging:
        ready = Path(staging) / "result"
        ready.mkdir()
        (ready / "bundle.json").write_bytes(serialized)
        (ready / "summary.json").write_bytes((canonical_json(summary) + "\n").encode())
        (ready / "viewer.html").write_text(template.replace("__KGE_GO_DATA__", viewer_data, 1), encoding="utf-8")
        _output_ready(output)
        if output.exists():
            output.rmdir()
        ready.rename(output)
    return {**summary, "artifacts": {key: str(output / filename) for key, filename in
                                     (("bundle", "bundle.json"), ("summary", "summary.json"), ("viewer", "viewer.html"))}}


def run(args):
    if args.action == "build":
        return _build(args)
    with args.bundle.open("rb") as stream:
        data = stream.read(bundle.MAX_BUNDLE + 1)
    if len(data) > bundle.MAX_BUNDLE:
        raise RegistryError("GO_GRAPH_BUDGET_EXCEEDED")

    def unique_object(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("duplicate keys")
        return result

    try:
        document = json.loads(data, object_pairs_hook=unique_object)
    except (ValueError, RecursionError):
        raise RegistryError("INVALID_GO_GRAPH_BUNDLE") from None
    budget = TraversalBudget(depth=args.depth, nodes=args.nodes, edges=args.edges, work=args.work)
    return bundle.traverse(document, args.seed, direction=args.direction, relation=args.relation, budget=budget)
