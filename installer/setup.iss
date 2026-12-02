#define AppName "Smart AutoPhase EQ"
#ifndef AppVersion
  #error Supply AppVersion from smart_autophase.version via /DAppVersion.
#endif
#define AppPublisher "Smart AutoPhase EQ"
#define AppExe "SmartAutoPhaseEQ.exe"

[Setup]
AppId=SmartAutoPhaseEQ.Desktop
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL=https://github.com/LeQuangAnhCT/Smart_autophase_eq
DefaultDirName={localappdata}\Programs\Smart AutoPhase EQ
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\installer-output
OutputBaseFilename=SmartAutoPhaseEQ-{#AppVersion}-x64-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#AppExe}
VersionInfoVersion={#AppVersion}.0
VersionInfoDescription=Smart AutoPhase EQ Windows Setup
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "..\dist\SmartAutoPhaseEQ\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; Parameters: "--safe-audio"
Name: "{group}\{#AppName} (ASIO)"; Filename: "{app}\{#AppExe}"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Parameters: "--safe-audio"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Parameters: "--safe-audio"; Description: "Launch {#AppName} (safe audio mode)"; Flags: nowait postinstall skipifsilent
