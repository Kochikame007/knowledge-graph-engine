"""Integrity records in trusted host storage, outside agent-controlled data."""

from pathlib import Path

from kge_v5.sources.registry import RegistryError, _digest


VERSION = 1


def candidate_digest(candidate):
    return _digest({"schemaVersion": VERSION, "candidate": {
        key: candidate[key] for key in ("kind", "repositoryId", "fact", "evidenceIds")
    }})


def evidence_digest(candidate, evidence, repository, snapshot):
    ids = candidate["evidenceIds"]
    if (not isinstance(ids, list) or not ids or any(not isinstance(key, str) for key in ids)
            or ids != sorted(set(ids))):
        raise RegistryError("VERIFICATION_MISMATCH")
    records = [evidence.get(key) for key in ids]
    if any(not isinstance(item, dict) or item.get("id") != key
           or item.get("repositoryId") != repository or item.get("snapshotId") != snapshot
           or item.get("kind") != "SOURCE_CODE" or item.get("verification") != "EVIDENCE_CHECKED"
           for key, item in zip(ids, records)):
        raise RegistryError("VERIFICATION_MISMATCH")
    return _digest({"schemaVersion": VERSION, "evidence": records})


class VerificationLedger:
    """The engine writes here. Agents get source data and return observations only."""

    def __init__(self, directory, enterprise):
        self.directory = Path(directory)
        self.enterprise = enterprise

    def _record(self, namespace, payload):
        from kge_v5.graph.publication import _file, _immutable, _locked

        record = {"schemaVersion": VERSION, "enterpriseId": self.enterprise, **payload}
        key = namespace + ":" + _digest(record)
        with _locked(self.directory, "verification.lock"):
            _immutable(_file(self.directory / namespace, key, namespace), record)
        return key

    def _get(self, namespace, key):
        from kge_v5.graph.publication import _file, _read

        try:
            record = _read(_file(self.directory / namespace, key, namespace), missing="VERIFICATION_REQUIRED")
        except RegistryError as error:
            if error.code != "INVALID_ID":
                raise
            raise RegistryError("VERIFICATION_REQUIRED") from None
        if (not isinstance(record, dict) or record.get("enterpriseId") != self.enterprise
                or record.get("schemaVersion") != VERSION or key != namespace + ":" + _digest(record)):
            raise RegistryError("VERIFICATION_MISMATCH")
        return record

    def check_review(self, reviewed, repository, snapshot):
        """Validate a complete engine-issued run before using any model facts."""
        if (not isinstance(reviewed, dict) or reviewed.get("repositoryId") != repository
                or reviewed.get("snapshotId") != snapshot):
            raise RegistryError("VERIFICATION_MISMATCH")
        key = reviewed.get("receiptId")
        receipt = self._get("review", key)
        if receipt.get("reviewDigest") != _digest({name: value for name, value in reviewed.items()
                                                   if name != "receiptId"}):
            raise RegistryError("VERIFICATION_MISMATCH")
        if (receipt.get("repositoryId") != repository or receipt.get("snapshotId") != snapshot
                or receipt.get("generatorIdentity") == receipt.get("verifierIdentity")):
            raise RegistryError("VERIFICATION_MISMATCH")
        for candidate, record in zip(reviewed["candidates"], reviewed["verification"], strict=True):
            digest = candidate_digest(candidate)
            if (candidate["repositoryId"] != repository or candidate["id"] != "candidate:" + digest
                    or record["candidateDigest"] != digest or record["candidateId"] != candidate["id"]
                    or record["evidenceSetDigest"] != evidence_digest(candidate, reviewed["evidence"], repository, snapshot)
                    or record["outcome"] == "supported" and not record.get("witnesses")):
                raise RegistryError("VERIFICATION_MISMATCH")
        return receipt

    def _seal_contribution(self, contribution):
        payload = {key: value for key, value in contribution.items() if key != "attestation"}
        payload["attestation"] = self._record("contribution", {"payloadDigest": _digest(payload)})
        return payload

    def check_semantic_review(self, reviewed, repository, snapshot):
        """Ensure a semantic interpretation came from the scoped independent review."""
        if (not isinstance(reviewed, dict) or reviewed.get("semanticSchema") != 1
                or reviewed.get("repositoryId") != repository
                or reviewed.get("snapshotId") != snapshot or reviewed.get("producer") == reviewed.get("verifier")):
            raise RegistryError("VERIFICATION_MISMATCH")
        receipt = self._get("semantic-review", reviewed.get("receiptId"))
        extraction_id = reviewed.get("extractionReceiptId")
        extraction = self._get("extraction", extraction_id)
        if (receipt.get("repositoryId") != repository or receipt.get("snapshotId") != snapshot
                or extraction.get("repositoryId") != repository or extraction.get("snapshotId") != snapshot
                or receipt.get("extractionReceiptId") != extraction_id
                or receipt.get("reviewDigest") != _digest({key: value for key, value in reviewed.items()
                                                            if key != "receiptId"})):
            raise RegistryError("VERIFICATION_MISMATCH")
        return receipt

    def check_contribution(self, contribution):
        record = self._get("contribution", contribution.get("attestation"))
        if record.get("payloadDigest") != _digest({
            key: value for key, value in contribution.items() if key != "attestation"
        }):
            raise RegistryError("VERIFICATION_MISMATCH")
        for review in contribution.get("verificationAudit", []):
            self.check_review(review, contribution["repositoryId"], review["snapshotId"])
        if review := contribution.get("semanticReview"):
            self.check_semantic_review(review, contribution["repositoryId"], contribution["snapshotId"])
            if review["extractionReceiptId"] not in contribution["extractionReceipts"]:
                raise RegistryError("VERIFICATION_MISMATCH")
        for key in contribution["extractionReceipts"]:
            if self._get("extraction", key).get("repositoryId") != contribution["repositoryId"]:
                raise RegistryError("VERIFICATION_MISMATCH")
        proof = contribution.get("guidedHttpProof", {})
        if proof.get("mode") == "native-operator-reviewed":
            approval = self._get("native-call-approval", proof.get("selectionApproval"))
            request = self._get("native-call-request", proof.get("selectionRequest"))
            selected = [row for row in request["candidates"] if row["id"] == approval["candidateId"]]
            invocations = [edge for edge in contribution["assertions"] if edge.get("angularHttpCaller") == 1]
            if (approval["requestId"] != proof["selectionRequest"] or approval["reviewedBy"] == request["operator"]
                    or len(selected) != 1 or len(invocations) != 1
                    or selected[0]["evidenceIds"] != sorted(invocations[0]["evidenceIds"])
                    or selected[0]["selectedCall"] != proof["selectedCall"]
                    or selected[0]["mapping"] != proof["selectionMapping"]
                    or request["profileDigest"] != proof["profileDigest"]
                    or proof["selectedCall"]["snapshotId"] != contribution["snapshotId"]):
                raise RegistryError("VERIFICATION_MISMATCH")

    def _attest_extraction(self, extraction, scope):
        return self._record("extraction", {
            "repositoryId": scope.repository_id, "commit": scope.commit,
            "registryRevision": scope.registry_revision, "snapshotId": extraction["snapshotId"],
            "payloadDigest": _digest(extraction),
        })

    def check_extraction(self, extraction, repository):
        record = self._get("extraction", extraction.get("receiptId"))
        if record.get("repositoryId") != repository or record.get("payloadDigest") != _digest({
            key: value for key, value in extraction.items() if key != "receiptId"
        }):
            raise RegistryError("VERIFICATION_MISMATCH")
        return record
