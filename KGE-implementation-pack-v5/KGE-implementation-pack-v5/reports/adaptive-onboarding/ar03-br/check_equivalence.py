"""Verify that the AR03-BR capture differs only in extraction audit metadata."""

import json
from pathlib import Path
import sys


def main(current_path=None):
    location = Path(__file__).resolve().parent
    source = Path(current_path) if current_path else location / "final-equivalence.json"
    current = json.loads(source.read_text(encoding="utf-8"))
    baseline = json.loads((location.parent / "ar03-b" / "final-equivalence.json").read_text(encoding="utf-8"))
    fields = ("correlationCoverage", "mechanismFingerprint", "receiptId")
    assert current.keys() == baseline.keys()
    for case, capture in current.items():
        if "extraction" in capture:
            assert {"correlationCoverage", "mechanismFingerprint"} <= capture["extraction"].keys()
            for field in fields:
                capture["extraction"].pop(field, None)
                baseline[case]["extraction"].pop(field, None)
        assert capture == baseline[case], case
    print(f"Matched {len(current)} controls outside extraction audit metadata and receipt IDs.")


if __name__ == "__main__":
    main(*sys.argv[1:])
