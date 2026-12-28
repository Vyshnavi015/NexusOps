# Starts NexusOps local stack (backend, Platform A2A, Intelligence A2A, Vite UI)
# Records spawned PIDs in .tmp/nexusops_pids.json so stop_nexusops.ps1 stops only them.

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$Py = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$TmpDir = Join-Path $RepoRoot ".tmp"
$PidFile = Join-Path $TmpDir "nexusops_pids.json"

New-Item -ItemType Directory -Force -Path $TmpDir | Out-Null

$started = @()
$env:PYTHONPATH = $RepoRoot

$started += @{ name = "backend"; pid = (Start-Process -FilePath $Py -ArgumentList "-m","uvicorn","app.main:app","--app-dir","backend","--host","127.0.0.1","--port","8000" -WorkingDirectory $RepoRoot -PassThru -WindowStyle Hidden).Id }
$started += @{ name = "platform_agent"; pid = (Start-Process -FilePath $Py -ArgumentList "agents\platform\server.py" -WorkingDirectory $RepoRoot -PassThru -WindowStyle Hidden).Id }
$started += @{ name = "intelligence_agent"; pid = (Start-Process -FilePath $Py -ArgumentList "agents\intelligence\server.py" -WorkingDirectory $RepoRoot -PassThru -WindowStyle Hidden).Id }
$started += @{ name = "frontend"; pid = (Start-Process -FilePath "npm.cmd" -ArgumentList "run","dev" -WorkingDirectory (Join-Path $RepoRoot "frontend") -PassThru -WindowStyle Hidden).Id }

$started | ConvertTo-Json | Set-Content -Path $PidFile -Encoding UTF8
Write-Host "NexusOps started:"
$started | ForEach-Object { Write-Host ("  {0}: PID {1}" -f $_.name, $_.pid) }
Write-Host "Portal: http://localhost:5173 | API Docs: http://127.0.0.1:8000/docs"
