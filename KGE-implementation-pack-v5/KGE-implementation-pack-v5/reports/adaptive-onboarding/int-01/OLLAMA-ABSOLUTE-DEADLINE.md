# INT-01 · Ollama absolute deadline correction

## Candidate

Engine `2e1347bcc7364e9f7a15ee526bbaaffaae908a36`, normalized production Python digest `bab1f45f944ca95db0a24515b1bd66ac3ef63d12139489d28fbb3614e650056d`. The Ollama role adapter now registers the existing deadline-aware callback. The factory supplies its absolute monotonic engine deadline, and the callback takes the earlier of that deadline and the configured adapter cap. Both tag admission and chat use that bound. The transport checks again after admission, immediately before HTTP dispatch and after receipt of an in-flight response. It discards a late response. Direct callers retain the configured timeout, including the 30-second default. Shared invocation, role admission, model pin, source policy, structured response and usage contracts are unchanged. [Approved task](../../../tasks/INT-01-governed-model-provider-integration.md#active-handoff--ollama-deadline-fix-and-bounded-retest)

## Offline validation

The retained probes reproduced the parent defect before the change. Generation reached one mock POST 1.781 ms after the deadline, and verification reached one 7.665 ms after it, even though both callers reported `MODEL_TIMEOUT`. The unchanged high-level probe on the corrected archive reported `MODEL_TIMEOUT` and `mockChatReachedAfterTimeout: false`.

A threaded HTTP double observed one tag GET and zero chat POSTs per role when admission was held past the caller's timeout. Ordinary generation and verification each performed one GET and one POST and returned the exact source-free fixture plan and 11 synthetic usage tokens. All tracked worker threads joined. Deterministic controls ran both roles at the actual HTTP request boundary, including worker entry exactly at the deadline, connection construction crossing the deadline, delayed admission and a dispatched in-flight POST that returned late. Late worker entry made zero requests. Delayed admission and connection construction made zero POSTs. The in-flight control recorded one on-time POST and a timeout with zero retries. It does not establish real server cancellation. Positive direct-adapter controls retained the adapter cap with and without a later engine deadline. No real network requests, provider inference or source bytes were used.

All 45 focused engine tests passed on the frozen pin, including model transport, separate role admission, adaptive planning and execution, fixture qualification and the Codex transport regression.

## Independent retest and cleanup

After independently confirming the timing controls, QE owns the approved repeat on the same Ollama `0.40.16` binary and exact local `qwen3.5-9b-8k:latest` model and 8,192 context pinned in the [prior QE results](local-ollama-evaluation-qe-results.json). Use the disposable literal-loopback daemon and process-scoped `OLLAMA_NO_CLOUD=1`. Give each role one source-free diagnostic with its own 120-second bound and zero retries. The unchanged `model diagnose` command hardcodes a 30-second factory window and stops on the first role failure. For the approved retest, use local scratch tooling with the existing diagnostic grant and independent role validation, `timeoutSeconds=120` for each adapter and a separate `factory.invocation(120, 1)` with `diagnostic_request(role)` for each role. Validate the returned plan against the same diagnostic contract. Let any in-flight work clear or tear down the disposable lane before the other role. Record whether each POST dispatched before timeout, the returned plan and measured or unknown usage, and the host and model resource telemetry.

The synthetic end-to-end fixture remains conditional on two valid structured diagnostic replies and independent source-bearing admission. Preserve the first failure if either condition fails. On exit close test-owned terminal sessions and the disposable daemon and helpers, and verify its listener closed. Developer created no daemon or interactive terminal for this correction. Codex guards, GitHub smoke and AR05-V2-CDE remain outside the retest.

## Reproduction

Use a fresh archive from the repository root on Windows. Developer used Python 3.14. The unchanged high-level probe and the following adaptation of the original QE HTTP double are offline. The adaptation changes the expected result, joins its worker threads and leaves the QE file intact.

```powershell
$repo = (Get-Location).Path
$scratch = "$repo/demo-output/int01-ollama-deadline-$([guid]::NewGuid())"
$engine = "$scratch/engine"
$pin = '2e1347bcc7364e9f7a15ee526bbaaffaae908a36'
$reports = "$engine/KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding"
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
    $tests = @('test_model_provider', 'test_adaptive_planning', 'test_fixture_qualification',
               'test_model_codex', 'test_adaptive_guided', 'test_adaptive_v1r')
    & $py -B -m unittest @tests -q
    if ($LASTEXITCODE) { throw 'Focused engine tests failed' }
    & $py -B "$reports/qa-baseline/provider_deadline_probe.py"
    if ($LASTEXITCODE) { throw 'High-level deadline probe failed' }
    $variant = @'
import sys
from pathlib import Path

path = Path(sys.argv[1])
source = path.read_text(encoding="utf-8").replace("from threading import Event", "from threading import Event, Thread")
source = source.replace(
    '    with patch("kge_v5.providers.model_ollama.http.client.HTTPConnection", Connection):',
    '''    workers = []
    def tracked_thread(**kwargs):
        worker = Thread(**kwargs)
        workers.append(worker)
        return worker

    with (patch("kge_v5.providers.model_ollama.http.client.HTTPConnection", Connection),
          patch("kge_v5.execution.Thread", side_effect=tracked_thread)):''')
start = source.index("            release.set()")
end = source.index("\nprint(json.dumps", start)
source = source[:start] + '''            release.set()
            for worker in workers:
                worker.join(4)
                assert not worker.is_alive()
        assert admitted.is_set()
        expected = [("GET", "/api/tags")]
        if mode == "intact":
            expected.append(("POST", "/api/chat"))
            assert post.is_set() and finished.is_set() and sends[-1][-1] < deadline
        else:
            assert not post.is_set() and caller_returned >= deadline
    assert [row[:2] for row in sends] == expected
    return {"role": role, "control": mode, "disposition": disposition,
            "fixturePosts": int(post.is_set()), "realNetworkRequests": 0, "sourceBytes": 0}
''' + source[end:]
exec(compile(source, str(path), "exec"), {"__name__": "__main__"})
'@
    $variant | & $py -B - "$repo/demo-output/ollamaqe/http_deadline_control.py"
    if ($LASTEXITCODE) { throw 'Threaded HTTP deadline control failed' }
} finally {
    Pop-Location
}
```
