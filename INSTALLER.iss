; J.A.R.V.I.S. AI V5.0 - Inno Setup script
; Compile with ISCC.exe INSTALLER.iss (requires dist\JARVIS\ produced by BUILD_EXE.bat)

#define MyAppName "J.A.R.V.I.S. AI"
#define MyAppVersion "5.0"
#define MyAppPublisher "JARVIS AI"
#define MyAppExeName "JARVIS.exe"

[Setup]
AppId={{32274d2d-0088-48c5-8a29-b50286a753ab}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\JARVIS_AI_V5
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=release
OutputBaseFilename=JARVIS_Setup_V5.0
SetupIconFile=assets\icons\jarvis.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Créer une icône sur le Bureau"; GroupDescription: "Icônes :"; Flags: unchecked

[Files]
Source: "dist\JARVIS\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Désinstaller {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Lancer {#MyAppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; User data (%LOCALAPPDATA%\JARVIS_AI) is intentionally kept on uninstall.
