"""Rebind the four preserved live plans locally and score the published graph offline."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

from kge_v5.evidence import SnapshotReader
from kge_v5.query import GraphQuery
from kge_v5.registry import RegistryError, _digest
from test_adaptive_v1r import EXPECTED, REPO, observed_knowledge
from test_supervised_exchange import SupervisedGuidedTests


BASELINE_DIGEST = "c1f71532fa658f1a65f81294b5e831a9c5631cd4645c8b18a24557fab37edf82"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def replay(directory, original):
    engine_digest = _digest({
        path.as_posix(): sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        for path in Path("kge_v5").rglob("*.py")
    })
    assert (engine_digest == BASELINE_DIGEST) == original
    case = SupervisedGuidedTests()
    changed_fields = []
    try:
        case.start()
        packet = case.run_step()
        for index in range(1, 5):
            recorded_request = read_json(directory / f"packet-{index}.json")["supervisedRequest"]
            request = packet["supervisedRequest"]
            assert set(request) == set(recorded_request)
            changed = [key for key in request if request[key] != recorded_request[key]]
            assert changed == ([] if original else ["instructions"]), changed
            changed_fields.append(changed)
            recorded_reply = read_json(directory / f"reply-{index}.json")
            assert case.source_pin == recorded_reply["exchange"]["commit"]
            assert packet["exchange"]["role"] == recorded_reply["exchange"]["role"]
            packet = case.run_step({"exchange": packet["exchange"], "plan": recorded_reply["plan"]})
        assert packet["state"] == "AWAITING_APPROVAL"
        usage = packet["supervisedUsage"]["session"]
        assert usage["attempts"] == 4 and usage["unreconciledTokens"] == 96000
        proposal = case.store.review(packet["proposalId"], **case.auth)
        row, = proposal["contributions"][REPO]["adaptiveAssessment"]["requirements"]
        assert row["supported"] == 0
        assert row["independentWitnesses"]["passedSourceProof"] == 6
        reasons = [claim["reason"] for claim in row["unverified"]]
        assert reasons == ["NO_INDEPENDENT_WITNESS"] * 6
        try:
            case.store.publish(proposal["id"], actor="publisher", policy=case.policy)
        except RegistryError as error:
            assert error.code == "APPROVAL_REQUIRED"
        else:
            raise AssertionError("Publication succeeded before separate review")
        case.store.approve(proposal["id"], proposal["digest"], actor="reviewer", policy=case.policy)
        case.store.publish(proposal["id"], actor="publisher", policy=case.policy)
        with patch.object(SnapshotReader, "read", side_effect=AssertionError("query read source")) as read:
            graph = case.store.published(actor="reader", policy=case.policy)
            facts = observed_knowledge(graph)
            inventory = GraphQuery(graph, allowed=lambda *_: True).discover("Inventory", kind="InterfaceContract")
            assert facts == set() and inventory["items"] == []
            read.assert_not_called()
        return {"engineDigest": engine_digest, "changedRequestFields": changed_fields,
                "sourceWitnesses": 6, "withheldReasons": reasons, "matched": len(facts & EXPECTED["protobuf"]),
                "expected": len(EXPECTED["protobuf"]), "graphSourceReads": 0, "usage": usage}
    finally:
        case.doCleanups()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture_directory", type=Path)
    parser.add_argument("--original", action="store_true")
    args = parser.parse_args()
    print(json.dumps(replay(args.capture_directory, args.original), indent=2))
