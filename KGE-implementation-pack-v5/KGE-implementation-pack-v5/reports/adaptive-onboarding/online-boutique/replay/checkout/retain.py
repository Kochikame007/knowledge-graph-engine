import json
from pathlib import Path
import runpy
import sys

script, source, registry, reference = map(Path, sys.argv[1:])
checkout = runpy.run_path(str(script))
root = Path(__file__).resolve().parent
workspace = root / "work"
workspace.mkdir(exist_ok=False)
outcome = checkout["replay"](workspace, source, registry, reference)
store = checkout["RevisionStore"](workspace / "published", checkout["ENTERPRISE"])
graph = store.published(actor="reader", policy=checkout["policy"])
(root / "published-graph.json").write_text(json.dumps(graph, indent=2), encoding="utf-8")
print(json.dumps(outcome, indent=2))
