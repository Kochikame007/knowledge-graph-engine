# INT-01 RPC operation guidance · independent QE

**The offline correction passed. The real synthetic benchmark did not meet its ten-fact gate.** With `think: false`, both roles finished within the approved envelope. They provided matching operation signatures, but their combined submissions left out the declarations needed to project those operations. The reviewed publication contained only the repository root. [Candidate](OLLAMA-RPC-OPERATION-GUIDANCE.md) · [Structured results](ollama-rpc-operation-guidance-qe-results.json)

## Offline qualification

QE used the clean archive of `a6ebc9334dca916c7600ec2da16d880510c8aaae` on Windows with bundled Python 3.12.14. All **35** tests passed. Only shared adaptive instructions and the opt-in checkpoint marker changed in production. Initial read instructions, unopted roles, provider transport and witness/source-proof rules retained their existing behavior. The fictional example passed the validator and carries no fixture facts. Stale checkpoint controls withheld transport. The archived capture replay fed the four historical plans through the ordinary guided path with the same source feedback and observation IDs. It withheld all three malformed operation claims and published two interfaces and two schemas at `rev:cf1bc305bef06adfd8b109bc76d836fa7fb627778d11ad26d84db2aa33fe2eba`, with zero HTTP or graph-source reads. The complete scripted control inside the focused suite published ten facts.

## Real synthetic replay

Owner handoff `56b0b4005555a7820b70700eabf5e0bf337a0980`. Only the fabricated Git pin `87de748bcc1ed1e2183c6f31fa783c85ffd4c38b`, tree `529c3d303ef0a80be9e45a4782c24b15f3529d92`, supplied content. Negative preflight without verifier egress returned `VERIFICATION_EGRESS_DENIED`; both exact role grants were then restored. The disposable cloud-disabled local daemon bound `127.0.0.1:51799`. Ollama `0.40.16` binary digest `4ccefcbfecc50fb6526471adabbc20869dd614e29e351120b15083cb174b0b8a` and Qwen `qwen3.5-9b-8k:latest` digest `5852b52876b93f88a1d3b8f6a9888e3f6f904a38dff024a18f28831f6cbc1048` matched. Effective context was 8,192. Two sequential calls per role, up to 240 seconds each, 600-second guided ceiling, zero retries. Process-level outbound enforcement remained unverified and only the authorized fabricated source was used.

- **Acquisition 1**, 13.625 s, **1,838 tokens** (1,676 prompt plus 162 completion). `CONTINUE` requested the two approved reads.
- **Acquisition 2**, 40.672 s, **3,999 tokens** (2,668 plus 1,331). Tool-free `SUBMIT` proposed two interfaces and three operations, with the enclosing interface in `name`, the method in `operation`, and both nested schema references. It submitted no schema declarations.
- **Verification 1**, 5.797 s, **1,581 tokens** (1,417 plus 164). `CONTINUE` requested its own reads. It received no acquisition output or prior feedback.
- **Verification 2**, 31.969 s, **3,461 tokens** (2,419 plus 1,042). Tool-free `SUBMIT` proposed three operation witnesses matching those source signatures. It submitted no interface or schema witnesses.

The four chat requests explicitly set `think: false`. All completed with HTTP 200, valid adapter plans and no returned thinking field. The roles separately received the exactly approved 575 bytes (433 in `catalog.proto` and 142 in `types.proto`) on their final calls, verified against pinned Git. Total reported and admitted usage matched at **10,879 tokens** (8,180 prompt and 2,699 completion). The role plans were retained before daemon log parsing.

## Semantic and graph outcome

Independent proof accepted `Inventory.Lookup` and `Health.Check` witnesses. It rejected `Inventory.Missing` as `MISSING_TYPE_DEFINITION`. The operation claims and witnesses used the intended identity fields. The two interface candidates and the rejected operation lacked accepted independent witnesses. Neither role supplied a standalone schema declaration. The two supported RPC claims did not project because their independently supported owning interfaces were missing. The published graph reports `INTERFACE_DECLARATION_REQUIRED`. A nested schema reference alone does not establish a data contract.

Early publication failed as required. Separate approval and activation produced `rev:5b672d7708fbf7f0c765eb9f94b71c91a4eb9b8669ad50e6476106a38de5d86a`. Blind graph-only checks found no matching semantic facts, **0 matched, 10 missing, 0 incorrect, recall 0.00**. Precision is undefined because the graph published zero comparable predictions. It contains one repository concept, no semantic assertions and no published proof citations to rehash. Both readers were blocked with zero hits. The prior real run published four declaration facts. This run proved two RPC signatures upstream of projection but did not preserve declaration completeness. The first remaining dependency is a role contract that preserves independently evidenced owning interface and schema declarations alongside operations.

## Cleanup

Across 106 telemetry samples the first loaded observation was 9.718 s, peak GPU use was 7,127 MiB with 830 MiB free, and available RAM reached 1,673 MiB. The disposable process tree and test-owned launch processes exited, the listener closed and scratch was removed. The default daemon version and unloaded state matched before and after. No real source was supplied to a model. Host policy, Codex, shared benchmark edits and workflows were preserved.

Retained artifacts are under `demo-output/ollamarpcqe`, including exact engine archive, dry preflight, historical replay, role claims and captures, guided assessment, published graph and both graph scoring outputs. Run the [offline reproduction](OLLAMA-RPC-OPERATION-GUIDANCE.md#offline-replay-and-qe-gate) from the frozen archive. No additional live replay was attempted.
