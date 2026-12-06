; PAYROLL-DZ Windows installer
#define MyAppName "PAYROLL-DZ"
#define MyAppVersion "0.2.0-beta.1"
#define MyAppPublisher "Redadz19"
#define MyAppExeName "PAYROLL-DZ.exe"
[Setup]
AppId={{7E4F3C29-9A1D-4C22-8E9F-8F9F5C2D7A31}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\PAYROLL-DZ
DefaultGroupName=PAYROLL-DZ
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\release
OutputBaseFilename=PAYROLL-DZ-Setup-{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64
UninstallDisplayIcon={app}\{#MyAppExeName}
[Files]
Source: "..\backend\dist\PAYROLL-DZ\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "create-admin.bat"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{autoprograms}\PAYROLL-DZ"; Filename: "{app}\{#MyAppExeName}"
Name: "{autoprograms}\إنشاء مدير PAYROLL-DZ"; Filename: "{app}\create-admin.bat"
Name: "{autodesktop}\PAYROLL-DZ"; Filename: "{app}\{#MyAppExeName}"
[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "تشغيل PAYROLL-DZ الآن"; Flags: postinstall nowait skipifsilent
