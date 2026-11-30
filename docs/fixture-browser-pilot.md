# Fixture browser job checkpoint

The launcher gives an authenticated local operator one browser control for advancing an already reviewed deterministic run on the fabricated eligibility pair. It uses the existing guided run lock. The browser displays the persisted stage, counts, authorized active revision, and the one eligible job. It sends that job’s reviewed plan and exact checkpoint back with a single-use action nonce.

## Prepare the reviewed fixture

Use the [accepted operator walkthrough](local-pilot-walkthrough.md). In its first block, keep the disposable paths and replace the source preparation loop with the following exact fixture setup. Run from the engine root.

```powershell
$env:PYTHONPATH = '.;tests/v5'
$sources = @(
    foreach ($name in 'eligibility', 'eligibility-batch') {
        $checkout = Join-Path $pilot $name
        $pin = python -B -c "from pathlib import Path; import sys; from test_end_to_end import _fixture_git; print(_fixture_git(Path(sys.argv[1]), 'provider'))" $checkout
        if ($LASTEXITCODE -ne 0 -or $pin -ne 'c0bb782d8b075e07cd624063bbf63a06c8cfb419') {
            throw 'The prepared fixture does not match the enrolled source pin'
        }
        @{ repositoryId = "repo:$name"; location = $checkout; commit = $pin }
    }
)
```

Use the walkthrough’s distinct principals and existing CLI commands to enroll and approve both pins, publish the prior revision, and preflight `$run`. Stop before its first `guide run`. Keep the approved plan digest.

## Pair and advance a job

In the foreground terminal, start the launcher under the same operator credential that owns the reviewed session.

```powershell
$env:KGE_ACCESS_TOKEN = $pilotTokens.operator
python -B -m kge_v5 --workspace $knowledge --host-config $hostConfig --json guide serve-pilot $run.id $plan.planDigest
```

Open the literal `127.0.0.1` URL printed by the command. Enter the pairing code in the page within two minutes. The code works once. Select **Advance this job** for the displayed repository. Reload or select **Refresh status** to check the persisted result. Confirm the next job separately. A busy, stale, or unconfirmed result stops the browser action until a status request confirms what is available.

The launcher stops accepting work after ten minutes, 120 served connections, or terminal interruption. A job already admitted may finish its normal checkpoint. The launcher uses the operator’s current host file to check authority on each status read and dispatch. The fixture scope is two distinct local checkouts of the exact enrolled pin in the ordinary deterministic lane. The browser session cookie is HttpOnly and SameSite Strict, scoped to the launcher’s unique local path. A browser that loses that cookie needs a new launcher.

## Publish and read through the CLI

After the page shows both jobs complete and staged, close the launcher with Ctrl+C or continue in a separate terminal. Read `guide status` as operator to obtain the proposal ID. Use the walkthrough’s existing operator review, separate reviewer approval, and publisher activation commands. Export the cited `POST /eligibility` explorer with reader credentials and verify its embedded revision against the new active publication. Approval, activation, and explorer export use their existing CLI authorization.

## Developer replay

Use a clean engine checkout, Python, Git, Node.js with global WebSocket support, and installed Chromium or Edge.

```powershell
Get-ChildItem Env:GIT_CONFIG* |
    Where-Object Name -Match '^GIT_CONFIG_(COUNT|KEY_\d+|VALUE_\d+)$' |
    ForEach-Object { Remove-Item -LiteralPath ('Env:' + $_.Name) }
$env:PYTHONPATH = '.;tests/v5'
$env:KGE_PILOT_BROWSER = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
python -B -m unittest -v test_pilot_browser
python -B -m unittest -q test_pilot_status test_cli.CliTests.test_local_pilot_status_tracks_interruption_staleness_and_publication test_cli.CliTests.test_guided_intake_and_batch_publication test_cli.CliTests.test_guided_batch_keeps_valid_checkpoints_and_discards_cancelled_work test_adaptive_guided test_publication test_reviewed_source
```

The browser replay uses actual local input and reload. It traps provider access, closes its disposable browser profile, checks for non-loopback page requests, and verifies the reader citation with engine source reads disabled. HTTP controls use disposable fixture state for wrong Host, Origin, method and body, expired pairing, revoked authority, a stale checkout, and a deterministic CLI interleaving before the browser call enters the run lock.
