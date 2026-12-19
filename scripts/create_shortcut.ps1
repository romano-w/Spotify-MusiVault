<#
.SYNOPSIS
Adds "MusiVault" shortcuts to the Desktop and Start menu.

Opening a shortcut starts the local server in a minimized window and opens the
dashboard in your browser. If MusiVault is already running, it just opens the
dashboard. Close the minimized "MusiVault server" window to stop the server.
#>
[CmdletBinding()]
param([switch]$NoStartMenu)
$ErrorActionPreference = 'Stop'

$project = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$launcher = Join-Path $project 'Start-MusiVault.ps1'
$icon = Join-Path $PSScriptRoot 'musivault.ico'
$powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'

$targets = @([Environment]::GetFolderPath('Desktop'))
if (-not $NoStartMenu) { $targets += [Environment]::GetFolderPath('Programs') }

$shell = New-Object -ComObject WScript.Shell
foreach ($folder in $targets) {
    $path = Join-Path $folder 'MusiVault.lnk'
    $shortcut = $shell.CreateShortcut($path)
    $shortcut.TargetPath = $powershell
    $shortcut.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$launcher`""
    $shortcut.WorkingDirectory = $project
    $shortcut.WindowStyle = 7  # minimized
    $shortcut.IconLocation = "$icon,0"
    $shortcut.Description = 'Start MusiVault and open your music archive'
    $shortcut.Save()
    Write-Host "Created $path"
}
