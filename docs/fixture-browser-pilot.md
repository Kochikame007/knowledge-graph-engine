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

Open the literal `127.0.0.1` URL printed by the command. Enter the pairing code in the page within two minutes. The code works once. Check the displayed objective, repository, source pin and reviewed plan before selecting **Advance this job**. Pairing and job transitions move keyboard focus to the last confirmed run heading. The status announcement reports when an action starts and when an independent CLI review is due.

If the action response is lost or unreadable, the page describes the outcome as unconfirmed and retains the last confirmed stage and count. Select **Refresh status** or reload to reconcile with persisted status. A completed job can expose the next different eligible job for separate activation. An unfinished recorded attempt withholds browser dispatch across refresh and relaunch. Use `guide status` in the CLI to inspect the session and reconcile the attempt through the existing CLI workflow.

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
python -B -m unittest -q test_pilot_status test_cli.CliTests.test_local_pilot_status_tracks_interruption_staleness_and_publication test_cli.CliTests.test_guided_intake_and_batch_publication test_cli.CliTests.test_guided_batch_keeps_valid_checkpoints_and_discards_cancelled_work test_cli.CliTests.test_synthetic_direct_http_requires_paired_review_across_processes test_cli.CliTests.test_exact_direct_http_inventory_is_bound_across_processes test_adaptive_guided test_publication test_reviewed_source test_petclinic_guided
```

The browser replay uses actual local input and reload. It traps provider access, closes its disposable browser profile, checks for non-loopback page requests, and verifies the reader citation with engine source reads disabled. HTTP controls use disposable fixture state for wrong Host, Origin, method and body, expired pairing, revoked authority, a stale checkout, and a deterministic CLI interleaving before the browser call enters the run lock.

## Developer results

- Frozen implementation `804f2e18e56c9f3667df042fdb516a4a7890a4ac`, production tree `890f396dceaea681fc059629af4d91748ba9e979`. All four focused tests passed in 93.122 seconds from a disposable Git archive. The same archive passed 43 additional offline tests in 230.897 seconds. Two optional real-pin Petclinic cases were skipped for the fixture-only checkpoint.
- Edge paired using actual browser input, advanced the displayed first job, reloaded its persisted completion, and advanced the displayed second job. The test observed zero external page requests and no provider calls. Both jobs staged while `rev:efc46b6b8e3fef6891ad882805e12fc09343690a3d72b901ada7285299ccb97f` remained active. The staged browser DOM SHA-256 was `30f18d75880d7b77294e6b360e74ba8a9ebd440c67d7c6a2894489488bc99b74`.
- Simultaneous submission returned `BUSY`. A separate CLI run then completed the first job before the browser call entered the run lock. The browser call returned `SESSION_STALE` and did not advance the next job. An expired lock admission left that same checkpoint in place. Changed source and replacement-plan controls withheld dispatch, and expired pairing and revoked grants denied access as scoped.
- A distinct reviewer and publisher activated `rev:6cbd6f0243c7e5485bfaeaa2c58bfefdeab7b75d67ad5ed4a5c155c0e5ef17bb` through CLI after the launcher closed. The reader verified the repository-owned `POST /eligibility` operation, its `HANDLED_BY` edge to `eligible`, and the independently hashed controller citation with zero query-time source reads. Reader HTML SHA-256 was `0d2e1fbdf9e1a64f97738338ff1459e3037cde6c0a92f2578f18ea4c8fed9459`.
- The three accepted offline pilot files and four GetaBreak and Petclinic demo HTML files all matched their previously recorded SHA-256 values. The launcher and test browser profile closed, and the disposable archive and fixture state were cleaned up.

## Confirmation and reconciliation correction

The replacement engine is `8039f3f861481eb9ddc29518347d8f251703850a`, with `kge_v5` tree `44d8854a1139f63dfd0c7ed8994a2a6b6af9f558`. Use the replay commands above from a disposable archive of that exact commit. To replay QE’s unchanged four controls, resolve the probe path in the shared checkout before entering the archive. Its SHA-256 is `5bd07aa3100b91072ec04f99e30ad1b9a84df8508d2f8fb3dd6d2ef286331819`.

```powershell
$qeProbe = (Resolve-Path 'demo-output/pilot804-qe/independent-controls.py').Path
# From the extracted candidate with PYTHONPATH set as above:
python -B "$qeProbe"
```

- The unchanged durable-attempt probe reproduced the original failure on `804f2e1`. After `OUTCOME_UNKNOWN`, refresh reported `READY`, offered the same job and changed the checkpoint. All four controls passed on Developer replay of the replacement. The same probe reported `RECONCILE_REQUIRED`, issued no same-job action and preserved the checkpoint and active revision.
- All five focused tests passed in 106.245 seconds. The unresolved-attempt control also checked a fresh launcher and pairing, a captured action, and revalidation under the run lock. The ordinary CLI reconciled the attempt. The browser then offered only the next job.
- Edge displayed the reviewed objective, source pin and plan before confirmation. Keyboard focus reached the visible run heading and staging gave an explicit CLI review next step. A typed denial was distinguishable from a lost acknowledgment and a malformed acknowledgment. For both unconfirmed outcomes the page held the last confirmed stage and count, then reconciled persisted status on refresh. The two jobs used two actual advance requests and zero non-loopback page requests. The staged browser DOM SHA-256 was `a79466d4ce1a8bd7b5a593f7746c49db9cd3ca5e8192876671c19c2f9d61e760`.
- While the browser staged the jobs, the prior active revision remained `rev:efc46b6b8e3fef6891ad882805e12fc09343690a3d72b901ada7285299ccb97f`. Separate CLI principals published and read `rev:6cbd6f0243c7e5485bfaeaa2c58bfefdeab7b75d67ad5ed4a5c155c0e5ef17bb` with the source readers disabled for the reader verification. Its HTML SHA-256 remained `0d2e1fbdf9e1a64f97738338ff1459e3037cde6c0a92f2578f18ea4c8fed9459`. All seven accepted demo HTML files matched their recorded hashes.
- The broader replay passed 43 tests in 275.378 seconds and skipped two optional real-pin Petclinic tests for this fixture-only checkpoint. It verified the stale, active, historical and cited reader views in the local browser. Provider access was trapped during the browser replay. GitHub smoke stayed disabled.
