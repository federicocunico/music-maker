; The Windows installer. First: uv run python packaging/build.py
; Then: ISCC packaging\installer.iss   -> installer\Music-Maker-Setup-<version>.exe
; `make installer` does both.

#define Folder "..\build\client"
#define VersionFile FileOpen(Folder + "\version.txt")
#define Version Trim(FileRead(VersionFile))
#expr FileClose(VersionFile)

[Setup]
AppId={{6E0B7C52-3E0C-4F0A-9A43-6D5B6B1F6A11}
AppName=Music Maker
AppVersion={#Version}
AppVerName=Music Maker {#Version}
; For the current user only, so that no administrator is needed.
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Music Maker
DisableDirPage=auto
DisableProgramGroupPage=yes
DefaultGroupName=Music Maker
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=..\installer
OutputBaseFilename=Music-Maker-Setup-{#Version}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName=Music Maker
; Held by launch.ps1 while its window is open: Windows does not replace or delete files in use.
AppMutex=Music-Maker-Open

[Messages]
WelcomeLabel2=This will install [name/ver] for you only.%n%nThe first start downloads about 11 GB (Python packages and models), so it needs an internet connection and about 20 GB of free space.%n%nAn NVIDIA graphics card is recommended.

[InstallDelete]
; Files of an older version. "data" holds the downloads and the choice of the model, and stays.
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\tools"
Type: filesandordirs; Name: "{app}\licences"

[Files]
Source: "{#Folder}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\Music Maker"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\launch.ps1"""; WorkingDir: "{app}"
Name: "{group}\Choose the main model"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\launch.ps1"" -MainModel"; WorkingDir: "{app}"
Name: "{group}\My songs"; Filename: "{%USERPROFILE}\Music Maker"
Name: "{group}\Uninstall Music Maker"; Filename: "{uninstallexe}"

[Dirs]
; Songs: never removed by the uninstaller.
Name: "{%USERPROFILE}\Music Maker"; Flags: uninsneveruninstall

[Run]
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\launch.ps1"""; WorkingDir: "{app}"; Description: "Start Music Maker"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
; What the program downloaded or wrote in its own folder.
Type: filesandordirs; Name: "{app}\data"
Type: filesandordirs; Name: "{app}\app"
Type: dirifempty; Name: "{app}"

[Code]
const
  RuntimeUrl = 'https://aka.ms/vs/17/release/vc_redist.x64.exe';

function RuntimeMissing: Boolean;
begin
  { PyTorch needs these files, and neither PyTorch nor Python brings them. With "sys" this 32-bit
    installer looks into the folder for 32-bit programs, where the second one never is. }
  Result := not FileExists(ExpandConstant('{sysnative}\msvcp140.dll')) or not FileExists(ExpandConstant('{sysnative}\vcruntime140_1.dll'));
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Result := '';
  if RuntimeMissing then begin
    { Signed by Microsoft; Windows asks for an administrator only here. }
    try
      DownloadTemporaryFile(RuntimeUrl, 'vc_redist.x64.exe', '', nil);
    except
      Result := 'The Microsoft Visual C++ runtime could not be downloaded. Check the internet connection and try again.';
      exit;
    end;
    if not ShellExec('', ExpandConstant('{tmp}\vc_redist.x64.exe'), '/install /passive /norestart', '', SW_SHOW, ewWaitUntilTerminated, Code)
       or ((Code <> 0) and (Code <> 1638) and (Code <> 3010)) then
      Result := 'The Microsoft Visual C++ runtime was not installed. Music Maker needs it.';
  end;
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
begin
  if (Step = usPostUninstall) and not UninstallSilent then
    MsgBox('Music Maker was removed. Your songs are still in ' + ExpandConstant('{%USERPROFILE}\Music Maker') + '.', mbInformation, MB_OK);
end;
