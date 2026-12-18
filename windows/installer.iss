; Inno Setup 6 script — compile via windows/build.ps1 (passes /DAppVersion=x.y.z)
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
; Never change AppId: it lets updates replace the existing installation.
AppId={{6D1B2C7E-4A52-4E0B-9D5B-A1C0F3E8B7A1}
AppName=AnyLoader
AppVersion={#AppVersion}
AppPublisher=N30Z
AppPublisherURL=https://github.com/N30Z/AnyLoader
DefaultDirName={localappdata}\Programs\AnyLoader
DefaultGroupName=AnyLoader
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=Output
OutputBaseFilename=AnyLoader-Setup-{#AppVersion}
SetupIconFile=build\AnyLoader.ico
UninstallDisplayIcon={app}\AnyLoader.exe
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
DisableProgramGroupPage=yes
; Same setup file is used for first installs and silent self-updates.

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked
Name: "autostart"; Description: "AnyLoader beim Windows-Start im Tray starten"; Flags: unchecked

[Files]
Source: "build\dist\AnyLoader\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion createallsubdirs
Source: "build\MicrosoftEdgeWebview2Setup.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall; Check: NeedsWebView2

[Icons]
Name: "{autoprograms}\AnyLoader"; Filename: "{app}\AnyLoader.exe"
Name: "{autodesktop}\AnyLoader"; Filename: "{app}\AnyLoader.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "AnyLoader"; ValueData: """{app}\AnyLoader.exe"""; Tasks: autostart; Flags: uninsdeletevalue

[Run]
Filename: "{tmp}\MicrosoftEdgeWebview2Setup.exe"; Parameters: "/silent /install"; StatusMsg: "Microsoft Edge WebView2 wird installiert ..."; Check: NeedsWebView2; Flags: waituntilterminated
; interactive install: offer "launch"; silent (= self-update): relaunch automatically
Filename: "{app}\AnyLoader.exe"; Description: "AnyLoader starten"; Flags: nowait postinstall skipifsilent
Filename: "{app}\AnyLoader.exe"; Flags: nowait; Check: WizardSilent

[UninstallDelete]
; The app tree is fully owned by the installer; user data lives in %APPDATA%\AnyLoader and is kept.
Type: filesandordirs; Name: "{app}\app"

[Code]
function WebView2Installed: Boolean;
var v: String;
begin
  Result := RegQueryStringValue(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', v)
         or RegQueryStringValue(HKCU, 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', v);
  if Result then Result := (v <> '') and (v <> '0.0.0.0');
end;

function NeedsWebView2: Boolean;
begin
  Result := not WebView2Installed;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    if MsgBox('Auch alle AnyLoader-Daten (Einstellungen, Abos, Verlauf) löschen?'#13#10'Heruntergeladene Dateien bleiben in jedem Fall erhalten.',
              mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(ExpandConstant('{userappdata}\AnyLoader'), True, True, True);
end;
