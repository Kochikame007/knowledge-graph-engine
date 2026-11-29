# INT-02 nested reference live confirmation

**Passed the scoped live semantic gate on `9219daf`.** The published graph matched **10 of 10** expected facts, with no missing or incorrect facts. Both GPT-6.2 Sol roles produced the exact local shapes for both operation reference slots. A graph-only query found `Inventory` with zero source reads. [Sanitized results](codex-sol-nested-live-qe-results.json)

## Execution and authority

On 28 November 2026 QE verified the fresh owner grant, engine `9219daf43c834081a9ad5fa38d24a47f7a321608`, normalized Python digest `1222e64300df40323251c2962516e97938791a0553feab40bad3a556dabde606`, and a clean synthetic checkout at `87de748bcc1ed1e2183c6f31fa783c85ffd4c38b` and tree `529c3d303ef0a80be9e45a4782c24b15f3529d92`. The approved files were `catalog.proto` and `types.proto`. The new session issued every packet on the corrected engine. Both fresh projectless role chats explicitly used `gpt-6.2-sol` with `medium` reasoning under normal Codex permissions. The source checkout and the held-out graph reference remained outside the chats. [Approved handoff](../../../tasks/INT-02-codex-cli-provider.md#corrected-live-disposition-and-nested-reference-contract-handoff)

- **Acquisition.** QE mapped `supervised:qe-protobuf:generation` to local chat `01a22527-f94f-7c92-89e5-269bcaeba85e`. Its two turns ran between 21:35:06 EST and 21:35:43 EST. It requested two KGE reads and submitted six candidates.
- **Verification.** QE mapped `supervised:qe-protobuf:verification` to separate local chat `01a22528-ac51-76f3-add2-4eb8a7de9d5a`. Its two turns ran between 21:35:52 EST and 21:36:28 EST. Its first request provided approved path metadata and no source text, acquisition objective, drafts, or prior-role feedback. It used its own two KGE reads to submit six witnesses. All six passed source proof and matched acquisition.
- **Relay audit.** Each role's initialization packet was excerpt-free. QE matched the actual chat ID and logical role before relaying excerpts. The four completed turns showed zero observed role tool calls and zero retries. The two roles received 575 approved excerpt bytes each. KGE accepted four exchange envelopes within the approved window. Usage remained unknown, with 96,000 unreconciled tokens reserved across the four exchanges. The reservation is an accounting hold.
- **Publication and evidence.** KGE denied publication before approval. The separately authorized local fixture reviewer approved the exact proposal digest and the separately authorized fixture publisher wrote revision `rev:a7c1fcd924bfb9e21f5991744cf49e106ede881c6db10d1210430d630e43a2c2`. QE verified all four feedback digests against the pinned Git blobs and bound each role's claims to its own feedback. Both stored semantic citation digests matched the pinned source. Each of the six scored concepts and all four scored schema links referenced those validated citations.

## Exact semantic result

Both roles used empty contract and reference versions. For both operations the submitted request object contained exactly `name: StockRequest` and `version: ""`. The submitted response object contained exactly `name: StockResult` and `version: ""`. All four operation claim objects across both roles passed the attribute validator unchanged. Each published link inherited `inventory.catalog` from its operation.

- Published interfaces `Inventory` and `Health`, and schemas `StockRequest` and `StockResult`.
- Published `Inventory.Lookup` and `Health.Check`. Each operation has a directed `REQUEST_SCHEMA` edge to `StockRequest` and a directed `RESPONSE_SCHEMA` edge to `StockResult`.
- Scored ten correct, zero missing, and zero incorrect. Precision and recall were both 100% on the held-out fixture. Query-time source reads were disabled.

The approved smoke used the existing subscription. No separate API, purchases, settings changes, production edits, public benchmark source, or GitHub workflow dispatch occurred. This confirms the live supervised path for the pinned synthetic fixture. Hard isolation, unattended CLI integration, and public benchmark qualification remain open.

The scoped packet and reply files, guided state, approval artifacts, and graph revision are retained locally under `demo-output/live-nested-qe`. The sanitized JSON contains no source excerpts. To verify the accepted shapes, pinned citations and directed graph links offline, run `python -B <scratch>/audit.py` from the `9219daf` archive with `GIT_CONFIG_COUNT=0` and `PYTHONPATH=.;tests/v5`. The local driver contains the graph-only query guard and normal review and publication steps.
