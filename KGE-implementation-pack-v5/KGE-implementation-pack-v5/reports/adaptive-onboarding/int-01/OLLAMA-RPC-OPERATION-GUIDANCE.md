# INT-01 shared RPC operation guidance

This scoped candidate follows the approved operation guidance at `56b0b4005555a7820b70700eabf5e0bf337a0980`. QE's historical four-call synthetic run published two interfaces and two schemas. Its generation response reversed the RPC identity fields in three attempts, and verification independently omitted operation witnesses. [Historical QE evidence](OLLAMA-THINKING-CONTROL-QE.md)

The two-call profile's final source-informed packet now identifies `name` as the enclosing interface and `operation` as the method. It asks both roles for complete evidenced signatures with local request and response references where supported. A fictional, validator-accepted operation demonstrates the exact shape. The verifier gets an explicit independent enumeration instruction based on its own approved feedback. Initial read-first packets and other profiles retain their existing instructions. The new guidance version is part of the opted-in investigation checkpoint binding. Old in-flight checkpoints fail before transport. The model profile, semantic identity, witness matching and proof gates are unchanged.

The offline replay fed the four captured adapter plans unchanged through ordinary guided processing on the exact fabricated pin `87de748bcc1ed1e2183c6f31fa783c85ffd4c38b`. The driver compared each packet's actual source feedback to the historical packet. Both sides used their original observation IDs. The seven submitted claims yielded four published facts. All three malformed operation claims remained unverified as `NO_INDEPENDENT_WITNESS`. The graph contains no RPC operation or schema link and the replay made zero HTTP requests and zero graph-query source reads. Published replay revision `rev:cf1bc305bef06adfd8b109bc76d836fa7fb627778d11ad26d84db2aa33fe2eba`.

All 35 focused adaptive planning, guided role, semantic verification and provider tests passed. The independent scripted two-call-per-role control separately published all ten expected facts, with both source readers blocked. Its verification packet lacked generation output and its claim examples were checked against the live semantic validator. This test describes scripted outcomes only.

## Offline replay and QE gate

```powershell
$env:PYTHONPATH = '.;tests/v5'
$env:GIT_CONFIG_COUNT = '0'
python -m unittest test_adaptive_planning test_ollama_role_budget test_adaptive_verification test_adaptive_v1r test_model_provider
python KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-01/ollama_rpc_claim_replay.py demo-output/ise/proposed-source demo-output/ollamathinkqe
```

Use absolute source and capture paths when running from a separate clean engine checkout. The replay substitutes a recording-backed role adapter before guided execution and blocks HTTP at the client boundary.

After independent offline acceptance, QE has one approved fresh run using the same synthetic pin, model and daemon, `think: false`, 8,192 context, two calls per role, 240 seconds per call, 600 seconds for the guided job and zero retries. Keep references out of both roles. Report the admitted and provider-measured usage, independent verdicts and exact graph-only score. No model ran during Developer verification.
