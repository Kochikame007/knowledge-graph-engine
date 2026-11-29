# INT-01 shared native RPC declaration citations

This checkpoint addresses the [QE hold](OLLAMA-NATIVE-RPC-DEPENDENCIES-QE.md) recorded at `0b36e50beede110bf6a928cabf165c65e582b1f1`. Newly sealed native RPC reviews use version 2 dependency provenance. A shared interface and a shared schema each carry their own exact declaration citation. Each operation and its schema associations use that operation's full witness evidence and its own declaration citations. An operation needs its own native proof before it can use a derived dependency. Conflicting source declaration locations leave the dependency unresolved. Historical reviews keep their original projection.

The focused sibling test denies the first operation's schema evidence. The other operation and its two schema links remain visible with the same shared interface in both projection orders and when published alone. The denied sibling stays hidden. All 15 focused tests passed.

The unchanged captured Qwen plans again published two interfaces, two messages, two operations and four links. The missing-type witness stayed withheld. All four declaration citations were rehashed, and policy denial withheld affected links with both graph readers blocked. The corrected replay published `rev:056b352da7be6c47d32cd1ed747790b5084b674aa37d2949049b1184bf7b112a`. The older malformed plans retained their byte-identical four-fact graph at `rev:cf1bc305bef06adfd8b109bc76d836fa7fb627778d11ad26d84db2aa33fe2eba`. Both replays used zero provider requests.

```powershell
$env:PYTHONPATH = '.;tests/v5'
$env:GIT_CONFIG_COUNT = '0'
python -m unittest test_native_rpc_dependencies test_adaptive_verification test_adaptive_v1r
$probe = 'KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-01/ollama_rpc_claim_replay.py'
python $probe demo-output/ise/proposed-source demo-output/ollamarpcqe --expect-derived
python $probe demo-output/ise/proposed-source demo-output/ollamathinkqe
```

Use absolute fixture and capture paths in a frozen engine checkout. Independent QE and authorization for further inference remain separate.
