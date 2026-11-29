# INT-01 live synthetic RPC confirmation

**PASS for the authorized synthetic fixture at `d87a2e59771c1d611e1eca3e9596e09cbfabc915`.** Fresh local Qwen calls completed the ordinary guided lifecycle and the reviewed graph scored **10/10** against the pre-existing independent reference. Precision and recall were both 100% on this ten-fact reference. The specified scope consists of two fabricated Protobuf files and one repeated fixture.

## Pins and run boundary

- Authorization checkpoint `4158aa10bd44c38e5b06dd381292d7c961d1e8fd`. The engine ran from a Git archive on Windows under Python 3.12.14. The approved source was pin `87de748bcc1ed1e2183c6f31fa783c85ffd4c38b`, tree `529c3d303ef0a80be9e45a4782c24b15f3529d92`. Both checkout checks showed a clean worktree. Only `catalog.proto` and `types.proto` were admitted.
- Ollama `0.40.16`, executable SHA-256 `4ccefcbfecc50fb6526471adabbc20869dd614e29e351120b15083cb174b0b8a`. Model `qwen3.5-9b-8k:latest`, digest `5852b52876b93f88a1d3b8f6a9888e3f6f904a38dff024a18f28831f6cbc1048`. The private daemon reported 8,192 context, literal loopback and cloud disabled. Process-level outbound enforcement remains unverified under the synthetic-only exception.
- Preflight withheld dispatch when the verification destination grant was removed. The approved run used distinct acquisition and verification roles, two sequential 240-second calls per role at most, a 600-second guided job ceiling and zero retries. First packets carried no source excerpts. Each second packet carried only its role's 575 approved UTF-8 bytes from the two files.

## Fresh calls

| Role and turn | Disposition | Elapsed | Prompt | Completion | Total |
| --- | --- | ---: | ---: | ---: | ---: |
| Acquisition 1 | Read both approved files | 12.797 s | 1,676 | 162 | 1,838 |
| Acquisition 2 | Submit | 38.407 s | 2,668 | 1,331 | 3,999 |
| Verification 1 | Read both approved files | 5.516 s | 1,417 | 164 | 1,581 |
| Verification 2 | Submit | 30.296 s | 2,419 | 1,042 | 3,461 |

All four generated HTTP 200 and carried `think:false`. No response carried a thinking field. Captured and admitted usage agreed at 10,879 tokens, comprising 8,180 prompt and 2,699 completion tokens. Each fresh response's raw message content and parsed plan matched the corresponding earlier recorded reply exactly. These were fresh requests to the running local daemon. This single repeat gives no evidence for unfamiliar fixtures or different outputs.

Acquisition proposed two interfaces and three operations. Verification supplied three independent operation witnesses. Native proof supported `Inventory.Lookup` and `Health.Check`. It rejected `Inventory.Missing` with `MISSING_TYPE_DEFINITION`. The stand-alone interface proposals stayed unverified. The two proved operations independently furnished exact native citations for the two interface and two message declarations, and supplied all four schema links through the corrected provenance.

## Publication and blind score

Activation before approval returned `APPROVAL_REQUIRED`. Separate store review, reviewer approval and publisher activation produced `rev:056b352da7be6c47d32cd1ed747790b5084b674aa37d2949049b1184bf7b112a`, matching the accepted offline replay revision. Two independent graph checks with both source readers blocked found ten matches, zero missing, zero incorrect and zero query source reads, including both directions for all four links. Six citations rehashed from pinned Git outside scoring, comprising four exact declaration ranges and two whole-file witnesses. The four derived citations also passed individual denial controls.

## Evidence and cleanup

Retained files are under `demo-output/ollamaorderliveqe`. The live command used the retained capture-first runner `python -B launcher.py <pinned Ollama executable> p guided_fixture.py ../ise/proposed-source run`, with an engine-label-only change to the copied guided fixture. Claims, transport outcomes, usage and the guided review are in `run/`. The daemon and cleanup evidence is in `launch.json`. For offline reproduction use the frozen engine with `GIT_CONFIG_COUNT=0` and `PYTHONPATH=.;tests/v5`. Run `python -B ../strict_graph.py ../run/graph.json` and `python -B ../score_graph.py ../reference.json ../run/graph.json ../../ise/proposed-source`. The unchanged scorer and reference were compared byte-for-byte with the earlier independent copies via SHA-256.

The disposable process tree stopped, port `49348` closed, its scratch directory was removed, and the ordinary daemon retained version `0.40.16` and zero loaded models. No real repository source was sent to a model. Host settings, Codex, shared production work and GitHub workflows were preserved. Sock Shop source-bearing qualification and the guided HTTP provider-inventory hold remain separate.
