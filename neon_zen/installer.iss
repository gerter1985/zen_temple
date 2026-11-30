[Setup]
AppName=Neon Zen 2.0
AppVersion=2.0.0
AppPublisher=Євген Гертер
DefaultDirName={autopf}\NeonZen
DefaultGroupName=Neon Zen 2.0
OutputDir=Output
OutputBaseFilename=NeonZen_2.0_Setup
Compression=lzma2/fast
SolidCompression=no
DiskSpanning=no

[Files]
Source: "build\windows\x64\runner\Release\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Neon Zen 2.0"; Filename: "{app}\meditation_app.exe"
Name: "{autodesktop}\Neon Zen 2.0"; Filename: "{app}\meditation_app.exe"

[Run]
Filename: "{app}\meditation_app.exe"; Description: "Запустити Neon Zen 2.0"; Flags: nowait postinstall skipifsilent
