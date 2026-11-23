$ErrorActionPreference = 'Stop'

$expectedRoot = 'C:\Users\shiva\Desktop\AI_and_IoT_based_Hazardous_Activity_Detection_System'
$projectRoot = (Resolve-Path -LiteralPath $PSScriptRoot).Path.TrimEnd('\')
if (-not [string]::Equals($projectRoot, $expectedRoot, [StringComparison]::OrdinalIgnoreCase)) {
    throw "This script must run from the expected project root: $expectedRoot"
}

$stateKeyBytes = [Text.Encoding]::UTF8.GetBytes($projectRoot.ToLowerInvariant())
$sha256 = [Security.Cryptography.SHA256]::Create()
try {
    $stateKey = [BitConverter]::ToString($sha256.ComputeHash($stateKeyBytes)).Replace('-', '')
} finally {
    $sha256.Dispose()
}
$stateFile = Join-Path (Join-Path $env:LOCALAPPDATA "HazardousActivityDetectionSystem\$stateKey") 'startup-state.json'
$summary = [ordered]@{ Backend = 'Not started by this script'; Frontend = 'Not started by this script' }

function Get-ProcessIdentity([int]$ProcessId) {
    return Get-CimInstance Win32_Process -Filter "ProcessId = $ProcessId" -ErrorAction SilentlyContinue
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

function Stop-TrackedService([string]$Role, $Entry) {
    if (-not $Entry) { return 'Not started by this script' }
    $launcher = Get-ProcessIdentity -ProcessId ([int]$Entry.Pid)
    $launcherVerified = $launcher -and
        $launcher.Name -in @('powershell.exe', 'pwsh.exe') -and
        $launcher.CommandLine -like "*$($Entry.Marker)*"
    if ($launcher -and -not $launcherVerified) {
        return 'Launcher identity no longer matches; left all processes untouched'
    }

    if (-not $Entry.ServicePid -or -not $Entry.ServiceCreationDate) {
        return "Could not verify the $Role process identity; left it and its launcher untouched"
    }

    $service = Get-ProcessIdentity -ProcessId ([int]$Entry.ServicePid)
    if ($service) {
        $serviceCreated = $service.CreationDate.ToUniversalTime().ToString('o')
        $sameIdentity = $service.Name -eq [string]$Entry.ServiceName -and
            $service.CommandLine -eq [string]$Entry.ServiceCommandLine -and
            $serviceCreated -eq [string]$Entry.ServiceCreationDate
        if ($sameIdentity -and $launcherVerified) {
            $sameIdentity = Test-IsDescendantOf -ProcessId ([int]$service.ProcessId) -AncestorId ([int]$Entry.Pid)
        }
        if (-not $sameIdentity) {
            return "The saved $Role process identity no longer matches; left it and its launcher untouched"
        }
        try {
            Stop-Process -Id ([int]$Entry.ServicePid) -Force -ErrorAction Stop
        } catch {
            if (Get-Process -Id ([int]$Entry.ServicePid) -ErrorAction SilentlyContinue) {
                return "Could not stop the verified $Role process: $($_.Exception.Message)"
            }
        }
    }

    $verifiedLauncher = Get-ProcessIdentity -ProcessId ([int]$Entry.Pid)
    if ($verifiedLauncher -and $verifiedLauncher.Name -in @('powershell.exe', 'pwsh.exe') -and $verifiedLauncher.CommandLine -like "*$($Entry.Marker)*") {
        try { Stop-Process -Id ([int]$Entry.Pid) -Force -ErrorAction Stop } catch { }
    }
    if (-not $launcherVerified -and -not $service) { return 'Already stopped' }
    return 'Stopped the process launched for this project (where still running)'
}

if (-not (Test-Path -LiteralPath $stateFile)) {
    Write-Host 'No launcher state exists; no processes were stopped.'
} else {
    try {
        $state = Get-Content -LiteralPath $stateFile -Raw | ConvertFrom-Json
        if (-not [string]::Equals([string]$state.ProjectRoot, $projectRoot, [StringComparison]::OrdinalIgnoreCase)) {
            throw 'Saved launcher state belongs to a different project root.'
        }
        $summary.Backend = Stop-TrackedService -Role 'backend' -Entry $state.Backend
        $summary.Frontend = Stop-TrackedService -Role 'frontend' -Entry $state.Frontend
        $backendHandled = $summary.Backend -match '^(Not started by this script|Already stopped|Stopped the process)'
        $frontendHandled = $summary.Frontend -match '^(Not started by this script|Already stopped|Stopped the process)'
        if ($backendHandled -and $frontendHandled) {
            Remove-Item -LiteralPath $stateFile -Force
        } else {
            Write-Warning "Launcher state retained at $stateFile so shutdown can be retried safely."
        }
    } catch {
        Write-Warning "Shutdown could not fully process launcher state: $($_.Exception.Message)"
    }
}

Write-Host ''
Write-Host 'Shutdown summary' -ForegroundColor Cyan
Write-Host "Backend:  $($summary.Backend)"
Write-Host "Frontend: $($summary.Frontend)"
Write-Host 'No databases, logs, firmware, or project files were deleted.'
