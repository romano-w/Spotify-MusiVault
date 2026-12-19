[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, ParameterSetName = 'Source')]
    [string]$PythonExe,
    # Used by the installer: the packaged, windowless MusiVaultSync.exe.
    [Parameter(Mandatory = $true, ParameterSetName = 'Packaged')]
    [string]$AppExe,
    [string]$TaskName = "Spotify MusiVault Daily Backup",
    [datetime]$DailyAt = "03:00"
)

$ErrorActionPreference = 'Stop'

if ($AppExe) {
    $resolvedApp = (Resolve-Path -LiteralPath $AppExe).Path
    $action = New-ScheduledTaskAction -Execute $resolvedApp -WorkingDirectory (Split-Path $resolvedApp)
} else {
    $projectPath = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
    $resolvedPython = (Resolve-Path $PythonExe -ErrorAction Stop).Path
    # Prefer the windowless interpreter so a console doesn't pop up during the nightly run.
    # Results are recorded in Backups -> Operation history either way.
    $windowless = Join-Path (Split-Path $resolvedPython) 'pythonw.exe'
    if (Test-Path -LiteralPath $windowless) { $resolvedPython = $windowless }
    $action = New-ScheduledTaskAction `
        -Execute $resolvedPython `
        -Argument "-m spotify_musivault.cli sync" `
        -WorkingDirectory $projectPath
}
$trigger = New-ScheduledTaskTrigger -Daily -At $DailyAt
# Laptops: Windows' defaults skip the task on battery and kill it when unplugged,
# which aborts a sync midway. Run regardless of power source instead.
$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Hours 3)

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Description "Collect, verify, and replicate Spotify MusiVault backups." `
    -Force

Write-Host "Installed scheduled task '$TaskName' for $($DailyAt.ToString('HH:mm'))."
