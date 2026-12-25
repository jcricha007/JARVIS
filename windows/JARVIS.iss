[Setup]
AppId=JarvisDesk.Jarvis
AppName=JARVIS
AppVersion=0.1.0-rc1
VersionInfoVersion=0.1.0.0
DefaultDirName={localappdata}\Programs\JARVIS
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=JARVIS-0.1.0-rc1-Setup
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\JARVIS.exe
WizardStyle=modern
[Files]
Source: "..\dist\JARVIS\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{autoprograms}\JARVIS"; Filename: "{app}\JARVIS.exe"
Name: "{autoprograms}\JARVIS Desktop Check"; Filename: "{app}\JARVIS.exe"; Parameters: "--qualify"
[Run]
Filename: "{app}\JARVIS.exe"; Description: "Open JARVIS"; Flags: nowait postinstall skipifsilent
