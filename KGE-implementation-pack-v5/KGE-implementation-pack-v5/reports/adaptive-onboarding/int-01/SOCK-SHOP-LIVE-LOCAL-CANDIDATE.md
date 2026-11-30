# INT-01 Sock Shop live-local candidate

This candidate adds a separate live-local host enrollment for the single approved public Sock Shop caller. It leaves ordinary Ollama, Codex, scripted HTTP and deployment acquisition paths in place. Independent QE must qualify the frozen candidate before the Owner-authorized run. The Owner's exception concerns independently verified OS process egress for these four public excerpts. It supplies no authority for other data, provider destinations or routes.

## Local prompt admission

The live-local prompt keeps the full approved extent text, paths and line ranges, exact observation IDs, independent role identity, remaining allowance and structured response contract. It omits duplicate prompt metadata from the live wire messages. The profile holds if the actual rendered prompt's conservative bound exceeds 6,656 tokens. The provider requests exactly 1,536 output tokens in 8,192 context, with thinking, truncation and context shifting disabled. The full request and response bytes are checked separately. The daemon sees source only in the approved inference POST. There is no source-bearing renderer call or private-runner request.

The installed runner identified itself as commit `6c01da627`. The pinned GGUF blob was fully rehashed to `02d45dc1cf451ba2475ac33b301c2dd8f985abe4c182ce04a1f2f5bf0260278d`. Its metadata identifies `qwen35` with the `gpt2` byte-level BPE tokenizer, `add_bos_token=false` and a chat template SHA-256 of `a4aee8afcf2e0711942cf848899be66016f8d14a889ff9ede07bca099c28f715`. The scoped local renderer implements only the two text-message, no-tools, thinking-disabled branch. The pinned BPE partitions the rendered text, byte-encodes each part and merges symbols, so the number of rendered UTF-8 bytes bounds the number of input tokens. Add two for possible automatic BOS and EOS insertion. The proof does not use estimated average characters per token or post-response usage. [Pinned tokenizer pre-processing and merge loop](https://github.com/ggml-org/llama.cpp/blob/6c01da627/src/llama-vocab.cpp#L626-L755) · [Pinned tokenizer emission](https://github.com/ggml-org/llama.cpp/blob/6c01da627/src/llama-vocab.cpp#L756-L809) · [Pinned Ollama native renderer](https://github.com/ollama/ollama/blob/v0.40.16/server/routes.go#L3248-L3289)

The pinned daemon render-only oracle, using fabricated text alone, matched the local rendered bytes for three controls with conservative bounds 162, 170 and 6,436. The probe used no private endpoint and produced no assistant content. The controlled guided Sock Shop replay exercised the actual live adapter methods over an in-process transport double. Its four bounds were 1,090, 6,416, 1,088 and 6,414 in dispatch order. It delivered exactly 0, 4,852, 0 and 4,852 approved excerpt bytes to the double. It resumed the first accepted reply without a fifth call and reproduced `rev:dc2a04bbfc88d7287ccb98d8fbd0860791d7975474f0e43bce8535e615ffd604` and `binding:6b3a465e1972402a36893b00f7fd03eed599a12257808a2c4d285b42c2eaf118`, with zero graph source reads.

## Durable admission and usage

Each attempt binds its exact serialized inference request and immutable reservation fields to the enrolled profile, session and guided job. Pending reply recovery reconstructs the exact request independently from the guided role state. The request digest, reservation digest, reply digest and measured attempt count must agree. Changed reservations cannot be dropped by re-assessment. Restart with the altered packet digest stops with `LOCAL_HTTP_CHECKPOINT_STALE` after the original single callback. Existing unsealed dummy checkpoints with the old profile version require a fresh approved dummy session. Offline and ordinary provider profiles retain their own checkpoint behavior.

The live adapter reads source-free `/api/version`, `/api/status` and `/api/tags` from the same pinned literal-loopback destination. It requires version `0.40.16`, cloud disabled and the exact local model digest. It checks the grant again immediately before the chat POST and at socket writes under the original deadline. Complete trusted model responses capture `prompt_eval_count` and `eval_count` before plan application, including a length stop or a malformed generated plan. Failed or late attempts retain their reservation and are never sent again. Incomplete, malformed or oversized HTTP responses without a complete trusted counter record remain unreconciled.

## Independent QE entry points

```
$env:PYTHONPATH='.;tests/v5'
$env:GIT_CONFIG_COUNT='0'
$report='KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-01'
python -B "$report/ollama_context_source_free.py" --render-oracle
python "$report/guided_http_control.py" --local-benchmark --restart --restart-corrupt
python "$report/guided_http_control.py" --live-adapter-controlled --restart --pinned demo-output/sock-shop-pinned
python -m unittest test_local_http_qualification test_deployment_impact test_model_provider test_ollama_role_budget test_offline_qualification test_conditional_http test_adaptive_guided test_adaptive_planning test_native_rpc_dependencies test_reconcile
```

All 77 focused tests passed on Windows with Python 3.14. The provider doubles check malformed and length-limited replies, durable rejected usage, an oversize input bound, a cloud-enabled daemon, and revocation after metadata admission.

For the later Owner-authorized live run, disposable `LocalHost` configuration supports exactly one `sockShopLocalHttp` entry keyed by the same profile name as the two roles in `models`. The entry holds `runId`, `sessionId`, `runtimeDigest`, `deploymentDigest` and `expires` as a Unix timestamp. Create the guided session first and bind its exact ID. Both model entries specify `type: ollama`, identical literal `127.0.0.1` daemon port, `localOnly: true`, `allowLoopbackHttp: true`, pinned tag and digest, `contextTokens: 8192`, `think: false`, timeout at most 180, and distinct role identities and `ollama-local:` grant destinations. The enrollment itself fixes the enterprise, two source pins and four extent tuples. The operator requires ordinary source, role, egress and publication grants and a separate `qualify_local_http_live` grant for the approved profile and session. QE must bind the verified engine and disposable launch evidence into the approved configuration and independently check exact daemon and runner artifacts. A configuration digest alone supplies no OS proof. The one-run public source waiver remains the applicable deployment limitation.

The Kubernetes declaration remains a separate governed proof under its own repository. This candidate supplies no application-to-deployment join or image provenance. The Developer used controlled transport and fabricated render-only commands. No inference ran and no approved benchmark text was sent to Ollama.
