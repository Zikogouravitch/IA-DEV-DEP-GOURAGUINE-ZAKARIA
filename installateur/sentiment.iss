#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{B7E3C1A2-5D4F-4E8A-9C21-3F6A7D8E9B10}
AppName=sentiment-app
AppVersion={#AppVersion}
AppPublisher=A. Larhlimi
DefaultDirName={localappdata}\Programs\sentiment-app
DefaultGroupName=sentiment-app
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=Output
OutputBaseFilename=sentiment-app-{#AppVersion}-setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ChangesEnvironment=yes
UninstallDisplayName=sentiment-app

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "addtopath"; Description: "Ajouter sentiment au PATH de l'utilisateur"

[Files]
Source: "build\app\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\Analyser un avis"; Filename: "{cmd}"; Parameters: "/k """"{app}\sentiment.cmd"" --help"""; WorkingDir: "{userdocs}"
Name: "{group}\Desinstaller"; Filename: "{uninstallexe}"

[Registry]
Root: HKCU; Subkey: "Environment"; ValueType: expandsz; ValueName: "Path"; ValueData: "{olddata};{app}"; Check: NeedsAddPath(ExpandConstant('{app}')); Tasks: addtopath

[Code]
function NeedsAddPath(Param: string): Boolean;
var
  OrigPath: string;
begin
  if not RegQueryStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', OrigPath) then
  begin
    Result := True;
    Exit;
  end;
  Result := Pos(';' + Lowercase(Param) + ';', ';' + Lowercase(OrigPath) + ';') = 0;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  P, D: string;
  I: Integer;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    if RegQueryStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', P) then
    begin
      D := ExpandConstant('{app}');
      P := ';' + P + ';';
      I := Pos(';' + Lowercase(D) + ';', Lowercase(P));
      if I > 0 then
      begin
        Delete(P, I, Length(D) + 1);
        while (Length(P) > 0) and (P[1] = ';') do Delete(P, 1, 1);
        while (Length(P) > 0) and (P[Length(P)] = ';') do Delete(P, Length(P), 1);
        RegWriteExpandStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', P);
      end;
    end;
  end;
end;
