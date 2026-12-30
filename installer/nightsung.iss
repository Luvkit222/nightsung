; Setup for Nightsung (by Luvkit).
; Build it with installer\build.ps1, which fills the stage folder and passes the version.
; Nothing the user makes (settings, playlists, likes, covers, logs) is ever shipped or removed.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "Nightsung"
#define WindowExe "Nightsung.exe"

[Setup]
AppId={{E943EC7D-7388-4171-A894-BA2F2F4CF0DE}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Luvkit
AppPublisherURL=https://luvkit222.github.io/
AppSupportURL=https://github.com/Luvkit222/nightsung/issues
AppUpdatesURL=https://github.com/Luvkit222/nightsung/releases
AppCopyright=Copyright (C) 2026 Luvkit. GPL-3.0
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableDirPage=no
DisableProgramGroupPage=yes
; Per user, so the app can update itself without asking for admin rights.
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SourceDir=stage
OutputDir=..\out
OutputBaseFilename=Nightsung-Setup-{#AppVersion}
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\icon.ico
UninstallDisplayName={#AppName}
; The look of the app itself: dark, with its icon. (The pictures come from the same drawing.)
WizardStyle=modern dark includetitlebar hidebevels
WizardBackColor=#101011
WizardImageFile={#SourcePath}look\side-*.png
WizardSmallImageFile={#SourcePath}look\top-*.png
; This guard is for setups that run with more rights than the person has. This one doesn't, and the app would inherit it when the last
; page opens it: music that's behind a link to another folder couldn't be read then.
RedirectionGuard=no
Compression=lzma2
SolidCompression=yes
; File times without the time zone of the PC that builds this.
TimeStampsInUTC=yes
CloseApplications=yes
CloseApplicationsFilter=*.exe
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Messages]
SelectDirLabel3=Nightsung will be put in this folder. You can pick another one, like a folder on another drive.
SelectDirBrowseLabel=Click Next to use this folder, or Browse to pick a different one.

[Tasks]
; Not ticked: an icon of the same name may be the person's own (the app's "Add icon" button makes one), and a setup must not replace it.
Name: "desktopicon"; Description: "Put a shortcut on the desktop"; GroupDescription: "Shortcuts:"; Flags: unchecked

[Files]
Source: "*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#WindowExe}"; WorkingDir: "{app}"; IconFilename: "{app}\icon.ico"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#WindowExe}"; WorkingDir: "{app}"; IconFilename: "{app}\icon.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\{#WindowExe}"; WorkingDir: "{app}"; Description: "Open Nightsung now"; Flags: nowait postinstall skipifsilent

[InstallDelete]
; It was called Music Downloader first, and Afterspin after that: those shortcuts and that window program go.
Type: files; Name: "{autoprograms}\Music Downloader.lnk"
Type: files; Name: "{autodesktop}\Music Downloader.lnk"
Type: files; Name: "{autoprograms}\Afterspin.lnk"
Type: files; Name: "{autodesktop}\Afterspin.lnk"
Type: files; Name: "{app}\Afterspin.exe"
Type: files; Name: "{app}\Start Afterspin.bat"
; The window program was here in versions made before the first release.
Type: filesandordirs; Name: "{app}\desktop\target"
Type: files; Name: "{app}\Start Music Downloader.bat"

[UninstallDelete]
; Only the app's own scratch folders. Music, settings and playlists stay.
Type: filesandordirs; Name: "{app}\__pycache__"
Type: filesandordirs; Name: "{app}\.update"

[Code]
// Is there a Python that's new enough? Each folder Windows looks in for programs is asked by its full path, without a command
// shell: a file named pythonw.exe next to the setup is never picked up.
function HasPython(): Boolean;
var
  Folders, Folder, Look: String;
  Code: Integer;
begin
  Result := False;
  Look := '-c "import sys; sys.exit(sys.version_info < (3, 11))"';
  Folders := GetEnv('PATH') + ';';
  while (Folders <> '') and not Result do begin
    Folder := AddBackslash(RemoveQuotes(Copy(Folders, 1, Pos(';', Folders) - 1)));
    Delete(Folders, 1, Pos(';', Folders));
    if Copy(Folder, 2, 2) = ':\' then
      Result := (Exec(Folder + 'pythonw.exe', Look, ExpandConstant('{sys}'), SW_HIDE, ewWaitUntilTerminated, Code) and (Code = 0)) or
        (Exec(Folder + 'pyw.exe', '-3 ' + Look, ExpandConstant('{sys}'), SW_HIDE, ewWaitUntilTerminated, Code) and (Code = 0));
  end;
end;

// Nightsung may still be at work in the folder that this is about, with or without its window. Then it's asked to close, just as its
// own Quit button does, and gets a minute for that. Without this, the new window would show the old app until both were closed.
function Noted(const Note, Name: String): String;
var
  At: Integer;
begin
  Result := '';
  At := Pos('"' + Name + '": ', Note);
  if At = 0 then exit;
  Result := Copy(Note, At + Length(Name) + 4, 200);
  At := Pos(',', Result);
  if At = 0 then At := Pos('}', Result);
  Result := RemoveQuotes(Copy(Result, 1, At - 1));
end;

function Asked(const Folder, How, What: String): Boolean;
var
  Raw: AnsiString;
  Note: String;
  Http: Variant;
begin
  Result := False;
  if not LoadStringFromFile(Folder + '\.running.json', Raw) then exit;
  Note := String(Raw);
  try
    Http := CreateOleObject('WinHttp.WinHttpRequest.5.1');
    Http.SetProxy(1);
    Http.SetTimeouts(2000, 2000, 5000, 10000);
    Http.Open(How, 'http://127.0.0.1:' + Noted(Note, 'port') + What, False);
    Http.SetRequestHeader('X-MD-Token', Noted(Note, 'token'));
    Http.SetRequestHeader('Content-Type', 'application/json');
    Http.Send('{}');
    Result := Http.Status = 200;
  except
    // nobody answers: the note was left behind by an app that isn't running any more
  end;
end;

function InUse(const Name: String): Boolean;
var
  Look: TFileStream;
begin
  Result := False;
  if not FileExists(Name) then exit;
  try
    Look := TFileStream.Create(Name, fmOpenReadWrite or fmShareExclusive);
    Look.Free;
  except
    Result := True;
  end;
end;

function Closed(const Folder: String): Boolean;
var
  N: Integer;
begin
  Result := False;
  if not Asked(Folder, 'POST', '/api/quit') then exit;
  for N := 1 to 240 do begin
    Sleep(250);
    if not FileExists(Folder + '\.running.json') then break;
  end;
  Result := not FileExists(Folder + '\.running.json');
  // its window follows by itself, a few seconds later
  for N := 1 to 60 do begin
    if not (InUse(Folder + '\{#WindowExe}') or InUse(Folder + '\Afterspin.exe') or InUse(Folder + '\desktop\target\release\music-downloader-desktop.exe')) then break;
    Sleep(250);
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Folder: String;
begin
  Result := '';
  Folder := ExpandConstant('{app}');
  if not Asked(Folder, 'GET', '/') then exit;
  if SuppressibleMsgBox('Nightsung is running. It closes now, so this version can go in. Songs that are still downloading stop; you can start those again after.',
      mbInformation, MB_OKCANCEL, IDOK) <> IDOK then
    Result := 'Nightsung is still running. Run this setup again when it may close.'
  else if not Closed(Folder) then
    Result := 'Nightsung didn''t close. Close it yourself, wait a minute, and run this setup again.';
end;

function InitializeUninstall(): Boolean;
begin
  Result := True;
  if Asked(ExpandConstant('{app}'), 'GET', '/') then Closed(ExpandConstant('{app}'));
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
  if not HasPython() then
    Result := MsgBox('Nightsung needs Python 3.11 or newer, and it isn''t on this computer yet.' + #13#10#13#10 +
      'How to get it: open the Microsoft Store, search for Python 3.13 and click Get. Or get it from python.org/downloads.' + #13#10#13#10 +
      'You can keep installing now and add Python after. Keep going?',
      mbConfirmation, MB_YESNO) = IDYES;
end;
