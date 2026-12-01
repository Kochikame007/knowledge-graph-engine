# Packaged demo pairing recovery

Implementation `653930e4bfe183994d9579ff6223f981eeeb3710`, engine tree `651856ff030ccd01bd1a4007b06fe898aa09f0e1`. Scope is defined in [Packaged pairing recovery](local-demo-freshness.md#packaged-pairing-recovery).

The first role request starts that role’s listener and one-use pairing window. Repeat lookup retains the same listener, paired cookie and code lifetime. If pairing or the session becomes unavailable, the packaged page and quickstart direct the operator to `restart <role>` and the newly printed URL. Restart uses the same run root and replaces only that role’s listener. Shared pairing expiry, attempt limits and authorization stay in the existing pairing implementation.

## Developer verification

On Windows, from the exact implementation checkout with Python and Git for Windows available:

```powershell
$archive = Join-Path ([System.IO.Path]::GetTempPath()) ('kge-pairing-' + [guid]::NewGuid() + '.zip')
try {
    python -B tools/build_local_demo.py 653930e4bfe183994d9579ff6223f981eeeb3710 $archive --freshness
    if ($LASTEXITCODE) { throw 'Package build failed' }
    python -B tests/v5/local_demo_package_replay.py $archive --pairing-only
    if ($LASTEXITCODE) { throw 'Pairing replay failed' }
} finally {
    if (Test-Path -LiteralPath $archive) { Remove-Item -LiteralPath $archive }
}
$env:PYTHONPATH = '.;tests/v5'
$env:GIT_CONFIG_COUNT = '0'
python -B -m unittest test_cli.CliTests.test_native_workspace_unconfirmed_creation_withholds_restart
node --check tests/v5/native_browser_smoke.cjs
```

- The launcher sequence probe verified that the first listener starts after the first role input and quit closes the launcher. The fresh extraction replay passed through `Start-Demo.ps1` and checked local status before pairing, role-specific page markup, successful first pairing, consumed-code denial, repeat lookup with the original cookie still usable, and restart with a fresh endpoint and code. The original endpoint became unavailable and the reader’s endpoint and cookie remained valid. The replay created no session or publication. Quit closed the listeners and the extracted files matched the initial snapshot.
- The unconfirmed-creation restart regression passed, and Node accepted the smoke driver syntax. The browser smoke assertions now check the applicable packaged or ordinary guidance.
- The disposable test ZIP contained 149 entries, 384,843 bytes and SHA-256 `ac5adb476b6d23a0c29847eefca88605ec4bfd6109156f8044de3c0fa778fed1`. The accepted freshness delivery and archived copy both rehashed to `f592bb12487bb55c2a4bbcdf691188a5127b5a22e886859bbe75303401adae14`. The accepted base ZIP rehashed to `edc23e5aa5b83df7b2b509235a22c1ca5cc9b9c8d8b15b88be5e7ff3fb457883`.

The next integrated gate covers real elapsed time beyond 120 seconds, the live Edge expiry and restart guidance, and return to the same persisted run across roles. Developer verification used fabricated sources and a disposable local extraction. No delivery ZIP was replaced and the Sponsor’s workspace was outside the replay.
