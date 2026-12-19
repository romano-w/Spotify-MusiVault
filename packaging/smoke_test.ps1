<# Installs the built setup file on a clean machine, uses the app, then uninstalls it. #>
param([Parameter(Mandatory = $true)][string]$Setup)
$ErrorActionPreference = 'Stop'
function Assert($condition, $message) { if (-not $condition) { throw "FAILED: $message" }; Write-Host "ok - $message" }

$taskName = 'MusiVault Daily Backup'
$app = Join-Path $env:LOCALAPPDATA 'Programs\MusiVault'
$data = Join-Path $env:LOCALAPPDATA 'MusiVault'
$install = Start-Process $Setup '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /TASKS="dailybackup,desktopicon"' -Wait -PassThru
Assert ($install.ExitCode -eq 0) 'installer succeeds without prompts'
$task = Get-ScheduledTask -TaskName $taskName
Assert ($task.Actions[0].Execute -eq (Join-Path $app 'MusiVaultSync.exe')) 'daily backup is scheduled'
& (Join-Path $app 'MusiVault.exe') check
Assert ($LASTEXITCODE -eq 0) 'bundled dashboard and HTTPS work'

$server = Start-Process (Join-Path $app 'MusiVault.exe') 'serve --no-browser' -PassThru
try {
    $url = 'http://127.0.0.1:8888'
    $status = $null
    foreach ($attempt in 1..60) {
        if ($server.HasExited) { throw "MusiVault exited early with code $($server.ExitCode)" }
        try { $status = Invoke-RestMethod "$url/api/status" -SessionVariable web; break } catch { Start-Sleep -Milliseconds 500 }
    }
    Assert $status 'server starts'
    Assert ($status.setup.packaged -and -not $status.configured) 'first run asks for a Client ID'
    Assert ($status.setup.database.StartsWith($data)) 'library is stored outside the program folder'
    Assert ((Invoke-WebRequest "$url/").Content -match '<div id="root">') 'dashboard loads'
    $headers = @{ 'X-CSRF-Token' = $status.csrf }
    $body = @{ client_id = '0123456789abcdef' * 2 } | ConvertTo-Json
    Invoke-RestMethod "$url/api/client-id" -Method Post -Headers $headers -Body $body -ContentType 'application/json' -WebSession $web | Out-Null
    Assert (Invoke-RestMethod "$url/api/status" -WebSession $web).configured 'Client ID is saved'
    $login = Invoke-WebRequest "$url/login" -WebSession $web -MaximumRedirection 0 -SkipHttpErrorCheck -ErrorAction SilentlyContinue
    Assert ([string]$login.Headers.Location -match 'code_challenge_method=S256') 'sign-in needs no client secret'
    $job = Invoke-RestMethod "$url/api/jobs" -Method Post -Headers $headers -Body '{"kind":"backup"}' -ContentType 'application/json' -WebSession $web
    foreach ($attempt in 1..60) {
        $job = Invoke-RestMethod "$url/api/jobs/$($job.id)"
        if ($job.status -notin 'queued', 'running') { break }
        Start-Sleep -Milliseconds 250
    }
    Assert ($job.status -eq 'succeeded') 'backup is created and verified'
} finally {
    if (-not $server.HasExited) { $server.Kill(); $server.WaitForExit() }
}

$nightly = Start-Process (Join-Path $app 'MusiVaultSync.exe') -Wait -PassThru
Assert ($nightly.ExitCode -eq 1) 'windowless backup runs and stops cleanly before sign-in'
$uninstall = Start-Process (Join-Path $app 'unins000.exe') '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -Wait -PassThru
Assert ($uninstall.ExitCode -eq 0) 'uninstaller succeeds'
Assert (-not (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue)) 'uninstalling removes the daily backup'
Assert (Test-Path (Join-Path $data 'backups\musivault-*.zip')) 'uninstalling keeps backups'
