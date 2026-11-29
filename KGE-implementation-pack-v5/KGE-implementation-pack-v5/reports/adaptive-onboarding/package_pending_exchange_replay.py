"""Seed and resume synthetic pending exchanges across two engine checkouts."""

from argparse import ArgumentParser
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from kge_v5.fixture_qualification import ReportedUsage

import test_adaptive_v1r as fixture
from test_supervised_exchange import SupervisedGuidedTests, action


def seed(root, role):
    root.mkdir()
    test = SupervisedGuidedTests()
    with patch.object(fixture, "TemporaryDirectory",
                      return_value=SimpleNamespace(name=str(root), cleanup=lambda: None)):
        test.start(extra_path=True)
    packet = test.run_step()
    if role == "verification":
        acquired = test.run_step(test.reads(packet))
        packet = test.run_step(test.response(acquired, status="SUBMIT"), usage=ReportedUsage(13700, 25, 7, 3))
    assert packet["state"] == "WAITING_FOR_RESPONSE"
    assert packet["exchange"]["role"] == role
    (root / "replay.json").write_text(json.dumps({
        "sourcePin": test.source_pin, "configuration": test.configuration,
        "sessionId": test.session_id, "planDigest": test.ready["planDigest"], "packet": packet,
    }), encoding="utf-8")


def resume(root, role):
    record = json.loads((root / "replay.json").read_text(encoding="utf-8"))
    test = SupervisedGuidedTests()
    test.root = root
    test.workspace = root / "knowledge"
    test.source = root / "source"
    test.source_pin = record["sourcePin"]
    test.configuration = record["configuration"]
    test.session_id = record["sessionId"]
    test.ready = {"planDigest": record["planDigest"]}
    test.revoked = False
    test.verifier_egress = True
    test.auth = {"actor": "operator", "policy": test.policy}
    test.reopen()
    packet = test.run_step()
    assert packet == record["packet"]
    if role == "generation":
        with patch.object(test, "start"):
            test.test_restart_four_attempts_through_independent_publication()
        return
    assert packet["exchange"]["role"] == "verification"
    assert packet["supervisedRequest"]["feedback"] == []
    paths = packet["supervisedRequest"]["requirement"]["samplePaths"]
    assert paths == sorted(test.configuration["paths"])
    observed = test.run_step(test.response(packet, actions=[action("read", path=path) for path in paths]))
    staged = test.run_step(test.response(observed, status="SUBMIT"))
    assert staged["state"] == "AWAITING_APPROVAL"
    attempts = staged["supervisedUsage"]["attempts"]
    assert [attempt["role"] for attempt in attempts] == ["generation", "generation", "verification", "verification"]
    assert all(attempt["outcome"] == "ACCEPTED" for attempt in attempts)
    assert staged["supervisedUsage"]["session"]["reportedTokens"] == 13725
    assert staged["supervisedUsage"]["session"]["unreconciledTokens"] == 72000
    proposal = test.store.review(staged["proposalId"], **test.auth)
    test.store.approve(proposal["id"], proposal["digest"], actor="reviewer", policy=test.policy)
    test.store.publish(proposal["id"], actor="publisher", policy=test.policy)
    graph = test.store.published(actor="reader", policy=test.policy)
    assert fixture.observed_knowledge(graph) == fixture.EXPECTED["protobuf"]


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("seed", "resume"))
    parser.add_argument("state", type=Path)
    args = parser.parse_args()
    step = seed if args.phase == "seed" else resume
    for role in ("generation", "verification"):
        step(args.state.resolve() / role, role)
        print(f"{args.phase} {role}: OK")
