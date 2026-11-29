# INT-01 Ollama explicit thinking control

The provider-only correction implements the offline handoff approved at `5047034071dbe7e627bd47d2d28ee4ef465d7871`. The previous synthetic qualification ended at the 8,192-token context limit with incomplete plan JSON. The exact installed tag's QE metadata reported boolean thinking support with default true. [Prior QE evidence](OLLAMA-SYNTHETIC-240S-QE.md)

Configure `"think": false` on each Ollama role in the approved disposable profile. KGE also accepts explicit `true`. Other values, including null, strings and integers, return `INVALID_HOST_CONFIG`. An explicit boolean is part of the adapter version and is sent as the top-level `think` field on `POST /api/chat` only. An unset profile keeps its existing adapter version and request body. Model admission, context limits, plan validation, source authorization, deadlines and no-retry behavior follow the existing paths. [Ollama thinking API](https://docs.ollama.com/capabilities/thinking)

The controlled HTTP transport exercised both independent roles with absent, false and true values. The complete decoded request body differed only by the opted-in field, and usage was still carried separately from the plan. The guided interrupted checkpoint tests changed the generation role to true and separately removed the setting from verification. Each stale-plan resume dispatched zero transport requests. The retained legacy restart test confirmed that unchanged roles could resume through publication.

The isolated provider build passed 17 focused transport and guided budget tests and six adaptive compatibility tests. The normalized production file SHA-256 is `e628fd7f5bd74ff41b2ae259c5df618a114f627d85773c1a423f208b3cde04dc`.

## Offline reproduction

Run from the frozen provider candidate root using the existing Python. Use the tracked `fixtures/adaptive-v1r` subtree if exporting a partial checkout.

```powershell
$env:PYTHONPATH = '.;tests/v5'
$env:GIT_CONFIG_COUNT = '0'
python -m unittest test_model_provider test_ollama_role_budget
python -m unittest test_adaptive_v1r
```

The Developer replay uses HTTP doubles and no daemon. Independent QE should first clear the frozen offline controls. The separately authorized fresh synthetic run uses the same tracked two-file fixture, digest-pinned local model and daemon, 8,192-token context, at most two calls per role, 240 seconds per call, 600 seconds for the guided job and zero automatic retries. Check the actual resolved thinking mode and returned signal, separate total provider usage from usage admitted by KGE, and score the full governed graph with source readers blocked. This correction provides no evidence of live output capacity or real-source admission.
