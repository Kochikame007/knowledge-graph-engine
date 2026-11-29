"""Replay persisted CLI workflows and compare governed graph and query output."""

from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


def replay_cli(baseline):
    from test_cli import CliTests

    candidate = Path.cwd()
    execute = subprocess.run
    scenarios = {
        "test_guided_batch_keeps_valid_checkpoints_and_discards_cancelled_work": ("guide", "run"),
        "test_cli_onboards_publishes_refreshes_and_rolls_back": ("knowledge", "publish"),
    }
    for method, checkpoint in scenarios.items():
        root = baseline
        counts = dict.fromkeys((baseline, candidate), 0)
        test = CliTests(method)

        def across_versions(arguments, *args, **kwargs):
            nonlocal root
            if arguments[1:4] != ["-B", "-m", "kge_v5"]:
                return execute(arguments, *args, **kwargs)
            kwargs["cwd"] = root
            kwargs["env"] = {**kwargs.get("env", os.environ), "PYTHONPATH": str(root)}
            result = execute(arguments, *args, **kwargs)
            counts[root] += 1
            if root == baseline and tuple(arguments[9:11]) == checkpoint and result.returncode == 0:
                root = candidate
                if checkpoint == ("knowledge", "publish"):
                    revision = json.loads(result.stdout)["revision"]
                    assert test.cli("operator", "history")[0]["revision"] == revision
                    assert test.cli("reader", "expand", "journey:alpha")["root"]["id"] == "journey:alpha"
            return result

        with patch("test_cli.subprocess.run", new=across_versions):
            result = unittest.TextTestRunner(verbosity=2).run(test)
        assert result.wasSuccessful() and all(counts.values()), method
        print(f"{method}: {counts[baseline]} baseline calls, {counts[candidate]} candidate calls")


def replay_graph(replay, source, registry, reference, output):
    from kge_v5.compiler import canonical_json
    from kge_v5.publication import RevisionStore, _file

    script = runpy.run_path(str(replay))
    with TemporaryDirectory(prefix="kge-package-graph-") as temporary:
        root = Path(temporary)
        result = script["replay"](root, source, registry, reference)
        store = RevisionStore(root / "published", script["ENTERPRISE"])
        for key in ("baselineRevision", "revision"):
            revision = result[key]
            raw = _file(store.directory / "revisions", revision, "rev").read_bytes()
            canonical = canonical_json(store._graph(revision)).encode("utf-8")
            assert raw.replace(b"\r\n", b"\n") == canonical + b"\n"
            output.with_suffix(f".{key}.json").write_bytes(raw)
            print(key, revision, len(raw), sha256(raw).hexdigest())
        assert result["graphSourceReads"] == 0 and result["paymentFactsMatched"] == 6
        output.with_suffix(".query.json").write_bytes(canonical_json(result).encode("utf-8") + b"\n")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    cli = commands.add_parser("cli")
    cli.add_argument("baseline", type=Path)
    graph = commands.add_parser("graph")
    for argument in ("replay", "source", "registry", "reference", "output"):
        graph.add_argument(argument, type=Path)
    args = parser.parse_args()
    if args.command == "cli":
        replay_cli(args.baseline.resolve())
    else:
        replay_graph(args.replay.resolve(), args.source.resolve(), args.registry.resolve(),
                     args.reference.resolve(), args.output.resolve())
