; Instalador de Modelador ETABS (Inno Setup 6)
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif

[Setup]
AppId={{DD660AE8-6A39-43E7-9DEB-9C5D1A048BC6}
AppName=Modelador ETABS
AppVersion={#AppVersion}
AppPublisher=Daniel Oliden
DefaultDirName={autopf}\ModeladorETABS
DefaultGroupName=Modelador ETABS
DisableProgramGroupPage=yes
OutputDir=Output
OutputBaseFilename=ModeladorETABS-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
UninstallDisplayName=Modelador ETABS
SetupIconFile=recursos\icono.ico
UninstallDisplayIcon={app}\ModeladorETABS.exe

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\ModeladorETABS.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Modelador ETABS"; Filename: "{app}\ModeladorETABS.exe"
Name: "{group}\Desinstalar Modelador ETABS"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Modelador ETABS"; Filename: "{app}\ModeladorETABS.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ModeladorETABS.exe"; Description: "{cm:LaunchProgram,Modelador ETABS}"; Flags: nowait postinstall skipifsilent
