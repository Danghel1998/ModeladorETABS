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
PrivilegesRequired=admin
CloseApplications=force
RestartApplications=no
UninstallDisplayName=Modelador ETABS
SetupIconFile=recursos\icono.ico
UninstallDisplayIcon={app}\icono.ico
ChangesAssociations=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
Type: files; Name: "{app}\ModeladorETABS.exe"
Type: files; Name: "{group}\Modelador ETABS.lnk"
Type: files; Name: "{autodesktop}\Modelador ETABS.lnk"

[Files]
Source: "dist\Modelador ETABS.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "recursos\icono.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Modelador ETABS"; Filename: "{app}\Modelador ETABS.exe"; IconFilename: "{app}\icono.ico"; AppUserModelID: "Oliden.ModeladorETABS"
Name: "{group}\Desinstalar Modelador ETABS"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Modelador ETABS"; Filename: "{app}\Modelador ETABS.exe"; IconFilename: "{app}\icono.ico"; Tasks: desktopicon

[Run]
Filename: "{sys}\ie4uinit.exe"; Parameters: "-show"; Flags: runhidden nowait skipifdoesntexist
Filename: "{app}\Modelador ETABS.exe"; Description: "{cm:LaunchProgram,Modelador ETABS}"; Flags: nowait postinstall skipifsilent
