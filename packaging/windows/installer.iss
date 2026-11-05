; Inno Setup script for the Windows installer. Built by scripts/build_windows_app.py,
; which passes AppVersion, SourceDir, OutputDir and IconFile on the command line.
; Per-user install: no administrator password, nothing written outside the user's profile.

#define AppName "JARVIS"
#define Publisher "h4harshill"

[Setup]
AppId={{9DF16FC2-3EB7-457E-B813-35A7E084B22A}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion} (beta)
AppPublisher={#Publisher}
AppPublisherURL=https://h4harshill.github.io/jarvis/
AppSupportURL=https://h4harshill.github.io/jarvis/
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#OutputDir}
OutputBaseFilename=JARVIS-Setup-{#AppVersion}
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\JARVIS.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop icon"; GroupDescription: "Shortcuts:"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\JARVIS.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\JARVIS.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\JARVIS.exe"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent
; JARVIS's own updater installs silently with /RELAUNCH=1: reopen it when done.
Filename: "{app}\JARVIS.exe"; Flags: nowait; Check: ShouldRelaunch

[UninstallRun]
; Stop the app before its files are removed (no-op when it isn't running).
Filename: "{sys}\taskkill.exe"; Parameters: "/IM JARVIS.exe /F"; Flags: runhidden; RunOnceId: "StopJarvis"

[Registry]
; On uninstall, remove the "Open at login" entry if the user had turned it on.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "JARVIS"; Flags: uninsdeletevalue

[Code]
function ShouldRelaunch: Boolean;
begin
  Result := ExpandConstant('{param:RELAUNCH|0}') = '1';
end;
