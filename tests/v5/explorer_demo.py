"""Write a self-contained offline explorer for the synthetic release fixture."""

from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from kge_v5.graph.explorer import explorer_payload, render_explorer
from test_end_to_end import evaluate_fixture


def export_demo(destination):
    with tempfile.TemporaryDirectory() as directory:
        report = evaluate_fixture(Path(directory).resolve())
    payload = explorer_payload(report["graph"], ["journey:switch", "journey:shared"],
                               allowed=lambda *_: True, trace_kind="synthetic",
                               trace=report["context"]["paths"][0]["assertionIds"])
    with destination.open("x", encoding="utf-8") as output:
        output.write(render_explorer(payload))


if __name__ == "__main__":
    export_demo(Path(sys.argv[1]))
