"""Recompute comparable BENCH-02 scores and check the legacy schema scorer."""

import argparse
from copy import deepcopy
from functools import lru_cache
import json
from pathlib import Path
import runpy
import subprocess


BENCHMARK = Path(__file__).resolve().parents[1] / "bench-02"
MODES = ("deterministic", "combined", "adaptive", "declarative")


def load(path):
    return json.loads(path.read_bytes())


def run(checkout, artifacts, modes):
    score = runpy.run_path(str(BENCHMARK / "score.py"))["score"]
    reference = load(BENCHMARK / "reference-graph.json")
    pin = reference["sourcePin"]

    @lru_cache(maxsize=None)
    def blob(path):
        data = subprocess.check_output(["git", "-C", str(checkout), "show", f"{pin}:{path}"])
        return data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")

    results = {}
    for mode in modes:
        directory = artifacts / mode
        result = load(directory / "result.json")
        if result["status"] != "PUBLISHED":
            results[mode] = {"status": result["status"], "blockers": result["blockers"]}
            continue
        graph = load(directory / "published-graph.json")
        contribution = load(directory / "contribution.json")
        results[mode] = score(graph, result, contribution, reference, blob)
        if mode != "deterministic" or "DataContract" not in results[mode]["unsupportedGraphKinds"]:
            continue

        # This is a scorer input mutation only. It never passes through KGE or publication.
        probe = deepcopy(graph)
        probe["concepts"]["qa:charge-request"] = {"kind": "DataContract", "name": "ChargeRequest",
                                                  "ownerId": result["repo"]}
        mutated = score(probe, result, contribution, reference, blob)
        results["schemaRecognitionProbe"] = {
            "baselineDataContracts": results[mode]["graph"]["conceptKinds"].get("DataContract", 0),
            "mutatedDataContracts": mutated["graph"]["conceptKinds"]["DataContract"],
            "baselineSchemaLayerMatches": results[mode]["layers"]["L4"]["correct"],
            "mutatedSchemaLayerMatches": mutated["layers"]["L4"]["correct"],
        }
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("artifacts", type=Path, nargs="?", default=BENCHMARK)
    parser.add_argument("--mode", choices=MODES, action="append")
    options = parser.parse_args()
    print(json.dumps(run(options.checkout.resolve(), options.artifacts.resolve(), options.mode or MODES), indent=2))


if __name__ == "__main__":
    main()
