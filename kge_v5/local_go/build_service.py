"""Build pinned Go artifacts and render the adapter's offline viewer."""

import re
import sys
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from kge_v5.graph.compiler import canonical_json
from kge_v5.graph.explorer import render_data
from kge_v5.local.artifacts import require_empty_output
from kge_v5.sources.registry import RegistryError

from . import build_profile, bundle, coverage, declarations, proof, source, topology, viewer_preview


def build(args, *, pinned=None, repository_name=None, module_hint=None):
    output = args.output.absolute()
    require_empty_output(output)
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
    viewer = render_viewer(viewer_payload)
    with TemporaryDirectory(prefix=".kge-go-", dir=output.parent) as staging:
        ready = Path(staging) / "result"
        ready.mkdir()
        (ready / "bundle.json").write_bytes(serialized)
        (ready / "declarations.json").write_bytes((canonical_json(addition) + "\n").encode())
        if "topology" in artifacts:
            (ready / artifacts["topology"]).write_bytes((canonical_json(application) + "\n").encode())
        (ready / "summary.json").write_bytes((canonical_json(summary) + "\n").encode())
        (ready / "viewer.html").write_text(viewer, encoding="utf-8")
        require_empty_output(output)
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


def render_viewer(payload, *, static_preview=None):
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
