param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$taskRoot = $PSScriptRoot
$taskUrl = 'http://127.0.0.1:8765'
try {
    $taskExisting = Invoke-RestMethod -Uri ($taskUrl + '/api/meta') -TimeoutSec 2
    if ($taskExisting.model.algorithm -eq 'Character TF-IDF nearest centroid') {
        Write-Host ('MVP is already running: ' + $taskUrl)
        if (-not $NoBrowser) { Start-Process $taskUrl }
        exit 0
    }
    throw 'Port 8765 is occupied by another service. Run app.py with a different --port.'
} catch {
    if ($_.Exception.Message -like 'Port 8765*') { throw }
}
$taskBundled = 'C:\Program Files\WindowsApps\OpenAI.CodexPrimaryRuntime.v26-1119-907-0_26.1119.907.0_x64__3k8sg7r9htsxt\dependencies\python\python.exe'
$taskPython = $null
$taskPrefix = @()
if (Test-Path -LiteralPath $taskBundled) { $taskPython = $taskBundled }
elseif (Get-Command py -ErrorAction SilentlyContinue) { $taskPython = (Get-Command py).Source; $taskPrefix = @('-3') }
elseif (Get-Command python -ErrorAction SilentlyContinue) { $taskPython = (Get-Command python).Source }
if (-not $taskPython) { throw 'Python 3.11 or newer is needed. Install Python, then run Start-MVP.cmd again.' }
$taskData = Join-Path $taskRoot 'data'
New-Item -ItemType Directory -Path $taskData -Force | Out-Null
$taskArguments = @($taskPrefix) + @('-X', 'utf8', ('"' + (Join-Path $taskRoot 'app.py') + '"'), '--port', '8765')
$taskProcess = Start-Process -FilePath $taskPython -ArgumentList $taskArguments -WorkingDirectory $taskRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $taskData 'server.log') -RedirectStandardError (Join-Path $taskData 'server-error.log')
$taskProcess.Id | Set-Content -LiteralPath (Join-Path $taskData 'server.pid')
for ($taskTry = 0; $taskTry -lt 40; $taskTry++) {
    Start-Sleep -Milliseconds 250
    try {
        $taskReady = Invoke-RestMethod -Uri ($taskUrl + '/api/meta') -TimeoutSec 2
        if ($taskReady.model.algorithm -eq 'Character TF-IDF nearest centroid') {
            Write-Host ('MVP is running: ' + $taskUrl)
            Write-Host 'Use the sample asset register first, then maintenance history. Stop with Stop-MVP.ps1.'
            if (-not $NoBrowser) { Start-Process $taskUrl }
            exit 0
        }
    } catch { }
    if ($taskProcess.HasExited) { break }
}
throw ('MVP did not start. Read the logs in ' + $taskData)
