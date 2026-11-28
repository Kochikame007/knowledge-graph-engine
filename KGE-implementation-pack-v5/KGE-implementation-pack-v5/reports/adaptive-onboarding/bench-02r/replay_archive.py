"""Read-only parity replay of the archived BENCH-02 scoring implementation."""
from argparse import ArgumentParser
from functools import lru_cache
import json
from pathlib import Path
import runpy
import subprocess

from compare import compare, load


ARCHIVE = Path(__file__).resolve().parent.with_name("bench-02")


def replay(checkout):
    reference = load(ARCHIVE / "reference-graph.json")
    head = subprocess.check_output(["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip()
    if head != reference["sourcePin"]:
        raise ValueError("Checkout HEAD must match the archived reference pin.")

    @lru_cache(maxsize=None)
    def blob(path):
        return subprocess.check_output(["git", "-C", str(checkout), "show", f"{reference['sourcePin']}:{path}"]
                                       ).decode().replace("\r\n", "\n").replace("\r", "\n")

    historic = runpy.run_path(str(ARCHIVE / "score.py"))["score"]
    recorded = load(ARCHIVE / "scores.json")["modes"]
    evidence = {}
    for mode in ("deterministic", "declarative"):
        folder = ARCHIVE / mode
        graph, result, contribution = (load(folder / name) for name in
                                       ("published-graph.json", "result.json", "contribution.json"))
        previous = historic(graph, result, contribution, reference, blob)
        if any(recorded[mode][key] != value for key, value in previous.items()):
            raise AssertionError(f"{mode}: archived scoring fields changed")
        matches = sum(layer["correct"] for layer in previous["layers"].values())
        if matches != 79 or len(reference["assertions"]) != 376:
            raise AssertionError("Expected archived 79/376 structural facts.")
        report = compare(graph, reference, archive_result=result)
        evidence[mode] = {"historicalParity": True, "historicalMatches": matches,
                          "historicalReference": len(reference["assertions"]), "graphRevision": graph["revision"],
                          "semanticFamilies": {name: {kind: len(rows) if isinstance(rows, list) else rows
                                                     for kind, rows in values.items()}
                                               for name, values in report["families"].items()}}
    return {"sourcePin": reference["sourcePin"], "modes": evidence}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    print(json.dumps(replay(parser.parse_args().checkout.resolve(strict=True)), indent=2, sort_keys=True))
