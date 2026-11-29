# Independent BENCH-02R reply acceptance timing review

## Disposition

Recommend scoped offline acceptance at `5147cbf446879fcb91f125cd993cdc8ee0ad7978`. The original reply acceptance defect is closed. This result covers the dummy supervised candidate and the accepted offline profile. Actual host integration, role setup, relay and provider dispatch remain held.

QE used a clean Git archive and Python 3.12.14 on Windows. The normalized production digest was `76c319efe2b3a4e8564049a8e229a9af8309cb2bdf345b9527120a6e50b2e6ad`. Evidence-only pin `c9d60d08e19fe9e2818c9faf886a0411b0a546b8` has the same engine and tests. The clean Online Boutique fixture was `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`, tree `a74a104f4f41aad8d50bbb479c1313f4b08dfbbc`. The registry and archived reference hashes matched the prior approved inputs.

## Reply acceptance boundary

The unchanged direct expiry and revocation controls returned `SUPERVISED_EXPIRED` and `ACCESS_DENIED`. Neither saved, altered the ledger, removed the waiting reservation, wrote a receipt or returned a plan. Both retained the offered response. The intact control consumed its response and saved once.

The unchanged guided expiry probe and the guided variants exercised approval expiry during the initial and second host lookups and grant revocation during the second lookup. All three returned the expected denial. Each retained `WAITING_FOR_RESPONSE`, the pending reservation and send claim, with zero receipts, no reads after the injected change and zero provider dispatches. Both scratch variants checked full persisted session equality. The focused suite also rejected a duplicate send claim following a denied lookup and preserved the restart interruption marker after a valid durable consumption.

The reviewed change rechecks live authority and the packet deadline after the initial observation and stages the later receipt outside the active ledger until the final pre-consumption check passes.

## Governed regression

Both intact profiles completed 12 exchanges and reproduced `rev:1ffc951db3482d2f86dac26723883139e72031b00b2795f2874b28a4fe9369eb` after separate review and publication. All six comparable facts, eight deployment assertions and the handler, checkout and declared deployment paths matched. Both snapshot readers were blocked during queries, which recorded zero reads. QE rehashed six invocation citations, 20 deployment citations and ten approved extents against the pinned Git objects.

The dummy run retained 12 claims, 12 trusted dummy receipts, 68,118 excerpt bytes, 288,000 reserved tokens and the previous 25,563-byte maximum framed message. The wire and ledger totals and the denial outcomes matched the prior replay. The claim race may produce either documented denial for the losing caller, while a later duplicate claim must fail as already claimed. Both profiles made zero provider dispatches.

All 73 focused engine and 20 comparator tests passed. The archived parity output matched byte for byte. No live turns, source relay, product edits, push or workflow dispatch occurred. The unrelated shared benchmark edit was preserved.

[Developer reproduction](ONLINE-BOUTIQUE-SUPERVISED-REPLY-TIMING.md#reproduction) · [Structured results](online-boutique-supervised-reply-timing-qe-results.json)

The archived QE working files are under `demo-output/replytimeqe`. The original fault probes are under `demo-output/supervisedqe`.
