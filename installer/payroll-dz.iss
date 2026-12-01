#define MyAppName "PAYROLL DZ"
#define MyAppVersion "1.0.1"
#define MyAppPublisher "PAYROLL DZ"
#define MyAppExeName "PAYROLL DZ.exe"

[Setup]
AppId={{C3A6B4E1-9F0A-4B20-9E1D-75C2A7F6D100}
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
Source: "..\README_AR.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\PAYROLL DZ"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\PAYROLL DZ"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "تشغيل PAYROLL DZ"; Flags: postinstall nowait skipifsilent
