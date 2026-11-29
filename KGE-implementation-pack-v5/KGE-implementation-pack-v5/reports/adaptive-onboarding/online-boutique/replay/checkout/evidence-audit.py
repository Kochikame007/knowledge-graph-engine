"""Check missing, stale and revoked evidence using the retained governed workspace."""
import json
from pathlib import Path
import runpy
import sys
from unittest.mock import patch
from kge_v5.evidence import EvidenceRegistry, SnapshotReader
from kge_v5.onboarding import SourceOnboarding
from kge_v5.registry import RegistryError

root = Path(__file__).resolve().parent
work = root / "work"
replay = runpy.run_path(sys.argv[1])
outcome = json.loads((root / "replay.json").read_text(encoding="utf-8"))
anchor, = [cite for cite in outcome["citations"] if cite["path"].endswith("/main.go") and cite["startLine"] is not None]
proposals = [json.loads(path.read_text(encoding="utf-8"))["proposal"]
             for path in (work / "source" / "approvals").glob("*.json")]
active, = [proposal for proposal in proposals if proposal["registry_revision"] == outcome["registryRevision"]]
onboard = SourceOnboarding(work / "knowledge", work / "source", replay["ENTERPRISE"])
scope, binding = onboard.resume("source:" + active["digest"], **replay["AUTH"])
allowed = True

def policy(actor, operation, subject):
    return (allowed or operation != "read_local_source") and replay["policy"](actor, operation, subject)

reader = SnapshotReader(work / "knowledge", scope, binding, actor="operator", policy=policy)
registry = EvidenceRegistry()
assert registry.verify(reader, anchor)
cases = [
    ("staleSnapshot", {**anchor, "snapshotId": "snap:" + "0" * 64}, "EVIDENCE_CHANGED"),
    ("absentPinnedPath", {**anchor, "path": "src/checkoutservice/absent-qe.go"}, "EVIDENCE_MISSING"),
    ("revokedRead", anchor, "ACCESS_DENIED"),
]
observed = {}
with patch("kge_v5.evidence._git", side_effect=AssertionError("rejected evidence reached Git")) as git:
    for name, citation, expected in cases:
        allowed = name != "revokedRead"
        try:
            registry.verify(reader, citation)
        except RegistryError as error:
            assert error.code == expected, (name, error.code)
            observed[name] = error.code
        else:
            raise AssertionError(f"{name} passed")
    assert git.call_count == 0
print(json.dumps(observed, indent=2))
