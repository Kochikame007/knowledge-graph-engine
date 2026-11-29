# INT-01 Ollama thinking control · independent QE

**Recommend scoped acceptance of the thinking control at `d66337f9eb8556a1b604cfff0915551790427893`. The genuine synthetic benchmark published 4/10 and did not pass the ten-fact gate.** All four calls completed with `think: false`. Qwen omitted the operation witnesses needed to publish the two RPCs and four schema associations. [Developer candidate](OLLAMA-THINKING-CONTROL.md) · [Structured run and graph results](ollama-thinking-control-qe-results.json)

## Offline gate

A clean exact archive on Windows reproduced normalized provider SHA-256 `e628fd7f5bd74ff41b2ae259c5df618a114f627d85773c1a423f208b3cde04dc`. All **23** tests passed. Offline checks covered both roles, absent/true/false settings, invalid values, exact wire preservation for unset settings, explicit boolean on chat only, distinct profile identity and rejection before dispatch when either saved role's setting changed. Existing source-pin, destination, deadline and restart controls also passed. The frozen patch changes production only in the Ollama provider.

## Genuine synthetic calls

The only allowed source was clean fabricated checkout `87de748bcc1ed1e2183c6f31fa783c85ffd4c38b`, tree `529c3d303ef0a80be9e45a4782c24b15f3529d92`, limited to `catalog.proto` and `types.proto`. Negative preflight without the verification destination returned `VERIFICATION_EGRESS_DENIED`. Positive preflight restored the independently bound grant. The ten-fact reference was excluded from both roles.

The disposable Ollama `0.40.16` binary matched SHA-256 `4ccefcbfecc50fb6526471adabbc20869dd614e29e351120b15083cb174b0b8a`, and the daemon listened at `127.0.0.1:56681` with cloud disabled. The approved local `qwen3.5-9b-8k:latest` matched digest `5852b52876b93f88a1d3b8f6a9888e3f6f904a38dff024a18f28831f6cbc1048`, effective 8,192 context. Two calls per role, 240 seconds per call, 600 seconds guided, zero retries. Process-level non-loopback egress enforcement remained unverified under the synthetic-only exception.

- **Acquisition 1**, 13.172 s. Valid `CONTINUE` requested direct reads of the two advertised files. 1,676 prompt and 162 completion tokens.
- **Acquisition 2**, 43.063 s. Valid tool-free `SUBMIT` attempted two interfaces, two schemas and three operation candidates. 2,554 prompt and 1,433 completion tokens.
- **Verification 1**, 5.688 s. Valid `CONTINUE` independently requested both approved reads. The packet contained no acquisition output, objective or prior feedback. 1,417 prompt and 164 completion tokens.
- **Verification 2**, 25.766 s. Valid tool-free `SUBMIT` returned two interface and two schema witnesses. 2,295 prompt and 847 completion tokens.

All four HTTP completions were 200. The adapter submitted explicit top-level `think: false` on all four calls. No returned message had a `thinking` field. Each role saw the exact 575 approved bytes (433 and 142 by file) only on its own second call, verified by byte comparison with pinned Git. The capture-first records retained the exact plans, 7,942 prompt and 2,606 completion tokens, 10,548 total. Fully measured usage matched the admitted adapter results. No result was rejected at the wire or adapter plan-shape boundary.

## Governed graph and first remaining failure

The three acquisition operation candidates used method names in `name` and interface names in `operation`. They omitted request and response schema references. Verification produced zero operation witnesses. Reconciliation withheld all three as `NO_INDEPENDENT_WITNESS`, including the negative fixture's missing-type RPC. Both interfaces and both schemas passed independent source proof. These observations establish the first failure at semantic operation submission and independent proof, after transport completion. No witness was supplied by QE.

Publication before approval was denied. The separate reviewer approved, and the publisher activated `rev:31017043be9e19e7921b9409ab086f7c1c54bdd933433efc685c6bd2d1f1a23a`. With both source readers blocked, exact canonical graph scoring found **4 matched, 6 missing, 0 incorrect**, precision **1.00** and recall **0.40** in the frozen fixture. Published matches were `Inventory`, `Health`, `StockRequest` and `StockResult`. Missing were `Inventory.Lookup`, `Health.Check` and their four request/response links. Both readers made zero calls. QE rehashed both decisive graph citations outside the query phase. The prior scripted 10/10 remains a separate control. Live transport and partial governed publication passed, while the ten-fact benchmark remains incomplete.

## Cleanup and evidence

The GPU offloaded 32 of 33 layers. Across 104 samples, first loaded observation was 9.922 seconds, peak GPU use was 7,311 MiB with 646 MiB free, and available RAM reached 1,960 MiB. The test launcher and role process exited. Disposable daemon task-tree cleanup succeeded, the listener closed, and scratch was removed. The ordinary daemon still reported version 0.40.16 and zero loaded models, matching baseline. The source checkout stayed clean. Codex, workflows, host settings and the unrelated benchmark edit were preserved.

Exact frozen archive, scratch driver, raw role request and response captures, published graph, graph scorers and launcher logs are under `demo-output/ollamathinkqe`. The [offline reproduction](OLLAMA-THINKING-CONTROL.md#offline-reproduction) applies with the frozen archive and Windows bundled Python 3.12.14. The approved live run is complete. The separate Sock Shop annotation and conditional join findings are in the [offline proof report](SOCK-SHOP-POST-HTTP-PROOF-QE.md).
