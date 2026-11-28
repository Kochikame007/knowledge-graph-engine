"""Compare C1 control output and the scale fixture with their archived baselines."""

import argparse
import hashlib
import json
from pathlib import Path


def load(path):
    raw = path.read_bytes()
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def compare_controls(baseline, current):
    if baseline.keys() != current.keys():
        raise ValueError("Control cases differ")
    fields = {"acquisitionObservations", "mechanismFingerprint", "receiptId"}
    comparisons = {}
    for case, actual in current.items():
        previous = baseline[case]
        differences = []
        if "extraction" in actual:
            if "acquisitionObservations" not in actual["extraction"]:
                raise ValueError(f"Missing C1 acquisition records in {case}")
            for field in sorted(fields):
                before = previous["extraction"].pop(field, None)
                after = actual["extraction"].pop(field, None)
                if before != after:
                    differences.append(field)
        if actual != previous:
            raise ValueError(f"Unexpected control difference in {case}")
        comparisons[case] = differences
    return comparisons


def compare_scale(baseline, current):
    for key in ("repositories", "bindings", "canonicalEquivalent"):
        if baseline[key] != current[key]:
            raise ValueError(f"Scale fixture changed {key}")
    fields = ("order", "assessmentBatchSizes", "assessmentInventoryReaders", "assessmentEvidenceReads",
              "graphRevision", "graphBytes", "pins", "reusedCompletedAtRestart")
    for before, after in zip(baseline["runs"], current["runs"], strict=True):
        if any(before[key] != after[key] for key in fields):
            raise ValueError(f"Scale fixture changed governed results for {after['order']}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("capture", type=Path)
    parser.add_argument("scale", type=Path)
    args = parser.parse_args()
    reports = Path(__file__).resolve().parent.parent
    baseline, baseline_hash = load(reports / "ar03-br" / "final-equivalence.json")
    current, current_hash = load(args.capture)
    scale_before, _ = load(reports / "ar03-s" / "enterprise-scale.json")
    scale_after, _ = load(args.scale)
    result = {"baselineControlSha256": baseline_hash, "currentControlSha256": current_hash,
              "controls": compare_controls(baseline, current)}
    compare_scale(scale_before, scale_after)
    print(json.dumps({**result, "scaleMatched": True}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
