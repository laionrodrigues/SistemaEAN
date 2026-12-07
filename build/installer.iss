; Inno Setup — GTIN Capture Pro v10 (instalação por usuário, sem admin)
#define AppVersion "10.0"
#ifndef DistDir
  #define DistDir "..\dist"
#endif

[Setup]
AppId={{AFDC2815-813A-447B-893D-1A0001BA8AD6}
AppName=GTIN Capture Pro
AppVersion={#AppVersion}
AppPublisher=Oriontax
DefaultDirName={localappdata}\Programs\GTINCapturePro
DefaultGroupName=GTIN Capture Pro
PrivilegesRequired=lowest
OutputDir={#DistDir}
OutputBaseFilename=GTINCapturePro-{#AppVersion}-setup
SetupIconFile=..\gtin_capture\assets\oriontax.ico
Compression=lzma2
SolidCompression=yes
AppMutex=GTINCaptureProV10
CloseApplications=yes
UninstallDisplayIcon={app}\GTINCapturePro.exe

[Languages]
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "startup"; Description: "Iniciar com o Windows"; Flags: unchecked

[Files]
Source: "{#DistDir}\GTINCapturePro\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\GTIN Capture Pro"; Filename: "{app}\GTINCapturePro.exe"
Name: "{userstartup}\GTIN Capture Pro"; Filename: "{app}\GTINCapturePro.exe"; Tasks: startup

[Run]
Filename: "{app}\GTINCapturePro.exe"; Description: "Abrir o GTIN Capture Pro"; Flags: nowait postinstall skipifsilent

; %APPDATA%\GTINCapturePro (histórico) não é removido na desinstalação.
[Code]
function InitializeSetup(): Boolean;
begin
  Result := True;
  if FindWindowByWindowName('Oriontax - GTIN') <> 0 then
    MsgBox('Feche o GTIN Capture (versão anterior) antes de continuar, para liberar as teclas F8 e F9.', mbInformation, MB_OK);
end;
