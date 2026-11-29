"""Local-only controls for the supervised relay candidate."""

from copy import deepcopy
from hashlib import sha256
import unittest
from unittest.mock import Mock

from kge_v5.providers.supervised_exchange import (
    ExchangeWaiting, LIVE_DESTINATIONS, LIVE_VERSION, WIRE_BYTES, SupervisedExchange, validate_profile,
)
from kge_v5.providers.supervised_relay import canonical_reply, claim_send, outgoing_message
from kge_v5.sources.registry import RegistryError
import test_offline_qualification


class SupervisedRelayTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_offline_qualification.OfflineQualificationTests()
        self.fixture.setUp()
        self.configuration = {**self.fixture.configuration, "version": LIVE_VERSION,
                              "destinations": LIVE_DESTINATIONS}
        self.digest = "a" * 64
        self.approval = {"sessionId": self.fixture.SESSION_ID, "notBefore": 0,
                         "expiresAt": self.configuration["expiresAt"], "framing": "",
                         "chatIds": {"generation": "dummy:generation", "verification": "dummy:verification"}}

    def issue(self, **request_data):
        state = {}
        exchange = SupervisedExchange(self.configuration, state, self.fixture.SESSION_ID,
                                      self.fixture.scope.enterprise, None, None, Mock(), (),
                                      relay_authorize=Mock(), relay_accept=Mock(), relay_digest=self.digest)
        request = {**self.fixture.request(), **request_data}
        with self.assertRaises(ExchangeWaiting):
            exchange.issue("generation", "fixture-binding", request, Mock())
        return state["supervisedUsage"]

    def claim(self, ledger, approval=None):
        approval = approval or self.approval
        wire = outgoing_message(approval["framing"], ledger["waiting"])
        return claim_send(self.configuration, ledger, approval, self.digest, chat_id="dummy:generation", message=wire)

    def test_distinct_profile_rejects_other_scope_and_has_no_untrusted_default_authority(self):
        with self.assertRaisesRegex(RegistryError, "INVALID_SUPERVISED_PROFILE"):
            validate_profile(self.configuration)
        with self.assertRaisesRegex(RegistryError, "SUPERVISED_APPROVAL_REQUIRED"):
            SupervisedExchange(self.configuration, {}, self.fixture.SESSION_ID, self.fixture.scope.enterprise,
                               None, None, Mock(), ())

    def test_wire_ceiling_applies_to_full_message_with_and_without_framing(self):
        minimal = self.issue(padding="")
        size = len(outgoing_message("", minimal["waiting"]))
        record = self.issue(padding="x" * (WIRE_BYTES - size))
        self.assertEqual(self.claim(deepcopy(record))["messageBytes"], WIRE_BYTES)
        with self.assertRaisesRegex(RegistryError, "BUDGET_EXCEEDED"):
            self.claim(deepcopy(record), {**self.approval, "framing": "a"})
        record = self.issue(padding="x" * (WIRE_BYTES - size - 2))
        self.assertEqual(self.claim(record, {**self.approval, "framing": "a"})["messageBytes"], WIRE_BYTES)

    def test_claim_body_hash_is_exact_and_missing_saved_claim_fails_closed(self):
        record = self.issue()
        claim = self.claim(record)
        self.assertEqual(claim["messageDigest"], sha256(outgoing_message("", record["waiting"])).hexdigest())
        self.assertEqual(claim["messageBytes"], len(canonical_reply({
            "exchange": record["waiting"]["exchange"], "supervisedRequest": record["waiting"]["request"]})))
        with self.assertRaisesRegex(RegistryError, "SUPERVISED_SEND_ALREADY_CLAIMED"):
            self.claim(record)
        record["relay"]["claims"].clear()
        with self.assertRaisesRegex(RegistryError, "ADAPTIVE_CHECKPOINT_STALE"):
            self.claim(record)
