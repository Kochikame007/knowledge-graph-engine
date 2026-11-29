# INT-01 live Qwen graph-only traversal

**Incomplete at the four-call limit.** Fresh local Qwen discovered the `Inventory` interface and traversed its published declaration edge to `Lookup`. It asked for the schema edges on the fourth call and supplied no final answer. It did not reach either schema, select a reverse traversal for the sibling operation, or run a correctly scoped absence query.

## Frozen scope

The authorization checkpoint is `53cfc32d0eb903bc37924d1676db3d7086ea52bb`. The query engine used a clean archive of `d87a2e59771c1d611e1eca3e9596e09cbfabc915` in Windows Python 3.12.14. The input was the retained governed synthetic graph at `demo-output/ollamaorderliveqe/run/graph.json`, revision `rev:056b352da7be6c47d32cd1ed747790b5084b674aa37d2949049b1184bf7b112a`. Raw SHA-256 was `02fa4db0891deb4ef895812315ef4b3561328dc6c91d7655cfa73c4449b45282` before and after.

The independent expectations were fixed before model dispatch. `Inventory.Lookup` requests `StockRequest` and responds with `StockResult`. `Health.Check` also requests `StockRequest`. The revision does not establish `Inventory.Missing`. The independent pre-run graph check again found ten frozen facts with both source readers blocked. The expected-answer file never entered a model prompt.

The first prompt contained only the question and a contract for discovery and a bounded one-hop typed traversal. It allowed up to three query rounds and a fourth call for the answer. Subsequent messages included the prior conversation and only the bounded authorized results or the rejection of a query that lacked an exact returned ID. The only source-related fields transmitted were citation identifiers, paths and line coordinates from the graph. No blobs, excerpts, reference answers or model-supplied arbitrary commands were used. The operator mediated each selected query with the existing `GraphQuery` methods.

## Observed query sequence

1. Qwen searched for `Inventory.Lookup` as an `InterfaceContract` and for `Missing` as an `InterfaceContract`. Both searches returned empty. The requested traversal used the name `Inventory.Lookup` instead of a previously returned ID, so it was rejected without execution. The searches do not establish operation absence.
2. Qwen discovered `Inventory` as an `InterfaceContract` and received its exact node ID.
3. Qwen requested outgoing `REQUEST_SCHEMA`, `RESPONSE_SCHEMA` and `DECLARES_OPERATION` from that interface. One-hop traversal returned `Inventory → Lookup` on `DECLARES_OPERATION`, assertion `assert:f44747165def82ad3d4696a6bd3cd3bfc5d07dc0bdb9a43e3d807790434b4544`, with citation locators. The result marked work outside the selected depth as truncated.
4. Qwen requested outgoing `REQUEST_SCHEMA` and `RESPONSE_SCHEMA` from the correct `Lookup` ID. It also repeated the wrong-kind `Missing` discovery. The fourth reply contained queries instead of an answer. No fourth query round or fifth model call was issued.

Three discoveries and one traversal executed. Both source readers were blocked and recorded zero calls. The run supplied **0 of 4 requested answer claims** in a final response. No unsupported final factual claims were emitted. The positive `Inventory → Lookup` trace shows partial grounded navigation and leaves the full request unmet. Any separate follow-up should treat the command contract and call budget as test inputs because this run does not isolate model ability from the chosen one-hop turn structure.

## Runtime and reproduction

All four sequential POSTs returned HTTP 200 with `think:false`, no thinking field and no retries. Each was bounded at 120 seconds. Elapsed per call was 9.847, 1.113, 2.884 and 3.559 seconds. Prompt/completion pairs were 254/58, 418/18, 551/90 and 1,545/99. Total reported usage was **3,033 tokens**, comprising 2,768 prompt and 265 completion. The disposable loopback daemon reported Ollama `0.40.16` and model `qwen3.5-9b-8k:latest` at 8,192 context. Binary SHA-256 was `4ccefcbfecc50fb6526471adabbc20869dd614e29e351120b15083cb174b0b8a`. Model digest was `5852b52876b93f88a1d3b8f6a9888e3f6f904a38dff024a18f28831f6cbc1048`.

The exact prompt, transport bodies, model replies, returned graph records and pre-run score are in `demo-output/ollamagraphqe/e`. To replay the graph operations offline after setting `PYTHONPATH=.` in the frozen root, load the pinned graph into `GraphQuery` with permission limited to its concepts, assertions and citation metadata. Block both snapshot readers. Run the three selected `discover` calls with `limit=6`, then the turn-3 `traverse` with `TraversalBudget(depth=1, nodes=8, edges=8, work=32)`. Compare the returned node and assertion IDs to the retained turn graph files. The frozen reference and hold apply to the recorded live run.

The private daemon logged cloud disabled and stopped. Its listener at port `51366` closed, its temporary daemon directory was removed, and the default daemon retained version `0.40.16` and zero loaded models. No production files, published graph, host policy or workflow were modified. Real-source transport remains separately held.
