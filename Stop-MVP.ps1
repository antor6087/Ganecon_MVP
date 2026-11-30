$ErrorActionPreference = 'Stop'
$taskPidFile = Join-Path $PSScriptRoot 'data\server.pid'
if (-not (Test-Path -LiteralPath $taskPidFile)) { Write-Host 'No launcher-managed server PID was found. Stop a manually started server with Ctrl+C.'; exit }
$taskServerId = [int](Get-Content -LiteralPath $taskPidFile -Raw)
$taskExpectedScript = (Join-Path $PSScriptRoot 'app.py')
$taskRunning = Get-CimInstance Win32_Process -Filter ('ProcessId = ' + $taskServerId)
if ($taskRunning -and $taskRunning.CommandLine -and $taskRunning.CommandLine.Contains($taskExpectedScript) -and $taskRunning.CommandLine.Contains('--port 8765')) {
    Stop-Process -Id $taskServerId
    Write-Host 'Stopped this MVP server. Imported records remain in the local data folder.'
} else { Write-Host 'The recorded PID is no longer this MVP process. No process was stopped.' }
