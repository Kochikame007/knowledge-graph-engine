# INT-01 · Ollama effective role budget and first read

## Frozen candidate

Engine `2138baf4665d88b010bb2986c84b5ffe1e5949f1`, normalized production Python digest `1cf57bd41e774bdf0de0924c8c07b6cbca2cbf58e859ada8ea0a86d807ec525a`. The candidate contains the approved [synthetic-fixture correction](../../../tasks/INT-01-governed-model-provider-integration.md#active-handoff--effective-role-budget-and-first-read). Its parent `860b1a4` is the intervening documentation-only descendant of `bac4591`. No subsequent source milestone is part of this candidate.

The earlier run advertised four calls, then three, while its host wrapper permitted two, then one. Acquisition listed inventory, read the two files, and ran out of calls before submitting. The old engine counted a third invocation attempt that the wrapper denied before transport. [Prior independent run](OLLAMA-FABRICATED-FIXTURE-QE.md)

The optional Ollama setting `"adaptiveRoleCalls": 2` declares a real per-repository cap through the existing role adapter. Set it on both roles in the approved scratch profile. The engine uses the cap when it calculates the role job limit, the scope's packet budget and the factory cap. Each scope checkpoints its spent calls before invocation, and resumed scopes subtract those calls from the same bound. The option changes the adapter version so a plan approved against the previous profile cannot silently adopt the new allowance. Existing Ollama settings without the option, standard profile defaults and the supervised and fixture qualification limits keep their prior behavior.

For the opted-in two-call path, the first packet with eligible offered paths requests a direct read plan and skips inventory/search. The final packet instructs the role to submit with no tool actions or report insufficient evidence. Verification gets only the same scope's samples rechecked with its own tools, and its own feedback. Existing evidence, candidate and witness validation still decides the outcome. If a model ignores the instruction and asks for more work on its final call, the engine stops at the cap. This guidance supplies no reference answers.

## Offline results

The guided test exercised the ordinary Ollama adapter with a transport double and guarded against real HTTP access. It interrupted and reopened each role after saving the first read plan and before the read tools ran. Both roles advertised two calls, then one. Each made exactly two mock chat dispatches, read `catalog.proto` and `types.proto` on its first plan, and submitted on its second. Verification received its own source feedback and no acquisition output. The normalized fixture file hashes matched the approved Git blobs in the prior report.

Separate review and publication produced the exact ten fabricated facts, with both snapshot readers blocked while inspecting the published graph. A non-submitting acquisition ended with `MODEL_LIMIT` at two attempts and zero verification calls. An out-of-scope locator returned `UNSAFE_PATH` before any role-tool source read. The older deadline probe still reported timeout and zero late chat. All these controls were offline and source-free with respect to transport.

All 54 focused engine tests, 31 supervised and offline profile compatibility tests, and 20 comparator tests passed on the frozen archive. No Developer daemon or interactive terminal was opened, and all test processes exited.

## Independent rerun

QE should freeze the exact candidate and verify both role packets, dispatch counts, separate evidence flows, restart, wrong scope and non-submitting controls. In a fresh copy of the prior scratch guided driver, add `"adaptiveRoleCalls": 2` to both Ollama provider settings and update the frozen engine pin. Preserve its separate per-role no-retry guard and capture-first behavior. A `dataclasses.replace` wrapper around the adapter retains the new field.

After offline clearance, the Owner-authorized run uses only clean synthetic fixture `87de748bcc1ed1e2183c6f31fa783c85ffd4c38b` and tree `529c3d303ef0a80be9e45a4782c24b15f3529d92`. Keep the reviewed binary and model envelope of Ollama `0.40.16`, `qwen3.5-9b-8k:latest` at the archived digest, effective 8,192 context, literal-loopback disposable daemon with cloud disabled, 500-second guided job and two sequential 120-second calls per role maximum with zero retries. The prior synthetic-only outbound limitation still applies. Keep the reference outside both roles. Use normal approval and publication, then score the exact ten facts with both graph source readers blocked, or report the first blocker. Retain usage, timing and telemetry before log parsing and close only the test-owned processes and terminals. Developer did not run the live fixture. [Approved pins, telemetry and cleanup baseline](OLLAMA-FABRICATED-FIXTURE-QE.md)

## Reproduction

Run from the repository root on Windows and archive the engine commit. Developer used Python 3.14. For `$py` use the actual interpreter location if necessary.

```powershell
$repo = (Get-Location).Path
$scratch = "$repo/demo-output/int01-role-budget-$([guid]::NewGuid())"
$engine = "$scratch/engine"
$pin = '2138baf4665d88b010bb2986c84b5ffe1e5949f1'
$pack = "$engine/KGE-implementation-pack-v5/KGE-implementation-pack-v5"
$reports = "$pack/reports/adaptive-onboarding"
$py = 'python'
New-Item -ItemType Directory -Path $engine | Out-Null
git archive --format=tar --output="$scratch/engine.tar" $pin
if ($LASTEXITCODE) { throw 'Engine archive failed' }
tar -xf "$scratch/engine.tar" -C $engine
if ($LASTEXITCODE) { throw 'Engine extraction failed' }
$env:GIT_CONFIG_COUNT = '0'
$env:PYTHONPATH = '.;tests/v5'
Push-Location $engine
try {
    @'
from pathlib import Path
from hashlib import sha256
from kge_v5.sources.registry import _digest
print(_digest({p.as_posix(): sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
               for p in Path("kge_v5").rglob("*.py")}))
'@ | & $py -B -
    if ($LASTEXITCODE) { throw 'Production digest failed' }
    $tests = @('test_ollama_role_budget', 'test_model_provider', 'test_adaptive_tools',
               'test_adaptive_planning', 'test_fixture_qualification', 'test_model_codex',
               'test_adaptive_guided', 'test_adaptive_v1r')
    & $py -B -m unittest @tests -q
    if ($LASTEXITCODE) { throw 'Focused engine tests failed' }
    & $py -B -m unittest test_supervised_exchange test_offline_qualification test_supervised_relay -q
    if ($LASTEXITCODE) { throw 'Profile compatibility tests failed' }
    & $py -B "$reports/qa-baseline/provider_deadline_probe.py"
    if ($LASTEXITCODE) { throw 'Deadline probe failed' }
    & $py -B -m unittest discover -s "$reports/bench-02r" -q
    if ($LASTEXITCODE) { throw 'Comparator tests failed' }
} finally {
    Pop-Location
}
```
