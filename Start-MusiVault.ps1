[CmdletBinding()]
param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$Host.UI.RawUI.WindowTitle = 'MusiVault server - close this window to stop'
$pythonPath = Join-Path $PSScriptRoot '.venv312\Scripts\python.exe'
if (Test-Path -LiteralPath $pythonPath) {
    if ($NoBrowser) { & $pythonPath -m spotify_musivault.cli serve --no-browser }
    else { & $pythonPath -m spotify_musivault.cli serve }
} else {
    if ($NoBrowser) { poetry run musivault serve --no-browser }
    else { poetry run musivault serve }
}
if ($LASTEXITCODE -ne 0) { throw 'MusiVault could not start. See README.md for setup.' }
