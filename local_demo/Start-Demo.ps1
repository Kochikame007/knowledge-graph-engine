# Run in an ordinary PowerShell terminal from the extracted package.
$ErrorActionPreference = 'Stop'
if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT) {
    Write-Error 'This demo requires Windows.'
    exit 1
}

$demoPython = $null
$demoPyLauncher = Get-Command py.exe -ErrorAction SilentlyContinue
if ($demoPyLauncher) {
    try { $demoRuntimes = @(& $demoPyLauncher.Source -0p 2>$null) }
    catch { $demoRuntimes = @() }
    foreach ($demoRuntime in $demoRuntimes) {
        if ($demoRuntime -match '^\s*-.*?\s+([A-Za-z]:\\.*\\python\.exe)\s*$') {
            $demoCandidate = $Matches[1].Trim()
            if (Test-Path -LiteralPath $demoCandidate -PathType Leaf) {
                $demoPython = $demoCandidate
                break
            }
        }
    }
}
if (!$demoPython) {
    $demoRuntime = Get-Command python.exe -All -ErrorAction SilentlyContinue |
        Where-Object { $_.Source -notmatch '\\WindowsApps\\python\.exe$' } |
        Select-Object -First 1
    if ($demoRuntime) { $demoPython = $demoRuntime.Source }
}
if (!$demoPython -and $env:LOCALAPPDATA) {
    foreach ($demoSearch in @('Programs\Python\Python*', 'Python\pythoncore-*')) {
        $demoRuntimes = Get-ChildItem -Path (Join-Path $env:LOCALAPPDATA $demoSearch) -Directory -ErrorAction SilentlyContinue
        foreach ($demoRuntime in ($demoRuntimes | Sort-Object Name -Descending)) {
            $demoCandidate = Join-Path $demoRuntime.FullName 'python.exe'
            if (Test-Path -LiteralPath $demoCandidate -PathType Leaf) {
                $demoPython = $demoCandidate
                break
            }
        }
        if ($demoPython) { break }
    }
}
if (!$demoPython) {
    Write-Error 'Install Python 3.11 or newer from python.org, then open a new PowerShell window and try again.'
    exit 1
}

& $demoPython -I -B (Join-Path $PSScriptRoot 'launch.py')
exit $LASTEXITCODE
