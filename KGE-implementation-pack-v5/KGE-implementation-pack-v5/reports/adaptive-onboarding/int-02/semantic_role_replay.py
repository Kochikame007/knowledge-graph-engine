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
NESTED_REFERENCE_BASELINE_DIGEST = "d04fa54b03df1f29225ba48297ecdefa0d578c0986e6a0d3fe6bbb746aa64879"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def replay(directory, original, nested_reference=False):
    engine_digest = _digest({
        path.as_posix(): sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        for path in Path("kge_v5").rglob("*.py")
    })
    baseline = NESTED_REFERENCE_BASELINE_DIGEST if nested_reference else BASELINE_DIGEST
    assert (engine_digest == baseline) == original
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
            expected_fields = ["semanticKinds", "instructions"] if nested_reference else ["instructions"]
            assert changed == ([] if original else expected_fields), changed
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
        independent = row["independentWitnesses"]
        source_witnesses = independent["passedSourceProof"]
        if nested_reference:
            assert row["supported"] == source_witnesses == 4
            reasons = [claim["reason"] for claim in row["rejections"]]
            assert reasons == ["INVALID_SEMANTIC_ATTRIBUTES"] * 2
            assert [claim["reason"] for claim in independent["rejections"]] == reasons
        else:
            assert row["supported"] == 0 and source_witnesses == 6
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
            if nested_reference:
                assert facts == {fact for fact in EXPECTED["protobuf"] if fact[0] in {"interface", "schema"}}
                assert [item["name"] for item in inventory["items"]] == ["Inventory"]
            else:
                assert facts == set() and inventory["items"] == []
            read.assert_not_called()
        return {"engineDigest": engine_digest, "changedRequestFields": changed_fields,
                "sourceWitnesses": source_witnesses, "withheldReasons": reasons,
                "matched": len(facts & EXPECTED["protobuf"]),
                "expected": len(EXPECTED["protobuf"]), "graphSourceReads": 0, "usage": usage}
    finally:
        case.doCleanups()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture_directory", type=Path)
    parser.add_argument("--original", action="store_true")
    parser.add_argument("--nested-reference", action="store_true")
    args = parser.parse_args()
    print(json.dumps(replay(args.capture_directory, args.original, args.nested_reference), indent=2))
