# Stops only processes recorded by scripts/start_nexusops.ps1

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$PidFile = Join-Path $RepoRoot ".tmp\nexusops_pids.json"

if (-not (Test-Path $PidFile)) {
    Write-Host "No PID file found at $PidFile. Nothing to stop."
    exit 0
}

$entries = Get-Content $PidFile | ConvertFrom-Json
foreach ($entry in $entries) {
    $proc = Get-Process -Id $entry.pid -ErrorAction SilentlyContinue
    if ($null -ne $proc) {
        Stop-Process -Id $entry.pid -Force -ErrorAction SilentlyContinue
        Write-Host ("Stopped {0} (PID {1})" -f $entry.name, $entry.pid)
    } else {
        Write-Host ("Already stopped: {0} (PID {1})" -f $entry.name, $entry.pid)
    }
}
Remove-Item -Force -ErrorAction SilentlyContinue $PidFile
