# Independent BENCH-02R bounded offline qualification

## Disposition

Recommend **holding offline profile acceptance** at `fa2ceea44bba0aff35b2e18dd411668bdb7dd352`. The intact three-route replay reproduced the expected graph, accounting and denials. A damaged pending checkpoint can still disclose the exact packet without its matching reservation and apply its response to an older attempt. Live readiness remains held. QE used a frozen Git archive on Windows with Python 3.12.14. Evidence commit `c0ad8a714153edf98a5fb8df6394db0c1465cd96` has the same engine and tests.

## Pending reservation integrity

The offline packet integrity check covers the profile, envelope, binding and request body. It accepts the packet when the matching pending attempt row is absent or its reservation and excerpt counters differ. The consumption path uses the final ledger row without first confirming that it is the reservation for the pending envelope.

- The intact synthetic second packet was retrieved with two attempts and 48,000 reserved tokens. Its feedback contained a two-byte synthetic excerpt.
- Removing only the second reservation preserved the original envelope and packet. Retrieval still returned the excerpt with one ledger attempt and 24,000 total reserved tokens. Leaving the row and zeroing its reservation and excerpt counter also returned the excerpt. Both retrievals ran through the guided packet method against freshly persisted synthetic state and used zero source reads.
- Consuming the second packet's response with only the first reservation remaining returned success and changed the first attempt's response digest. With the second row present and its counters changed, consumption also succeeded and left the reservation undercounted.
- Changing the stored packet body itself returned `ADAPTIVE_CHECKPOINT_STALE`. The defect requires an inconsistent persisted checkpoint. The ordinary wrong-role, wrong-destination and replay controls remained denied.

The smallest correction is to require the matching final waiting reservation, consistent attempt identity and counters, and a valid ledger sequence before retrieval or consumption. The packet's envelope, token reservation and computed wire and excerpt sizes should agree with that row. Check both corrupt states alongside the existing body-integrity test and preserve the accepted positive and legacy profile behavior.

## Intact guided replay

Online Boutique was clean at `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`, tree `a74a104f4f41aad8d50bbb479c1313f4b08dfbbc`. The registry matched its expected SHA-256. The archived payment reference had CRLF line endings and SHA-256 `e4847cfbe89d1dbd0ebaed85c9e3a017c34d75e7f7bf9f2aa62ae857ef7fc716`. After newline normalization its bytes matched the shared frozen reference and SHA-256 `70874b3dc2cd3f7426d09ee49bd37cf62daab7c555ef5689db039c995e00c3fd`.

The replay matched the tracked results after allowing the documented session identity, expiration and packet digest variation. All 12 attempts were accepted in sequence. Both roles used two exchanges per route and 34,059 excerpt bytes each. Session excerpts totaled 68,118 bytes. Reserved capacity totaled 288,000 tokens. The one synthetic trusted report contained 200 tokens and the remaining 11 attempts retained 264,000 tokens of unknown reservations. The largest compact complete request, plan and response file were 25,453, 1,565 and 2,139 bytes.

Wrong role, destination and scope, disallowed tools, paths and ranges, request replay, stale host state, expiry, oversized response and plan, and excess route exchanges were denied. Revoking a pending destination invalidated the plan without new reads or attempts. Separate approval and publication were required. No provider adapter ran.

## Graph replay and regression

The approved guided graph reproduced `rev:1ffc951db3482d2f86dac26723883139e72031b00b2795f2874b28a4fe9369eb`. Both graph source readers were disabled and counted zero calls. The handler, checkout invocation, two build paths and declared deployment trace matched the accepted graph. All six frozen comparator facts and eight separately checked deployment assertions matched. QE independently rehashed six invocation citations, 20 deployment citations, and ten approved read extents against the pinned Git blobs.

All 64 focused tests and 20 comparator tests passed. Archive parity matched the earlier output byte for byte, with both historical modes at 79 of 376.

## Reproduction

Run the [Developer's offline commands](ONLINE-BOUTIQUE-OFFLINE-QUALIFICATION.md#offline-reproduction) from the exact archive. The independent synthetic controls, comparison and citation audit are under `demo-output/offlineqe`. The reservation and consumption reproductions are `reservation-controls.py` and `consume-controls.py`; run them from the archived root with `PYTHONPATH=.;tests/v5`. [Structured results](online-boutique-offline-qualification-qe-results.json)

The replay used scripted roles on one pinned fixture. Blind acquisition, live provider behavior and held-out generalization remain open. No source relay, production edit, workflow dispatch or push occurred. GitHub smoke remains disabled.
