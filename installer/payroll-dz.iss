#define MyAppName "PAYROLL DZ"
#define MyAppVersion "0.2.0"
#define MyAppPublisher "PAYROLL DZ"
#define MyAppExeName "PAYROLL DZ.exe"

[Setup]
AppId={{A1F49D3C-81B8-4C18-91E2-0B8A8F7A2D02}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\PAYROLL DZ
DefaultGroupName=PAYROLL DZ
OutputDir=..\installer-output
OutputBaseFilename=PAYROLL-DZ-Setup-{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64
UninstallDisplayIcon={app}\{#MyAppExeName}

[Languages]
Name: "arabic"; MessagesFile: "compiler:Languages\Arabic.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "إنشاء اختصار على سطح المكتب"; GroupDescription: "اختصارات إضافية:"; Flags: unchecked

[Files]
Source: "..\dist\PAYROLL DZ\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\database\schema.sql"; DestDir: "{app}\database"; Flags: ignoreversion
Source: "..\.env.example"; DestDir: "{app}"; DestName: ".env.example"; Flags: ignoreversion
Source: "..\README_AR.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\PAYROLL DZ"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\PAYROLL DZ"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "تشغيل PAYROLL DZ"; Flags: postinstall nowait skipifsilent
