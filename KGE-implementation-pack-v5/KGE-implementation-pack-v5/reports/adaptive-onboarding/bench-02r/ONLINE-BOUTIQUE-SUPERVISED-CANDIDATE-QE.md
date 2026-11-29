# Independent BENCH-02R supervised candidate review

## Disposition

Recommend holding offline candidate acceptance at `1cf083c51ebab855be2231a2c0e537317b325c88`. The intact dummy and accepted offline profiles reproduced the governed graph. The candidate still consumes the pending response and writes its receipt when the authorized window closes during trusted reply lookup. This review used Windows Python 3.12.14 and a clean Git archive. Evidence commit `085e4b2f2104fbaa038d448963d4c5adb63afb0c` changes documentation only.

## Reply acceptance timing

The reply validator checks the current window before calling the trusted host. A reply observed before expiry can still validate after the callback returns at or after expiry. The exchange saves its receipt and consumption state before its final authority check. A denial then arrives too late to preserve the pending response state.

- In a synthetic boundary test, advancing time to the run deadline during the receipt callback returned `SUPERVISED_EXPIRED`. Revoking the grant inside that callback returned `ACCESS_DENIED`. Both cases saved once, removed the waiting packet and persisted the receipt and a `CONSUMED` attempt. Neither returned the plan for execution. The intact control returned the plan and saved normally.
- A second test used the frozen Online Boutique guided runner, its real preflight and a dummy host. The first receipt check completed within the approved window. During the second lookup for the same timely observed reply, the host clock reached the approval deadline. `GuidedSessions.run` returned `SUPERVISED_EXPIRED` and persisted `FAILED`. The attempt changed from `WAITING` to `CONSUMED`, its waiting record was removed, and the store retained one receipt. The source reader made zero calls after expiry and the runtime made zero provider dispatches.
- The candidate should recheck current approval and packet deadline after the host observation returns and before persisting the receipt and consuming the attempt. Denial should preserve the durable send claim and block response application. Preserve the current treatment of a genuinely interrupted, already consumed response.

## Frozen inputs and intact controls

The normalized production digest matched `7bc5efa3567dcbd8ea412811f70d4952bd17673f1bd439e288b1f7898c00b636`. The clean local fixture was Online Boutique `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`, tree `a74a104f4f41aad8d50bbb479c1313f4b08dfbbc`. The reviewed registry and archived CRLF payment reference matched their recorded hashes.

The intact dummy run exercised missing, mismatched, reused and revoked approval, the not-before and expiry gates, exact framed bytes and destination, complete routes, pending restart and competing claims. One concurrent claim won. A later claim for the same attempt was denied. An absent or uncertain reply left the send claimed and blocked retransmission. Continued application required a matching, trusted dummy receipt. Wrong chat, mismatched response digest, visible tool work, incomplete audit, unclean context and caller-supplied usage were denied.

All 12 exchanges completed with 12 distinct saved claims and 12 receipts. An independent ledger audit matched each claim and receipt digest, session, route, attempt, request identity and timestamp order. The run used 68,118 normalized excerpt bytes and reserved 288,000 tokens. The one trusted dummy report was 200 tokens and 264,000 reservations remained unreconciled. The maximum complete request, framed message, plan and response file were 25,468, 25,563, 1,565 and 2,154 bytes. No provider ran.

## Governed publication and regression

Both profiles reproduced `rev:1ffc951db3482d2f86dac26723883139e72031b00b2795f2874b28a4fe9369eb` after separate review and publication. The accepted offline profile matched its prior stable accounting and denial record. Both graph-only results matched for the handler, Go caller, both build paths and declared Service and workload trace. Both reader entry points were blocked and counted zero calls. All six comparator facts and eight deployment assertions matched. QE independently rehashed six invocation citations, 20 deployment citations and ten approved read extents.

All 71 focused tests and 20 comparator tests passed. Archived parity matched the earlier output byte for byte.

## Reproduction and limits

Use the [Developer's Windows commands](ONLINE-BOUTIQUE-SUPERVISED-CANDIDATE.md#reproduction). Independent controls and outputs are under `demo-output/supervisedqe`. Run `reply-boundary.py` from the archived root with `PYTHONPATH=.;tests/v5`. `guided-reply-deadline.py` takes the archived replay script, source checkout, registry, archived checkout consumer replay script, engine commit and production digest. [Structured results](online-boutique-supervised-candidate-qe-results.json)

Real host integration, account and role setup, relay and provider execution remain held. No live turns, workflow dispatch, source relay or product edits occurred. The unrelated shared benchmark edit was preserved.
