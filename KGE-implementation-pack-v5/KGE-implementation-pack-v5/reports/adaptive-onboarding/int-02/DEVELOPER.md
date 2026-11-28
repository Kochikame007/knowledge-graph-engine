# INT-02 Developer handoff

**Ready for independent QE.** Parent commit `bca393ecb395f56ae215d02efd8a86a8d2e236b9`. The implementation checkpoint contains the staged INT-02 candidate and the diagnostics-only JSONL hardening. The normalized production Python digest is `a284cbf7d731941c15b1f7d707be77e589abb2abe8a4a3d8423b3a5d570c181d`, computed using the method in the [qualification record](qualification.json).

The parser accepts one thread start, one turn start, one matching completed agent message inside the turn, and one terminal turn completion. It continues to allow reasoning and supported message lifecycle events inside the turn. Invalid event order, missing or repeated events, truncated JSONL, and data after completion fail closed. In-turn tool events retain `MODEL_TOOL_EVENT_DENIED`. The final plan, usage validation and error codes retain their contracts. Guided ingestion and direct provider invocation still reject source-bearing input before dispatch.

## Offline validation

Windows 11 x64, Python 3.14.3 and Git 2.45.1.windows.1. The added lifecycle regression failed against the pre-fix parser for nine subcases, including both Architect reproductions. The same regression passed after the fix. The frozen candidate ran 205 tests across 34 modules, with 203 passing in the sandbox. The two errors occurred during fixture setup, one in temporary Git staging and one in Windows junction creation. Both affected modules passed all 14 tests on the Windows host, completing coverage of all 205 tests. The 50-repository recovery and publication regression passed in the frozen candidate run.

Use a clean checkout at this report's implementation checkpoint. The Windows junction fixture requires a host environment that permits temporary junction creation. The Git setting below applies only to the offline test process and avoids losing empty injected Git configuration values when Windows Python restores its environment.

```powershell
$env:GIT_CONFIG_COUNT = '0'
$env:PYTHONPATH = 'tests/v5'
python -B -m unittest test_model_codex test_model_provider test_adaptive_planning -q
python -B -m unittest discover -s tests/v5 -q
python -B -m unittest test_declarative_acquisition test_source -q
```

The frozen regression run used a separate process and temporary fixture directory per module, with `python -B -m unittest <module> -q`. The provider and planning modules passed 20 tests in that run. The two affected fixture modules were rerun together using the final command above.

## Qualification boundary

The existing [qualification record](qualification.json) describes source-free live measurements on the earlier candidate. This change was tested with synthetic inputs and local fixtures. It has no new inference, model usage, source egress or GitHub workflow execution. Source-bearing qualification is still blocked pending approved isolation, egress and resource limits. See the [Architect handoff and QE criteria](../../../tasks/INT-02-codex-cli-provider.md#architect-disposition-and-developer-handoff).
