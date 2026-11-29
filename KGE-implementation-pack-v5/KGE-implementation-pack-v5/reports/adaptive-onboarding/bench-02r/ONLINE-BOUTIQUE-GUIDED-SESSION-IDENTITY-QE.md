# Independent BENCH-02R guided session identity review

## Disposition

Recommend scoped offline acceptance at `d40de4ceca509d31228fb61a03c147ab1b33950b`. The evidence-only commit `f3284cab5f1789cf83966b1e74855f57f0f23456` has identical production engine and tests. QE used an isolated Git archive on Windows with Python 3.12.14. This qualifies the bounded three-route scripted replay. Live readiness remains held.

## Session identity and reservation integrity

Both unchanged session-identity probes reproduced the expected denials. The same-session synthetic packet returned its exact envelope and feedback. A different session received `ADAPTIVE_CHECKPOINT_STALE` at retrieval and direct response consumption, with zero source reads, no feedback and no save call.

On the pinned Online Boutique fixture, separate preflight and approvals established two guided sessions with the same profile. The unchanged retrieval probe placed one session's intact pending checkpoint into the other. The normal guided entry point denied retrieval. A scratch copy extended that test to submit the first session's valid scripted response through the receiving session's normal guided entry point. Submission also returned `ADAPTIVE_CHECKPOINT_STALE`. Both reader entry points counted zero calls and neither persisted checkpoint changed.

Both original reservation scripts ran unedited. The missing and altered reservations and changed packet body failed with the same stale-checkpoint code. The earlier response digest remained intact. The focused suite covered malformed ledger sequence, an earlier row with a wrong session ID, same-session restart, interrupted consumption and the legacy supervised profile. The reviewed change passes the host's actual session identity to each offline pending validation boundary.

## Governed replay and regression

The clean public fixture was Online Boutique `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`, tree `a74a104f4f41aad8d50bbb479c1313f4b08dfbbc`. The approved registry and frozen CRLF reference matched their recorded hashes. The complete positive replay matched the prior records after excluding the documented volatile expiry, session and derived digest fields.

All 12 exchanges completed, two per role and route. Source feedback totaled 68,118 normalized bytes. Total reservations remained 288,000 tokens, with one synthetic trusted 200-token report and 264,000 unknown reserved tokens across the other attempts. Maximum compact request, plan and response file sizes remained 25,453, 1,565 and 2,139 bytes. The wire, route, role and session ledger totals and denial outcomes matched the prior run.

Separate review and publication reproduced `rev:1ffc951db3482d2f86dac26723883139e72031b00b2795f2874b28a4fe9369eb`. All six frozen comparator facts matched. The approved handler, checkout caller, both build paths and declared deployment trace reproduced with both snapshot readers blocked and zero calls. The independent check rehashed six invocation citations, 20 deployment citations and ten approved read extents.

All 68 focused engine tests and 20 comparator tests passed. Archived parity matched the previous output byte for byte and both historical modes remained at 79 of 376.

## Reproduction and limits

Use the [Developer's archived commands](ONLINE-BOUTIQUE-GUIDED-SESSION-IDENTITY.md#reproduction) on the exact pin. Independent outputs, the guided submission extension and the comparison and rehash script are under `demo-output/sessionqe`. [Structured results](online-boutique-guided-session-identity-qe-results.json)

The replay used scripted local roles and zero provider dispatches. No relay, production changes, push or workflows occurred. The shared benchmark edit remains outside qualification. GitHub smoke stays disabled.
