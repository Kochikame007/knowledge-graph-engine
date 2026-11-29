# INT-01 · Ollama socket-send deadline

## Candidate

Engine `a2a9b9a7fb181208921b8ec874836762ce5b8d6f`, normalized production Python digest `1b6fdf8563a06fb9f98c83e07aaaac1265d54973a23ea40f2374776ba89e1a01`. Ollama now opens the loopback socket under the remaining absolute deadline before asking the HTTP client to send. It rechecks the deadline after connection setup and before each socket write, with the socket timeout limited to the remaining budget. The guard covers both the header and body writes. The existing receipt deadline check, direct caller defaults, role contracts and loopback admission remain in place. [Architect handoff](../../../tasks/INT-01-governed-model-provider-integration.md#architect-disposition--socket-send-boundary)

## Offline timing results

The unchanged independent probe reproduced the parent defect for both roles. With deadline 101.0, the mock connection returned at 101.125 and the real HTTP client wrote both POST chunks at that time. The corrected archive's variant kept the same injected clock and actual HTTP client. It observed one tag GET per role and zero chat header or body writes after late connection setup. The ordinary paths sent the exact plan request and returned the expected role plan with 11 synthetic tokens.

The checked-in tests also cover expiry during socket timeout setup, expiry between an on-time header and the body, and a fully dispatched on-time POST whose reply arrives at expiry. The first case writes no POST bytes. The second preserves the observed on-time header and withholds the late body. The third records an in-flight timeout after one POST and zero retries. These controls make no claim about cancellation of an already dispatched real request. The earlier delayed-admission and late-worker tests passed, and all 46 focused engine tests passed. All transport controls used double sockets or double HTTP connections, and the threaded workers joined. Developer made zero provider calls, sent zero source bytes and started no daemon or interactive terminal.

## Capture-first preparation and live hold

The offline `ollama_capture_first.py` helper writes and flushes the source-free role outcome and resource telemetry to a fresh local capture before reading or parsing the secondary access log. It keeps that capture if parsing fails. Its self-check uses the retained GIN line plus synthetic Windows-path, non-success HTTP and malformed-row fixtures. It recovered HTTP 200 and 500 completions and proved the malformed log left the captured outcome and telemetry intact. A future runner can mark the log byte offset before a role, persist its process result and sampled telemetry, and pass the new log segment for parsing afterward. A parse failure leaves dispatch and completion unknown unless independently observed. QE can integrate the helper into its own disposable runner and independently review the resulting capture path and cleanup before requesting further authorization.

The earlier real acquisition POST already dispatched and Ollama logged HTTP 200 at about 110 seconds. The KGE plan and usage record were lost in the scratch parser and verification never dispatched. A new live request must name that earlier dispatch, the exact model and binary pins and the unchanged once-per-role 120-second limits. Renewed provider calls and source use remain held. Preserve any evidence before removing temporary files, and close only the test-owned terminals, daemon and helpers. [Independent prior findings](OLLAMA-ABSOLUTE-DEADLINE-QE.md)

## Reproduction

Developer used Python 3.14 on Windows and a clean archive. Use the [previous archive setup and digest commands](OLLAMA-ABSOLUTE-DEADLINE.md#reproduction) with `$pin` set to `a2a9b9a7fb181208921b8ec874836762ce5b8d6f` and a fresh scratch directory. The tests listed in that report cover the new checked-in socket and older request-entry cases. Reuse its archive and environment setup. For the retained HTTP/socket probes, use the following compatibility variant in place of its prior request-entry variant. It keeps the original probe files intact and adds socket interfaces expected by the fixed transport.

```powershell
Push-Location $engine
try {
    & $py -B "$reports/qa-baseline/provider_deadline_probe.py"
    if ($LASTEXITCODE) { throw 'Historical deadline probe failed' }
    $variant = @'
import sys
from pathlib import Path

for item in sys.argv[1:]:
    path = Path(item)
    source = path.read_text(encoding="utf-8")
    if path.name == "lazy_connect.py":
        source = source.replace("        def setsockopt(self, *args):", """        def settimeout(self, timeout):
            assert timeout == ceiling - clock and timeout > 0
        def setsockopt(self, *args):""")
        source = source.replace('    assert [method for _, method in writes] == ["GET", "POST", "body"]',
                                '    assert [method for _, method in writes] == (["GET"] if delayed else ["GET", "POST", "body"])')
        source = source.replace("    post_at = writes[1][0]", "    post_at = None if delayed else writes[1][0]")
        source = source.replace("    assert (post_at >= ceiling) == delayed",
                                "    assert post_at is None or post_at < ceiling")
        source = source.replace('"httpPostBodyAt": writes[-1][0]',
                                '"httpPostBodyAt": None if delayed else writes[-1][0]')
    else:
        source = source.replace("        def request(self, method, path, *args):", """        def connect(self):
            self.sock = None  # This earlier probe replaces request itself.
        def request(self, method, path, *args):""")
    exec(compile(source, str(path), "exec"), {"__name__": "__main__"})
'@
    $variant | & $py -B - "$repo/demo-output/ollamafixqe/lazy_connect.py" "$repo/demo-output/ollamafixqe/recheck_http.py"
    if ($LASTEXITCODE) { throw 'Socket or request-entry control failed' }
    & $py -B "$reports/int-01/ollama_capture_first.py" "$repo/demo-output/ollamafixqe/host-smoke-120.json"
    if ($LASTEXITCODE) { throw 'Capture-first fixture failed' }
} finally {
    Pop-Location
}
```
