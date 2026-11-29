# Independent BENCH-02R pending reservation correction review

## Disposition

Recommend holding offline profile acceptance at `c5e41482603c68494a4f562a9513b4310926d027`. The original reservation defect is closed. A valid pending packet and matching ledger can still be returned under a different persisted guided session with the same approved profile. The evidence-only commit `6dd8fafad754f177dffc893164b58266ca275a56` has the same engine and tests. QE ran a clean Git archive on Windows with Python 3.12.14. Live readiness remains held.

## Original fault controls

The original retrieval and consumption scripts ran unchanged. The intact second packet returned with two attempts, 48,000 reserved tokens and zero reads. A missing reservation, altered reservation or excerpt counters, and altered packet body returned `ADAPTIVE_CHECKPOINT_STALE` before feedback or source access. The intact response applied to attempt two. Both corrupted reservations withheld application and preserved the first attempt's response digest. The persisted guided denial, sequence, envelope, counter, restart and interrupted-consumption tests passed.

## Guided session identity gap

The current validator establishes internal ledger consistency by taking the session ID from the pending envelope and comparing the reservation rows with it. It does not take the current guided session ID as a trusted input. A checkpoint copied intact between two otherwise identical approved sessions passes this check.

- A synthetic guided retrieval with the correct session ID returned the expected packet. The same pending record under a distinct session ID also returned the packet and its two-byte synthetic feedback. The returned envelope still identified the source session. The direct exchange consumer accepted the response while constructed for the receiving session and called the save callback once.
- A separate offline test exercised `GuidedSessions.run` with real preflight, source approval and mapping for both sessions at the pinned Online Boutique fixture. QE saved a second session with the same approved profile, transplanted the first session's unmodified pending checkpoint into its isolated test state, then resumed it. The receiving session returned the same envelope and request body carrying the first session ID. Both source readers were blocked and counted zero calls. Neither checkpoint changed during retrieval. The test retained only metadata and made no provider calls or relay.
- The reproduction requires a local checkpoint mix-up. Bind the pending envelope and reservation ledger to the actual current guided session before retrieval or response consumption. The receiving session should return `ADAPTIVE_CHECKPOINT_STALE` before disclosure, mutation or further action. Preserve the valid same-session restart and interruption behavior.

The original retrieval fixture uses a different synthetic outer session ID from the value passed to the fixture exchange. When testing a correction for this new gap, align that positive fixture's identities while preserving its original reservation mutations. The additional same-session control in `session-identity.py` already uses consistent IDs.

## Intact run and regressions

The pinned public source was clean at `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`, tree `a74a104f4f41aad8d50bbb479c1313f4b08dfbbc`. The approved registry and the archived payment reference matched their expected SHA-256 hashes. The complete guided replay matched the previous evidence after excluding volatile expirations, session IDs and request and profile digests.

All 12 scripted exchanges were accepted in sequence, two for each role and route. The session recorded 68,118 excerpt bytes and 288,000 reserved tokens. It retained one synthetic trusted 200-token report and 264,000 tokens of unknown reservations across the other attempts. Maximum compact request, plan and response sizes were 25,453, 1,565 and 2,139 bytes. Authority, stale state, expiry, response replay, extent and budget denials reproduced. Early publication required approval.

Separate review and publication reproduced `rev:1ffc951db3482d2f86dac26723883139e72031b00b2795f2874b28a4fe9369eb`. All six comparator facts and the previous handler, checkout and declared deployment paths matched with both query readers blocked and zero calls. The independent audit rehashed six invocation citations, 20 deployment citations and ten approved read extents. All 67 focused tests and 20 comparator tests passed. Archive replay matched the earlier output byte for byte and both historical modes remained at 79 of 376.

## Reproduction

Use the [Developer replay commands](ONLINE-BOUTIQUE-PENDING-RESERVATION.md#reproduction). Independent synthetic and guided session controls, original fault outputs, and the ledger and citation checks are under `demo-output/reserveqe`. [Structured results](online-boutique-pending-reservation-qe-results.json)

The replay exercised only scripted local roles. No provider dispatch, source relay, workflow dispatch, push or production edit occurred. The shared benchmark edit remains outside the archived pin. GitHub smoke stays disabled.
