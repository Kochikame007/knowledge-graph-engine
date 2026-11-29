# INT-02 supervised adaptive exchange

**Developer candidate for independent offline QE.** Implementation base `1b76c87a4c9169bdb8abb517c644639b49f8e2e9`. The existing guided adaptive checkpoint can pause for a one-time operator response and resume through ordinary planning, source tools, independent verification, reconciliation and publication. The supervised path uses neither an automated model adapter nor a relay service. [Approved handoff](../../../tasks/INT-02-codex-cli-provider.md#active-developer-handoff--supervised-adaptive-exchange)

## Configure and exercise the opt-in path

Use an adaptive guided manifest with one explicitly pinned source and reviewed knowledge requirements. Add a `supervisedExchange` object with these fields.

- `repositoryId` and `commit` match the manifest source and approved source scope.
- `paths` contains exact approved paths in that pin. Tool access and feedback use that allowlist. The interactive actions are `list`, `read`, `search` and `metadata`.
- `destinations` maps `generation` and `verification` to two distinct approved destination identifiers. Each role starts with its own request and feedback. KGE sends neither the generation draft nor its tool feedback to the verifier.
- `expiresAt` is the approved session expiry as an integer UTC epoch timestamp in seconds. Each issued request expires at the earlier of that time and 15 minutes from issuance. Waiting for an operator consumes wall-clock expiry, while the guided runtime still enforces its existing active investigation limits.

The mode selects profile `supervised`. The deployment policy must grant `supervise_exchange` on `(enterpriseId, repositoryId, commit, profileDigest)` for this exact configuration. Compute the digest using `profile_digest(validate_profile(manifest["supervisedExchange"]))` from `kge_v5.supervised_exchange`. Keep the existing guided, source scope, acquisition, verification and per-destination egress grants. Confirm the fixture, paths and role destinations with the Architect and Owner before any live relay.

Use the normal `guide start --manifest` and `guide preflight` commands. In the offline synthetic exercise, `guide run SESSION PLAN_DIGEST` returns `WAITING_FOR_RESPONSE`, `exchange` (the binding metadata) and `supervisedRequest` (the exact KGE-issued role input). A restart can retrieve the same outstanding packet via the same run command. `guide status` returns audit metadata without the request body. Retrieving the packet does not issue another attempt. For the synthetic reply, write a strict JSON object with exactly `exchange` copied unchanged and `plan` holding the role's declarative response, then use `guide run SESSION PLAN_DIGEST --response-file REPLY.json`. Follow the ordinary knowledge approval and publish commands after the guided job stages its proposal.

## Enforcement and limitations

- KGE atomically checkpoints each reservation and exact request before returning it. The binding covers session, enterprise, repository, commit, role, destination, attempt, expiry, scope and request. Resume checks it against the outstanding request, reruns readiness and rechecks authorization, pin and expiry. KGE records consumption before plan validation or any source tool action. A crash after consumption cannot replay the response. A matching malformed plan consumes the attempt and stops the job. Unmatched envelopes perform no tool actions and leave the outstanding request for its original response.
- The budget permits two issued attempts per role and four total with zero automatic retries. Each attempt reserves 24,000 tokens in the audit, with at most 16 KiB of UTF-8 source excerpts per request and 64 KiB across the session, including repeated feedback. The existing request and plan bounds also apply. Trusted Python hosts can pass independent `ReportedUsage` as `trusted_usage`. The operator-response file supplies only the plan and binding, so CLI attempts retain an unknown measurement and unreconciled reservation. These measured and reserved figures do not impose a spending limit. The automated fixture still holds on unavailable trusted usage.
- KGE verifies the response binding provided by the operator. The manual exchange does not independently authenticate a copied chat reply or observe manual resends outside KGE. The operator must use the single approved destination for that role and relay each packet once. The durable local guided checkpoint contains the pending request and source feedback needed for recovery. Treat the checkpoint and any exported request as scoped source material. No live authentication, relay, inference, source egress, workflow dispatch or push was used for this candidate.

## Offline reproduction

Run from an exact checkout of the local candidate on Windows with Python 3.14.

```powershell
$env:GIT_CONFIG_COUNT = '0'
$env:PYTHONPATH = 'tests/v5'
python -B -m unittest test_supervised_exchange -v
python -B -m unittest test_model_codex test_fixture_qualification test_adaptive_planning test_adaptive_guided test_adaptive_v1r -q
Get-ChildItem tests/v5/test*.py | Sort-Object Name | ForEach-Object {
    python -B -m unittest $_.BaseName -q
    if ($LASTEXITCODE -ne 0) { throw "Regression failed in $($_.BaseName)" }
}
```

The synthetic Protobuf transcript checks restart, independent requests, four audited attempts and graph-only retrieval after separate review and publication. It records 13,725 trusted tokens on one attempt and 72,000 unreconciled reservation tokens on the other three. The negative controls cover mistaken role, destination, binding and pin, stale concurrent callers, replay, malformed plans and JSON, expiry, revoked authority, and interruption after consumption. The graph-only check expects ten exact semantic facts from the reference oracle, which is kept outside the exchanges.

**Developer results.** All 232 offline V5 tests passed across 36 modules, including the 13 supervised controls and the 50-repository scale test. The isolated CLI and scale modules exceeded the initial 120-second module timeout and passed when run separately in 203.773 and 184.360 seconds respectively. The managed task sandbox rejected the existing test's temporary junction creation. The complete `test_source` module passed all 10 tests in the regular Windows host context. The automated direct and guided Codex source guards both returned `MODEL_SOURCE_ISOLATION_UNVERIFIED` before transport.

## Packet protection and blind verification correction

Correction base `b4da26bdd13be3c994acebe326ddbf43eb8513a4`. Supervised issue now validates the exact packet before reservation and stores a digest of the protected-value set with the waiting packet. First disclosure, retrieval and response consumption compare that saved digest with current protection and validate the waiting body before use. An invalidated packet returns `ADAPTIVE_CHECKPOINT_STALE` without disclosing its body or reserving another attempt. A packet already saved when protection changes retains its original reservation. Newly built content denied by unchanged protection incurs no reservation. Existing status output continues to omit the request body. A pre-correction waiting packet has no separate protection digest and fails closed. A corrected packet recovers identically across restart when protection is unchanged. [Approved correction](../../../tasks/INT-02-codex-cli-provider.md#architect-disposition-and-correction-handoff--supervised-exchange)

The supervised verification request now includes `requirement.samplePaths` from the approved paths visible to its own snapshot reader and investigation tools. It has no excerpts in its initial feedback. The verifier can read those paths on its first exchange and submit source-backed witnesses on its second. The path list comes from the verifier's authorized scope. The fixture oracle, generation claims and generation feedback stay outside that request. The scripted control also adds a real tracked path outside the allowlist and confirms that the path is absent from the verification request and denied as a tool argument. Existing authority, usage, budgets and publication checks govern both roles.

Run the two focused test commands above on this correction. For direct comparison with QE's original finding, use `PYTHONPATH=.;tests/v5` from the pinned checkout and run `python -B <scratch-path>/redaction-retrieval.py` and `python -B <scratch-path>/lifecycle-qe.py positive` from the existing `demo-output/ise` evidence. Developer replay reproduced the historical disclosure on the parent. On the correction, both retrieval and consumption returned `ADAPTIVE_CHECKPOINT_STALE` with zero canary disclosure. The positive replay verified four attempts, one 13,725-token measurement, three reservations totaling 72,000 unreconciled tokens and all ten expected facts in the published graph with zero query-time source reads.

For the blind replay, use the first verification packet's `requirement.samplePaths` to build reads immediately, then use only its second packet's own feedback to submit witnesses. The Developer packet-only trace reached governed publication and a graph-only lookup in four total exchanges. The original `blind` scratch script asserts the historical missing-path failure and needs this incremental expectation and trace change. The dedicated suite covers the fresh-disclosure boundary, denied redisclosure and consumption, stable restart, packet-only paths and the actual out-of-allowlist file. The 232-test full baseline above belongs to the parent. No live relay or automated qualification is authorized by this evidence.

**Correction results.** All 16 supervised tests and all 36 focused provider, fixture and adaptive regressions passed on Windows with Python 3.14. The normalized production Python digest from the QE replay was `c1f71532fa658f1a65f81294b5e831a9c5631cd4645c8b18a24557fab37edf82`.
