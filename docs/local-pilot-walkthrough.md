# Local pilot operator walkthrough

This offline walkthrough publishes a cited `POST /eligibility` finding from the repository’s fabricated provider fixture. Use a clean engine checkout and a disposable workspace and state directory. Keep the operator, reviewer, publisher and reader credentials separate. The walkthrough creates two local copies of the same fixture to make the interruption visible after the first job.

## Prepare the workspace

Run from the engine root in PowerShell with Python and Git available.

```powershell
$pilot = Join-Path ([System.IO.Path]::GetTempPath()) ('kge-local-pilot-' + [guid]::NewGuid())
$knowledge = Join-Path $pilot 'knowledge'
$pilotState = Join-Path $pilot 'state'
$hostConfig = Join-Path $pilot 'host.json'
$fixture = Join-Path (Get-Location) 'KGE-implementation-pack-v5/KGE-implementation-pack-v5/fixtures/provider'
New-Item -ItemType Directory -Path $pilot, $knowledge | Out-Null

$sources = @()
foreach ($name in 'eligibility', 'eligibility-batch') {
    $checkout = Join-Path $pilot $name
    Copy-Item -LiteralPath $fixture -Destination $checkout -Recurse
    git -C $checkout init --quiet --object-format=sha1
    git -C $checkout -c core.autocrlf=false add --force -- .
    git -C $checkout -c user.name='KGE fixture' -c user.email=fixture@example.invalid `
        -c commit.gpgsign=false -c core.hooksPath="$pilot/disabled-hooks" commit --quiet -m 'Local pilot fixture'
    if ($LASTEXITCODE -ne 0) { throw 'Fixture commit failed' }
    $sources += @{
        repositoryId = "repo:$name"
        location = $checkout
        commit = (git -C $checkout rev-parse HEAD)
    }
}
```

For this disposable example, create the host and per-role tokens locally in PowerShell 7. Keep the tokens in the current shell.

```powershell
$roles = @{
    operator = 'guide_ingestion use_guided_session propose_registry bind_local_source propose_source_scope resume_source_onboarding read_local_source stage_change review_change read_publication_history include_registry_revision'
    reviewer = 'review_registry approve_registry review_source_scope review_source_approval approve_source_scope approve_change'
    publisher = 'publish_change publish_source_revision'
    reader = 'query_knowledge query_concept query_assertion query_binding query_evidence query_coverage export_explorer explorer_concept explorer_assertion explorer_binding explorer_evidence explorer_coverage'
}
$pilotTokens = @{}
$principals = @{}
foreach ($role in $roles.Keys) {
    $token = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
    $pilotTokens[$role] = $token
    $grants = @{}
    foreach ($operation in ($roles[$role] -split ' ')) { $grants[$operation] = $true }
    $sha = [Security.Cryptography.SHA256]::HashData([Text.Encoding]::UTF8.GetBytes($token))
    $principals[$role] = @{ tokenSha256 = [Convert]::ToHexString($sha).ToLowerInvariant(); grants = $grants }
}
@{ enterpriseId = 'enterprise:local-pilot'; workspace = $knowledge; stateDirectory = $pilotState
   principals = $principals } | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $hostConfig -Encoding utf8

function Invoke-Pilot([string]$Role, [Parameter(ValueFromRemainingArguments)] [string[]]$Arguments) {
    $env:KGE_ACCESS_TOKEN = $pilotTokens[$Role]
    $result = python -B -m kge_v5 --workspace $knowledge --host-config $hostConfig --json @Arguments
    if ($LASTEXITCODE -ne 0) { throw "A pilot command failed with exit $LASTEXITCODE" }
    $result | ConvertFrom-Json -NoEnumerate
}
function Write-PilotIntake($Path, $Selection) {
    @{ objective = 'Find the cited POST /eligibility operation.'; mode = 'deterministic'
       sources = @($Selection)
       knowledgeRequirements = @(@{ repositoryId = 'repo:eligibility'; category = 'api' }) } |
        ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $Path -Encoding utf8
}
```

## Review scope and publish the prior revision

```powershell
$manifest = Join-Path $pilot 'intake.json'
Write-PilotIntake $manifest $sources
$run = Invoke-Pilot operator guide start --manifest $manifest --non-interactive
$registration = Invoke-Pilot operator guide registry $run.id
Invoke-Pilot reviewer registry review $registration.id
Invoke-Pilot reviewer registry approve $registration.id $registration.digest
$approved = @(
    foreach ($source in $sources) {
        Invoke-Pilot operator scope bind $source.repositoryId $source.location | Out-Null
        $request = Invoke-Pilot operator scope propose $source.repositoryId $source.commit
        $reviewed = Invoke-Pilot reviewer scope review $request.id
        (Invoke-Pilot reviewer scope approve $request.id $reviewed.digest).approvalId
    }
)
$priorManifest = Join-Path $pilot 'prior.json'
Write-PilotIntake $priorManifest @($sources[0])
$prior = Invoke-Pilot operator guide start --manifest $priorManifest --non-interactive
$priorPlan = Invoke-Pilot operator guide preflight $prior.id $approved[0]
$priorStage = Invoke-Pilot operator guide run $prior.id $priorPlan.planDigest
$priorReview = Invoke-Pilot operator knowledge review $priorStage.proposalId
Invoke-Pilot reviewer knowledge approve $priorReview.id $priorReview.digest
$priorPublication = Invoke-Pilot publisher knowledge publish $priorReview.id
```

## Run, resume, and publish

Preflight returns the approved pins and plan digest. Confirm the objective and scope in the status export before running. Each `guide run` invocation completes at most one repository job. Resume with the same digest when revalidation passes.

```powershell
$plan = Invoke-Pilot operator guide preflight $run.id @approved
$stale = Invoke-Pilot operator guide start --manifest $manifest --non-interactive
$stalePlan = Invoke-Pilot operator guide preflight $stale.id @approved
Invoke-Pilot operator guide export-status $run.id --output (Join-Path $pilot 'ready.html')
Invoke-Pilot operator guide run $run.id $plan.planDigest
Invoke-Pilot operator guide export-status $run.id --output (Join-Path $pilot 'interrupted.html')
$staged = Invoke-Pilot operator guide run $run.id $plan.planDigest
$pending = Invoke-Pilot operator knowledge review $staged.proposalId
```

An attempted `knowledge publish <proposal>` as publisher before approval returns `APPROVAL_REQUIRED`. The prior active revision is still visible in `history`. Have the distinct reviewer compare the candidate and approve its exact digest, then activate it as publisher.

```powershell
Invoke-Pilot reviewer knowledge approve $pending.id $pending.digest
$published = Invoke-Pilot publisher knowledge publish $pending.id
Invoke-Pilot operator guide export-status $run.id --output (Join-Path $pilot 'active.html')
Invoke-Pilot operator guide export-status $stale.id --output (Join-Path $pilot 'stale.html')
```

The other plan was saved against the prior revision. Its snapshot shows the saved stage, the active revision, and the eligible `guide preflight` action. An attempted run with `$stalePlan.planDigest` returns `PLAN_STALE`, leaving `$published.revision` active. Use a new output filename to refresh any status file.

## Open the cited reader result

Generate the explorer with reader credentials. Verify the embedded revision against the authorized publication before opening the file alongside the run snapshot.

```powershell
$found = Invoke-Pilot reader search /eligibility --kind APIOperation
$operation = $found.items | Where-Object { $_.contributionId -eq 'repo:eligibility' }
if (@($operation).Count -ne 1) { throw 'Expected one operation in the selected repository' }
$readerFile = Join-Path $pilot 'reader.html'
Invoke-Pilot reader explore $operation.id --output $readerFile
$html = Get-Content -LiteralPath $readerFile -Raw
$match = [regex]::Match($html, 'id="explorer-data" type="application/json">([^<]*)</script>')
if (!$match.Success -or ($match.Groups[1].Value | ConvertFrom-Json).revision -ne $published.revision) {
    throw 'The reader export belongs to a different revision'
}
Start-Process $readerFile
Start-Process (Join-Path $pilot 'active.html')
Remove-Item -LiteralPath Env:KGE_ACCESS_TOKEN
```

Confirm the selected operation is `POST /eligibility`, owned by the selected repository, with evidence from `src/main/java/demo/EligibilityController.java`. The reader export contains the evidence allowed for those credentials. Status files carry no link to a reader result and do not refresh after export. A later authorized publication can make this run historical while the old export remains a snapshot of its own generation time.
