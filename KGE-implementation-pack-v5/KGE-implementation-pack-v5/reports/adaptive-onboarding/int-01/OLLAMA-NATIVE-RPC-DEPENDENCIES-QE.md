# INT-01 native RPC dependency proof · independent QA

**Captured replay passes. Shared-interface reader behavior is held at `31ddb308c2a56fa8fd971f2366835615e3bccf45`.** The replay closes the missing semantic facts for the exact captured plans and fabricated fixture. A second fixture revealed that an independently supported operation can disappear from an otherwise authorized view depending on which sibling operation was projected first.

## Governed offline replay

The preserved `ollamarpcqe` plans replayed through ordinary guided verification, review and publication on source `87de748bcc1ed1e2183c6f31fa783c85ffd4c38b`, with zero provider HTTP requests. The graph scored **10/10** against the frozen independent reference. It contained two contracts, two data schemas, two operations and four correctly directed schema links. `Inventory.Missing` stayed withheld with `MISSING_TYPE_DEFINITION`. Four distinct declaration citations rehashed against Git and the citation-denial controls withheld the affected links. Both query readers were blocked and recorded zero reads. Published revision `rev:1de93fa29ff490f921dff359412815a9d470c072d108f0400999233f07f449f3`.

The older malformed `ollamathinkqe` capture reproduced its original four declaration facts, with no operations or schema links, at `rev:cf1bc305bef06adfd8b109bc76d836fa7fb627778d11ad26d84db2aa33fe2eba`. All 49 focused tests passed, including absent imports and message definitions, duplicate declarations, mismatched signature, wrong module ownership, stale proof, and the existing evidence-record limit.

## Held-out shared interface

The fabricated service contains `Alpha` and `Beta` in the same `Control` declaration. Each native witness cites the service and its own distinct local request/response schema file. Both operations independently pass `SourceProof.check` and return three declaration ranges. The reader denies only the whole-file citation for `a.proto`, which contains Alpha's schemas. It still allows the service, Beta's schema file and all Beta witness evidence.

| Projection input | Visible operations |
| --- | --- |
| Beta only | Beta |
| Alpha followed by Beta | None |
| Beta followed by Alpha | Beta |

The first operation chooses the shared derived interface node and its evidence, which includes that operation's entire witness. Subsequent operations inherit that node's evidence. In the Alpha-first case the denied Alpha-only citation therefore becomes a condition on Beta's otherwise independent proof. Regardless of deterministic sorting in ordinary review, the first operation can still be the one with inaccessible sibling evidence. This withholds legitimate results and makes the graph's reader behavior depend on unrelated order.

Reproduce with `demo-output/dualintqe/rpc-shared-interface.py` from the frozen candidate. A correction should preserve per-operation proof requirements and use declaration-specific or independently sufficient proof for shared concepts. The same policy should keep Beta visible in both orders while withholding Alpha. This test uses the native proof, projection and reader filter directly. It does not represent a second model replay.

## Reproduction

The frozen archive was tested under Windows Python 3.12.14 with `GIT_CONFIG_COUNT=0` and `PYTHONPATH=.;tests/v5`. Run the [Developer commands](OLLAMA-NATIVE-RPC-DEPENDENCIES.md#reproduce) with absolute fixture and capture paths. Add the archived INT-01 report directory to `PYTHONPATH` to use `demo-output/dualintqe/retain-rpc.py`, which preserves the replay graph for the original independent `demo-output/ollamarpcqe/strict_graph.py` scorer. The replay logs, score, projected graph and held-out result are under `demo-output/dualintqe`. No inference, real-source relay or workflow dispatch occurred.
