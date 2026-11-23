$ErrorActionPreference = 'Stop'

$expectedRoot = 'C:\Users\shiva\Desktop\AI_and_IoT_based_Hazardous_Activity_Detection_System'
$projectRoot = (Resolve-Path -LiteralPath $PSScriptRoot).Path.TrimEnd('\')
if (-not [string]::Equals($projectRoot, $expectedRoot, [StringComparison]::OrdinalIgnoreCase)) {
    throw "This script must run from the expected project root: $expectedRoot"
}

$backendEntry = Join-Path $projectRoot 'Backend\app.py'
$pythonExe = Join-Path $projectRoot '.venv_recovery\Scripts\python.exe'
$frontendDir = Join-Path $projectRoot 'Frontend'
$frontendPackage = Join-Path $frontendDir 'package.json'
$frontendDependencies = Join-Path $frontendDir 'node_modules'
$backendUrl = 'http://127.0.0.1:5000'
$healthUrl = "$backendUrl/api/health"
$frontendUrl = 'http://localhost:5173'
$activationUrl = "$backendUrl/api/iot/source/esp32/connect"

foreach ($requiredPath in @($backendEntry, $pythonExe, $frontendPackage, $frontendDependencies)) {
    if (-not (Test-Path -LiteralPath $requiredPath)) {
        throw "Required project item is missing: $requiredPath"
    }
}

$npmCommand = Get-Command 'npm.cmd' -ErrorAction SilentlyContinue
if (-not $npmCommand) {
    throw 'npm.cmd was not found on PATH. Install/use the project Node.js environment, then retry.'
}

$stateKeyBytes = [Text.Encoding]::UTF8.GetBytes($projectRoot.ToLowerInvariant())
$sha256 = [Security.Cryptography.SHA256]::Create()
try {
    $stateKey = [BitConverter]::ToString($sha256.ComputeHash($stateKeyBytes)).Replace('-', '')
} finally {
    $sha256.Dispose()
}
$stateDirectory = Join-Path $env:LOCALAPPDATA "HazardousActivityDetectionSystem\$stateKey"
$stateFile = Join-Path $stateDirectory 'startup-state.json'
if (-not (Test-Path -LiteralPath $stateDirectory)) {
    New-Item -ItemType Directory -Path $stateDirectory -Force | Out-Null
}

$state = [ordered]@{ ProjectRoot = $projectRoot; Backend = $null; Frontend = $null }
if (Test-Path -LiteralPath $stateFile) {
    try {
        $savedState = Get-Content -LiteralPath $stateFile -Raw | ConvertFrom-Json
        if ([string]::Equals([string]$savedState.ProjectRoot, $projectRoot, [StringComparison]::OrdinalIgnoreCase)) {
            $state.Backend = $savedState.Backend
            $state.Frontend = $savedState.Frontend
        }
    } catch {
        Write-Warning "Ignoring unreadable launcher state at $stateFile"
    }
}

function Save-LauncherState {
    $temporaryStateFile = "$stateFile.tmp"
    $state | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $temporaryStateFile -Encoding UTF8
    Move-Item -LiteralPath $temporaryStateFile -Destination $stateFile -Force
}

function Test-TcpPort([int]$Port) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $connect = $client.BeginConnect('127.0.0.1', $Port, $null, $null)
        if (-not $connect.AsyncWaitHandle.WaitOne(500)) { return $false }
        $client.EndConnect($connect)
        return $true
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

function Test-BackendHealth {
    try {
        $response = Invoke-RestMethod -Uri $healthUrl -Method Get -TimeoutSec 3
        return ($response.status -eq 'success' -and $response.backend -eq 'running')
    } catch {
        return $false
    }
}

function Test-FrontendReady {
    try {
        $response = Invoke-WebRequest -Uri $frontendUrl -UseBasicParsing -TimeoutSec 3
        return ($response.StatusCode -eq 200 -and $response.Content -match 'id=["'']root["'']')
    } catch {
        return $false
    }
}

function ConvertTo-PowerShellLiteral([string]$Value) {
    return "'" + $Value.Replace("'", "''") + "'"
}

function Start-ProjectWindow([string]$Role, [string]$WorkingDirectory, [string]$CommandBody) {
    $marker = "HADS-STARTUP-$Role-$([Guid]::NewGuid().ToString('N'))"
    $command = "`$global:HazardousSystemLauncher = '$marker'; Set-Location -LiteralPath $(ConvertTo-PowerShellLiteral $WorkingDirectory); $CommandBody"
    $arguments = '-NoExit -ExecutionPolicy Bypass -Command "' + $command.Replace('"', '\"') + '"'
    $window = Start-Process -FilePath 'powershell.exe' -ArgumentList $arguments -PassThru
    return [pscustomobject]@{ Pid = $window.Id; Marker = $marker; StartedAt = (Get-Date).ToUniversalTime().ToString('o') }
}

function Get-ProcessIdentity([int]$ProcessId) {
    return Get-CimInstance Win32_Process -Filter "ProcessId = $ProcessId" -ErrorAction SilentlyContinue
}

function Get-ListenerProcess([int]$Port) {
    $listener = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $listener) { return $null }
    return Get-ProcessIdentity -ProcessId $listener.OwningProcess
}

function Test-IsDescendantOf([int]$ProcessId, [int]$AncestorId) {
    $allProcesses = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue
    $lookup = @{}
    foreach ($process in $allProcesses) { $lookup[[int]$process.ProcessId] = $process }
    $currentId = $ProcessId
    for ($depth = 0; $depth -lt 32; $depth++) {
        if ($currentId -eq $AncestorId) { return $true }
        if (-not $lookup.ContainsKey($currentId)) { return $false }
        $currentId = [int]$lookup[$currentId].ParentProcessId
    }
    return $false
}

Write-Host 'Starting the Hazardous Activity Detection System...' -ForegroundColor Cyan
Write-Host "Project root: $projectRoot"

$lanAddresses = @()
try {
    $lanAddresses = @(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction Stop |
        Where-Object { $_.AddressState -eq 'Preferred' -and $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } |
        Select-Object -ExpandProperty IPAddress -Unique)
} catch {
    Write-Warning 'Could not enumerate current laptop IPv4 addresses.'
}
if ($lanAddresses.Count -gt 0) {
    Write-Host "Current laptop IPv4 address(es): $($lanAddresses -join ', ')"
} else {
    Write-Warning 'No current laptop LAN IPv4 address could be confirmed.'
}
Write-Warning "The ESP32 backend address and port are stored in its NVS and cannot be read by this script. Verify that the ESP32 is configured with one of the current laptop IPv4 address(es) above (Flask port 5000 by default). If the laptop address or network changed, open Serial Monitor at 115200 baud, enter 'wifi config', connect to the 'HazardDetector-Setup' access point, browse to http://192.168.4.1, and save the current laptop IPv4 address. No firmware upload is needed for a settings change."

$backendHealthy = Test-BackendHealth
if ($backendHealthy) {
    Write-Host 'Backend is already healthy; reusing it.' -ForegroundColor Green
} else {
    if (Test-TcpPort 5000) {
        throw 'Port 5000 is occupied, but the existing service did not pass the Flask health check. Stop or inspect that service before retrying.'
    }
    Write-Host 'Starting Flask in a separate PowerShell window...'
    $pythonLiteral = ConvertTo-PowerShellLiteral $pythonExe
    $state.Backend = Start-ProjectWindow -Role 'backend' -WorkingDirectory $projectRoot -CommandBody "& $pythonLiteral -m Backend.app"
    Save-LauncherState
    $deadline = (Get-Date).AddSeconds(90)
    while ((Get-Date) -lt $deadline -and -not (Test-BackendHealth)) { Start-Sleep -Seconds 2 }
    $backendHealthy = Test-BackendHealth
    if (-not $backendHealthy) {
        throw 'Flask did not report healthy at /api/health within 90 seconds. Its PowerShell window remains open for inspection.'
    }
    $listenerProcess = Get-ListenerProcess 5000
    if ($listenerProcess -and (Test-IsDescendantOf -ProcessId $listenerProcess.ProcessId -AncestorId $state.Backend.Pid)) {
        $state.Backend | Add-Member -NotePropertyName ServicePid -NotePropertyValue ([int]$listenerProcess.ProcessId) -Force
        $state.Backend | Add-Member -NotePropertyName ServiceName -NotePropertyValue ([string]$listenerProcess.Name) -Force
        $state.Backend | Add-Member -NotePropertyName ServiceCommandLine -NotePropertyValue ([string]$listenerProcess.CommandLine) -Force
        $state.Backend | Add-Member -NotePropertyName ServiceCreationDate -NotePropertyValue ($listenerProcess.CreationDate.ToUniversalTime().ToString('o')) -Force
        Save-LauncherState
    } else {
        Write-Warning 'Could not safely associate the Flask listener with the launched PowerShell window; shutdown will leave it running rather than risk stopping an unrelated process.'
    }
    Write-Host 'Backend is healthy.' -ForegroundColor Green
}

$frontendReady = Test-FrontendReady
if ($frontendReady) {
    Write-Host 'Frontend is already responding; reusing it.' -ForegroundColor Green
} else {
    if (Test-TcpPort 5173) {
        throw 'Port 5173 is occupied, but it did not respond as this React/Vite app. Stop or inspect that service before retrying.'
    }
    Write-Host 'Starting React/Vite in a separate PowerShell window...'
    $npmLiteral = ConvertTo-PowerShellLiteral $npmCommand.Source
    $state.Frontend = Start-ProjectWindow -Role 'frontend' -WorkingDirectory $frontendDir -CommandBody "& $npmLiteral run dev"
    Save-LauncherState
    $deadline = (Get-Date).AddSeconds(60)
    while ((Get-Date) -lt $deadline -and -not (Test-FrontendReady)) { Start-Sleep -Seconds 2 }
    $frontendReady = Test-FrontendReady
    if (-not $frontendReady) {
        throw 'React/Vite did not respond at http://localhost:5173 within 60 seconds. Its PowerShell window remains open for inspection.'
    }
    $listenerProcess = Get-ListenerProcess 5173
    if ($listenerProcess -and (Test-IsDescendantOf -ProcessId $listenerProcess.ProcessId -AncestorId $state.Frontend.Pid)) {
        $state.Frontend | Add-Member -NotePropertyName ServicePid -NotePropertyValue ([int]$listenerProcess.ProcessId) -Force
        $state.Frontend | Add-Member -NotePropertyName ServiceName -NotePropertyValue ([string]$listenerProcess.Name) -Force
        $state.Frontend | Add-Member -NotePropertyName ServiceCommandLine -NotePropertyValue ([string]$listenerProcess.CommandLine) -Force
        $state.Frontend | Add-Member -NotePropertyName ServiceCreationDate -NotePropertyValue ($listenerProcess.CreationDate.ToUniversalTime().ToString('o')) -Force
        Save-LauncherState
    } else {
        Write-Warning 'Could not safely associate the Vite listener with the launched PowerShell window; shutdown will leave it running rather than risk stopping an unrelated process.'
    }
    Write-Host 'Frontend is responding.' -ForegroundColor Green
}

$activationResult = 'FAILED'
try {
    $activation = Invoke-RestMethod -Uri $activationUrl -Method Post -TimeoutSec 10
    if ($activation.status -eq 'success') {
        $activationResult = 'SUCCESS'
        Write-Host 'ESP32 source activation succeeded.' -ForegroundColor Green
    } else {
        $activationResult = "UNEXPECTED RESPONSE: $($activation | ConvertTo-Json -Compress)"
        Write-Warning "ESP32 source activation returned an unexpected response: $activationResult"
    }
} catch {
    $activationResult = "FAILED: $($_.Exception.Message)"
    Write-Warning "ESP32 source activation failed: $activationResult"
}

if ($backendHealthy -and $frontendReady) {
    Start-Process $frontendUrl
}

Write-Host ''
Write-Host 'Startup summary' -ForegroundColor Cyan
Write-Host "Backend:  $backendUrl (healthy: $backendHealthy)"
Write-Host "Frontend: $frontendUrl (ready: $frontendReady)"
Write-Host "ESP32 source activation: $activationResult"
