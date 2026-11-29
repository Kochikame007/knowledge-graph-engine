# INT-01 direct graph traversal and qualified Qwen lookup

**Direct graph PASS, four of four. Qwen partial, three of four grounded.** Qwen selected the correct forward and reverse paths and gave a final answer with the three supported positive results. Its statement about `Inventory.Missing` was correct against the independent check. It did not request the exact absence lookup, so the statement had no support in the query results the model received.

## Direct traversal and explorer

The owner-approved task checkpoint was `df8049b90cca4472a74ea6579e332abc7528c084`. The exact query engine was the retained `d87a2e59771c1d611e1eca3e9596e09cbfabc915` archive under Windows Python 3.12.14. The read-only input `demo-output/ollamaorderliveqe/run/graph.json` was published at `rev:056b352da7be6c47d32cd1ed747790b5084b674aa37d2949049b1184bf7b112a`. Its raw SHA-256 remained `02fa4db0891deb4ef895812315ef4b3561328dc6c91d7655cfa73c4449b45282`.

The direct check used ordinary `GraphQuery.discover`, `paths` and `traverse` with both snapshot readers replaced by failing stubs. It verified exact owner and declaration links, then compared original assertion identities in both directions.

- `Inventory.Lookup → StockRequest` on `REQUEST_SCHEMA`, assertion `assert:13911d9ab96294048ab026bb5b7a0d63c72be11faaad015f3adfb37eefa20c38`.
- `Inventory.Lookup → StockResult` on `RESPONSE_SCHEMA`, assertion `assert:e74433aeadaf545d8c63016edb8f8cf718f63f241539c5c3727d4c33fbded39a`.
- Incoming `REQUEST_SCHEMA` at `StockRequest` returned both `Inventory.Lookup` and `Health.Check`. The peer assertion is `assert:fab635c0ac474f16f78aa61527f011e4f4d2e438a9c4a9f0b2530386f50c20e4`.
- Exact interface-and-operation lookup for `Inventory.Missing` returned no declared operation. The independent `InterfaceOperation` discovery for `Missing` also had no hit. Absence is scoped to this published revision.

The recorded results include node and relationship IDs and the authorized citation identifiers, paths and line ranges. Both query readers recorded zero calls. The existing `run/explorer.html` contains seven embedded nodes, the matching revision, the expected operation and schema IDs and corresponding edge IDs. This is a static data check. The browser rejected the local file URL and no interactive control was exercised.

## Model-selected trace and answer

The same four expected results were retained separately before dispatch. The first prompt supplied only the question and the valid command, kind and edge labels. The qualified lookup was a read-only composition of existing discover and one-hop declaration queries. Later replies received only selected graph results, citation locators and turn-budget reminders. For the reverse traversal, existing node metadata resolved the owner IDs into qualified display names. No reference or repository source entered the model messages.

1. Qwen requested exact `Inventory.Lookup`. The result supplied its exact operation ID and verified owning declaration.
2. Qwen requested outgoing `REQUEST_SCHEMA` and `RESPONSE_SCHEMA` from that ID. Both schema nodes and their assertions were returned.
3. Qwen requested incoming `REQUEST_SCHEMA` from the returned `StockRequest` ID. The result returned both operations and their assertions.
4. Qwen named `StockRequest`, `StockResult` and `Health.Check` with their graph IDs. It also stated that the published graph does not establish `Inventory.Missing`, although no result from such a lookup had been delivered.

The first three replies each contained one unambiguous command object without the requested `queries` array. QA treated each as a one-item request and executed only that selected action. This is a protocol deviation handled in manual mediation. No automatic repair or retry occurred. The earlier attempt ended without an answer. This follow-up reached all three positive results and a final answer within the same four-call cap.

## Call accounting and cleanup

The same pinned executable, Ollama `0.40.16`, served `qwen3.5-9b-8k:latest` at the verified 8,192 context over disposable literal loopback with cloud disabled. Every request set `think:false`, was limited to 120 seconds, and returned HTTP 200. Elapsed times were 7.874, 2.991, 3.532 and 8.028 seconds. Prompt/completion token pairs were 319/12, 660/83, 2,345/78 and 4,062/238. Total was **7,797**, comprising 7,386 prompt and 411 completion tokens. Zero retries and zero query source reads.

The disposable process tree stopped, port `61545` closed, daemon scratch was removed, and the normal daemon's version and unloaded state matched before and after. Production, published bytes, host policy and GitHub workflows were preserved. All frozen expectations, direct traversals, exact request/reply/query files and cleanup verification are in `demo-output/ollamaqualifiedqe/e/`.
