; Per-user installer: no administrator rights needed. Personal data lives in
; %LOCALAPPDATA%\MusiVault and is never touched by upgrades or uninstalling.
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6F0B3C0E-5C7B-4E0B-9C55-8B6C6B0E7A41}
AppName=MusiVault
AppVersion={#AppVersion}
AppPublisher=Will Romano
DefaultDirName={localappdata}\Programs\MusiVault
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\LICENSE
SetupIconFile=..\scripts\musivault.ico
UninstallDisplayIcon={app}\MusiVault.exe
OutputDir=..\dist
OutputBaseFilename=MusiVault-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: "dailybackup"; Description: "Back up my library every day at 3:00 AM"
Name: "desktopicon"; Description: "Add a desktop shortcut"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\MusiVault\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs
Source: "..\scripts\install_windows_task.ps1"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\MusiVault"; Filename: "{app}\MusiVault.exe"; Flags: runminimized
Name: "{autodesktop}\MusiVault"; Filename: "{app}\MusiVault.exe"; Flags: runminimized; Tasks: desktopicon

[Run]
Filename: "schtasks.exe"; Parameters: "/Delete /TN ""MusiVault Daily Backup"" /F"; Flags: runhidden; Tasks: not dailybackup
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\install_windows_task.ps1"" -AppExe ""{app}\MusiVaultSync.exe"" -TaskName ""MusiVault Daily Backup"""; Flags: runhidden; StatusMsg: "Scheduling daily backups..."; Tasks: dailybackup
Filename: "{app}\MusiVault.exe"; Description: "Open MusiVault"; Flags: postinstall nowait skipifsilent runminimized

[UninstallRun]
Filename: "schtasks.exe"; Parameters: "/Delete /TN ""MusiVault Daily Backup"" /F"; Flags: runhidden; RunOnceId: "RemoveDailyBackup"
