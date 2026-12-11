; Trilomo Studio – Setup (Inno Setup 6.5+)
; build: installer\build_setup.bat  (it fetches Python, WebView2 and the offline wheels into installer\_cache, then compiles)
;
; What the Setup does
;  1. copies Trilomo Studio to %LOCALAPPDATA%\Programs\TrilomoStudio (no admin needed; any other folder is fine)
;  2. uses your Python 3.12 / 3.13 / 3.11 if it exists, otherwise installs the bundled Python 3.12 silently (just for you)
;  3. makes Trilomo's own .venv and installs its parts offline (pywebview, Pillow, ffmpeg) from the bundled wheels
;  4. installs Microsoft WebView2 only if it is missing (Windows 11 already has it)
;  5. remembers your previous-data folder and the folder of the older Lumo tool (its drawings + models are read from
;     there until you copy them in), and can import the settings of a Trilomo you were running from the zip
;  6. optional: installs the heavy parts (Whisper, image robot), the Lumo render engine (torch CPU, internet) and the
;     After Effects panel "Trilomo Lumo". Existing settings, keys, library and Lumo projects are never touched.
;  Lumo (studio, lip-sync, After Effects panel) is part of Trilomo since 1.0: one program, one Setup, one update.
;  7. Start menu + desktop shortcut + a normal uninstaller (which asks before deleting settings or backups)
; Updates later: drop the zip on Trilomo (Settings › Version & update). Running a newer Setup over it also works.

#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
#define PyInstaller "python-3.12.10-amd64.exe"

[Setup]
AppId={{6E3B2A51-9C4D-4F7B-A2E1-7D5C3B8A9F10}
AppName=Trilomo Studio
AppVersion={#AppVersion}
AppVerName=Trilomo Studio {#AppVersion}
AppPublisher=trilomo
VersionInfoVersion={#AppVersion}
VersionInfoProductName=Trilomo Studio
DefaultDirName={localappdata}\Programs\TrilomoStudio
DefaultGroupName=Trilomo Studio
DisableProgramGroupPage=yes
DisableWelcomePage=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=Output
OutputBaseFilename=TrilomoSetup_{#AppVersion}
SetupIconFile=..\web\trilomo.ico
UninstallDisplayIcon={app}\web\trilomo.ico
UninstallDisplayName=Trilomo Studio
Compression=lzma2/ultra64
SolidCompression=yes
LZMAUseSeparateProcess=yes
WizardStyle=modern
WizardImageFile=_cache\wizard.bmp,_cache\wizard_2x.bmp
WizardSmallImageFile=_cache\wizard_small.bmp,_cache\wizard_small_2x.bmp
ShowLanguageDialog=auto
UsePreviousAppDir=yes
UsePreviousTasks=yes
CloseApplications=no
SetupLogging=yes

[Languages]
Name: "fa"; MessagesFile: "Farsi.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Messages]
fa.WelcomeLabel2=Trilomo Studio نسخه‌ی {#AppVersion} روی این کامپیوتر نصب می‌شود.%n%nپایتون، پنجره‌ی برنامه و ffmpeg هم اگر لازم باشد خودکار آماده می‌شوند. همه‌ی داده‌ها (کتابخانه، کلیدها، اسکریپت‌ها، اپیزودها) در یک پوشه‌ی TrilomoData کنار برنامه است و با نصب یا آپدیت دست نمی‌خورد.
en.WelcomeLabel2=This installs Trilomo Studio {#AppVersion}.%n%nPython, the app window and ffmpeg are prepared automatically when needed. All your data (library, keys, scripts, episodes) lives in one TrilomoData folder next to the program and is never touched by installs or updates.

[CustomMessages]
fa.Extra=بیشتر:
en.Extra=Extra:
fa.DeskIcon=آیکون روی دسکتاپ
en.DeskIcon=Desktop icon
fa.EnginesTask=اجزای سنگین را هم الان نصب کن: Whisper و روبات تصویر (اینترنت لازم است؛ چند دقیقه)
en.EnginesTask=Also install the heavy parts now: Whisper and the image robot (internet, a few minutes)
fa.LumoTask=موتور رندر لومو را هم نصب کن (torch و لیپ‌سینک؛ حدود ۱ گیگابایت اینترنت). اگر پایتون آماده‌ی نسخه‌ی قبلی پیدا شود، همان به کار می‌رود
en.LumoTask=Also install the Lumo render engine (torch + lip-sync, about 1 GB download). A ready Python of the older Lumo folder is reused
fa.PanelTask=پنل افتر «Trilomo Lumo» را نصب کن (پنجره‌ی اجازه‌ی ویندوز باز می‌شود)
en.PanelTask=Install the After Effects panel "Trilomo Lumo" (Windows asks for permission)
fa.StPanel=نصب پنل افتر Trilomo Lumo…
en.StPanel=Installing the After Effects panel Trilomo Lumo...
fa.EngTitle=داده‌های قبلی و طرح‌های لومو
en.EngTitle=Previous data and the Lumo drawings
fa.EngSub=Trilomo یک برنامه است؛ اگر قبلاً داده‌ای داشتی، یک بار کپی می‌شود.
en.EngSub=Trilomo is one program; if you had data before, it is copied once.
fa.EngInfo=همه اختیاری است؛ خالی بگذاری، Trilomo خودش پیدا می‌کند. پوشه‌ی قبلی فقط خوانده می‌شود و دست‌نخورده به‌عنوان پشتیبان می‌ماند. خانه‌ی سوم فقط وقتی است که تا حالا Trilomo را از زیپ اجرا می‌کردی.
en.EngInfo=All optional; leave empty and Trilomo finds them itself. The old folder is only read and stays untouched as a backup. The third box is only for a Trilomo you ran from a zip so far.
fa.EngMV=پوشه‌ی داده‌های قبلی کتابخانه و اسکریپت‌ها (اختیاری)
en.EngMV=Folder of your previous library and script data (optional)
fa.EngMS=پوشه‌ی قبلی لومو با طرح‌ها و مدل‌ها (همان که پوشه‌های studio و assets داخلش است؛ فقط خوانده می‌شود)
en.EngMS=Older Lumo folder with the drawings and models (it has studio and assets inside; only read)
fa.EngOld=پوشه‌ی Trilomo قبلی که از زیپ اجرا می‌کردی (اختیاری)
en.EngOld=Previous Trilomo folder from the zip (optional)
fa.BadMV=در این پوشه داده‌ی قبلی پیدا نشد (config.json و پوشه‌ی data):
en.BadMV=No previous data found in this folder (config.json and a data folder):
fa.BadMS=داخل این پوشه studio\studio_server.py نیست:
en.BadMS=studio\studio_server.py is not in this folder:
fa.BadOld=داخل این پوشه trilomo.py نیست:
en.BadOld=trilomo.py is not in this folder:
fa.CloseTrilomo=Trilomo Studio باز است. برای نصب باید بسته شود (کار ذخیره‌شده‌ات از بین نمی‌رود). ببندمش؟
en.CloseTrilomo=Trilomo Studio is open and has to close for the installation (your saved work stays). Close it now?
fa.StillRunning=Trilomo Studio هنوز باز است. ببندش و دوباره «بعدی» را بزن.
en.StillRunning=Trilomo Studio is still open. Close it and press Next again.
fa.StPython=نصب پایتون 3.12 (فقط برای همین کاربر)…
en.StPython=Installing Python 3.12 (for this user only)...
fa.StVenv=ساختن محیط پایتون Trilomo…
en.StVenv=Creating Trilomo's Python environment...
fa.StPip=نصب اجزای برنامه (بدون اینترنت اگر ممکن باشد)…
en.StPip=Installing the program parts (offline when possible)...
fa.StWebView=نصب WebView2 مایکروسافت…
en.StWebView=Installing Microsoft WebView2...
fa.StSettings=ذخیره‌ی تنظیمات…
en.StSettings=Saving settings...
fa.StEngines=آماده کردن اجزای سنگین و موتور لومو (اگر لازم باشد چند دقیقه طول می‌کشد)…
en.StEngines=Preparing the heavy parts and the Lumo engine (can take a few minutes)...
fa.NoPython=پایتون نصب نشد. پایتون 3.12 را از python.org نصب کن و Setup را دوباره اجرا کن. گزارش: logs\setup.log
en.NoPython=Python could not be installed. Install Python 3.12 from python.org and run Setup again. Log: logs\setup.log
fa.PipFailed=بعضی از اجزای Trilomo نصب نشدند (گزارش: logs\setup.log). برنامه باز می‌شود؛ از «تنظیمات › نسخه و آپدیت › سلامت نصب» می‌توانی دوباره امتحان کنی.
en.PipFailed=Some parts could not be installed (log: logs\setup.log). Trilomo still opens; retry from Settings › Version & update › Install health.
fa.LaunchNow=اجرای Trilomo Studio
en.LaunchNow=Start Trilomo Studio
fa.Debug=Trilomo Studio (حالت عیب‌یابی)
en.Debug=Trilomo Studio (debug)
fa.DelSettings=تنظیمات Trilomo، گزارش‌ها و پشتیبان‌های آپدیت هم پاک شوند؟%n%nپوشه‌ی داده‌ها (TrilomoData)، پروژه‌ها، صداهای پوشه‌ی voices و پوشه‌ی قبلی لومو در هر حال دست نمی‌خورند.
en.DelSettings=Also delete Trilomo's settings, logs and update backups?%n%nYour data folder (TrilomoData), projects, the voices folder and the older Lumo folder are never touched.

[Tasks]
Name: "desktopicon"; Description: "{cm:DeskIcon}"; GroupDescription: "{cm:Extra}"
Name: "engines"; Description: "{cm:EnginesTask}"; GroupDescription: "{cm:Extra}"
Name: "lumoengine"; Description: "{cm:LumoTask}"; GroupDescription: "{cm:Extra}"; Flags: unchecked
Name: "aepanel"; Description: "{cm:PanelTask}"; GroupDescription: "{cm:Extra}"

[Files]
Source: "..\*"; DestDir: "{app}"; Excludes: "\.venv,__pycache__,*.pyc,\config.json,\config.json.*,\logs,\backups,\installer,\PARITY.json,\TrilomoData,\core\config.json,\core\data,\core\library,\core\episodes,\core\models,\core\bin,*.zip,\voices\*,*.trilomo-new,\.git,\lumo\paths.json,\lumo\.venv"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "TrilomoSetup.iss"; DestDir: "{app}\installer"; Flags: ignoreversion
Source: "build_setup.bat"; DestDir: "{app}\installer"; Flags: ignoreversion
Source: "make_art.py"; DestDir: "{app}\installer"; Flags: ignoreversion
Source: "Farsi.isl"; DestDir: "{app}\installer"; Flags: ignoreversion
Source: "_cache\wheels\*"; DestDir: "{app}\installer\wheels"; Flags: ignoreversion
Source: "_cache\MicrosoftEdgeWebview2Setup.exe"; DestDir: "{app}\installer"; Flags: ignoreversion
Source: "_cache\{#PyInstaller}"; Flags: dontcopy

[Dirs]
Name: "{app}\voices"
Name: "{app}\logs"

[Icons]
Name: "{group}\Trilomo Studio"; Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\trilomo.py"""; WorkingDir: "{app}"; IconFilename: "{app}\web\trilomo.ico"; Comment: "Trilomo Studio"
Name: "{group}\{cm:Debug}"; Filename: "{app}\Trilomo (debug).bat"; WorkingDir: "{app}"; IconFilename: "{app}\web\trilomo.ico"
Name: "{group}\{cm:UninstallProgram,Trilomo Studio}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Trilomo Studio"; Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\trilomo.py"""; WorkingDir: "{app}"; IconFilename: "{app}\web\trilomo.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\trilomo.py"""; WorkingDir: "{app}"; Description: "{cm:LaunchNow}"; Flags: postinstall nowait skipifsilent; Check: VenvReady

[UninstallDelete]
Type: filesandordirs; Name: "{app}\.venv"
Type: filesandordirs; Name: "{app}\__pycache__"
Type: filesandordirs; Name: "{app}\adobe\__pycache__"
Type: files; Name: "{app}\installer\installed.json"
Type: filesandordirs; Name: "{app}\core\__pycache__"
Type: files; Name: "{app}\PARITY.json"

[Code]
const
  HUB = 'http://127.0.0.1:8700';
  WV2 = '{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';

var
  EnginePage: TInputQueryWizardPage;
  PyExe, SetupLog: String;

// ---------- small helpers
function HttpCall(const Method, Url: String; var Body: String): Boolean;
var
  Req: Variant;
begin
  Result := False;
  Body := '';
  try
    Req := CreateOleObject('WinHttp.WinHttpRequest.5.1');
    Req.SetTimeouts(800, 800, 800, 1500);
    Req.Open(Method, Url, False);
    Req.SetRequestHeader('Content-Type', 'application/json');
    if Method = 'POST' then Req.Send('{}') else Req.Send('');
    Body := Req.ResponseText;
    Result := (Req.Status = 200);
  except
    Result := False;
  end;
end;

function TrilomoRunning: Boolean;
var
  B: String;
begin
  Result := HttpCall('GET', HUB + '/api/ping', B) and (Pos('Trilomo', B) > 0);
end;

procedure CloseTrilomo;
var
  B: String;
  I: Integer;
begin
  HttpCall('POST', HUB + '/api/app/quit', B);
  for I := 1 to 24 do
  begin
    Sleep(500);
    if not TrilomoRunning then Break;
  end;
  Sleep(800);
end;

function TryPyKey(Root: Integer; const Ver: String; var Exe: String): Boolean;
var
  P: String;
begin
  Result := False;
  if RegQueryStringValue(Root, 'Software\Python\PythonCore\' + Ver + '\InstallPath', 'ExecutablePath', P) and FileExists(P) then
  begin
    Exe := P; Result := True; Exit;
  end;
  if RegQueryStringValue(Root, 'Software\Python\PythonCore\' + Ver + '\InstallPath', '', P) then
  begin
    P := AddBackslash(P) + 'python.exe';
    if FileExists(P) then begin Exe := P; Result := True; end;
  end;
end;

function FindPython(var Exe: String): Boolean;
var
  Vers: array[0..2] of String;
  I: Integer;
begin
  Vers[0] := '3.12'; Vers[1] := '3.13'; Vers[2] := '3.11';
  Result := False;
  for I := 0 to 2 do
    if TryPyKey(HKCU, Vers[I], Exe) or TryPyKey(HKLM64, Vers[I], Exe) or TryPyKey(HKLM32, Vers[I], Exe) then
    begin
      Result := True; Exit;
    end;
  if FileExists(ExpandConstant('{localappdata}\Programs\Python\Python312\python.exe')) then
  begin
    Exe := ExpandConstant('{localappdata}\Programs\Python\Python312\python.exe'); Result := True;
  end;
end;

function WebView2Installed: Boolean;
var
  V: String;
begin
  Result := (RegQueryStringValue(HKLM32, 'SOFTWARE\Microsoft\EdgeUpdate\Clients\' + WV2, 'pv', V) and (V <> '') and (V <> '0.0.0.0'))
    or (RegQueryStringValue(HKCU, 'Software\Microsoft\EdgeUpdate\Clients\' + WV2, 'pv', V) and (V <> '') and (V <> '0.0.0.0'));
end;

function VenvReady: Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\.venv\Scripts\pythonw.exe'));
end;

function Clean(const S: String): String;
begin
  Result := RemoveBackslashUnlessRoot(Trim(S));
end;

procedure Status(const S: String);
begin
  WizardForm.StatusLabel.Caption := S;
  WizardForm.FilenameLabel.Caption := '';
  Log(S);
end;

// runs a program hidden; its output goes to {app}\logs\setup.log
function RunLogged(const Exe, Params: String): Integer;
var
  Rc: Integer;
begin
  Log('run: "' + Exe + '" ' + Params);
  if not Exec(ExpandConstant('{cmd}'), '/C ""' + Exe + '" ' + Params + ' >> "' + SetupLog + '" 2>&1"',
              ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, Rc) then
    Rc := -1;
  Log('exit code ' + IntToStr(Rc));
  Result := Rc;
end;

// ---------- wizard
procedure GuessDir(Index: Integer; const Marker: String; const Cands: array of String);
var
  I: Integer;
begin
  if EnginePage.Values[Index] <> '' then Exit;
  for I := 0 to GetArrayLength(Cands) - 1 do
    if FileExists(AddBackslash(Cands[I]) + Marker) then
    begin
      EnginePage.Values[Index] := Cands[I]; Exit;
    end;
end;

procedure BrowseClick(Sender: TObject);
var
  I: Integer;
  D: String;
begin
  I := TNewButton(Sender).Tag;
  D := Clean(EnginePage.Values[I]);
  if BrowseForFolder(EnginePage.PromptLabels[I].Caption, D, False) then
    EnginePage.Values[I] := D;
end;

procedure AddBrowse(I: Integer);
var
  B: TNewButton;
  E: TPasswordEdit;
  W: Integer;
begin
  E := EnginePage.Edits[I];
  W := ScaleX(84);
  B := TNewButton.Create(EnginePage);
  B.Parent := EnginePage.Surface;
  B.Caption := SetupMessage(msgButtonWizardBrowse);
  B.Tag := I;
  B.OnClick := @BrowseClick;
  B.Top := E.Top - ScaleY(1);
  B.Height := E.Height + ScaleY(2);
  B.Width := W;
  E.Width := E.Width - W - ScaleX(8);
  B.Left := E.Left + E.Width + ScaleX(8);       // laid out left-to-right; Inno mirrors the page for Persian
  E.Anchors := [akLeft, akTop, akRight];        // same anchoring as Inno's own folder pages, so a resize keeps the gap
  B.Anchors := [akTop, akRight];
end;

procedure InitializeWizard;
begin
  EnginePage := CreateInputQueryPage(wpSelectTasks, CustomMessage('EngTitle'), CustomMessage('EngSub'), CustomMessage('EngInfo'));
  EnginePage.Add(CustomMessage('EngMV'), False);
  EnginePage.Add(CustomMessage('EngMS'), False);
  EnginePage.Add(CustomMessage('EngOld'), False);
  AddBrowse(0); AddBrowse(1); AddBrowse(2);
  EnginePage.Values[0] := GetPreviousData('MemeVault', '');
  EnginePage.Values[1] := GetPreviousData('MascotStudio', '');
  EnginePage.Values[2] := '';
  GuessDir(0, 'memevault.py', ['F:\Projects\Youtube\MemeVault', 'F:\Projects\Youtube\meme_library\MemeVault', 'G:\Program Files\MemeVault',
           ExpandConstant('{userdesktop}\MemeVault'), ExpandConstant('{userdocs}\MemeVault'), 'D:\MemeVault', 'E:\MemeVault', 'F:\MemeVault']);
  GuessDir(1, 'studio\studio_server.py', ['F:\Projects\Youtube\MascotStudio', 'G:\Program Files\MascotStudio',
           ExpandConstant('{userdesktop}\MascotStudio'), ExpandConstant('{userdocs}\MascotStudio'), 'D:\MascotStudio', 'E:\MascotStudio', 'F:\MascotStudio']);
  GuessDir(2, 'trilomo.py', ['F:\Projects\Youtube\TrilomoStudio', ExpandConstant('{userdesktop}\TrilomoStudio'),
           ExpandConstant('{userdocs}\TrilomoStudio'), ExpandConstant('{userdesktop}\TrilomoStudio\TrilomoStudio')]);
end;

procedure RegisterPreviousData(PreviousDataKey: Integer);
begin
  SetPreviousData(PreviousDataKey, 'MemeVault', Clean(EnginePage.Values[0]));
  SetPreviousData(PreviousDataKey, 'MascotStudio', Clean(EnginePage.Values[1]));
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  D: String;
begin
  Result := True;
  if CurPageID <> EnginePage.ID then Exit;
  D := Clean(EnginePage.Values[0]);
  if (D <> '') and not (FileExists(AddBackslash(D) + 'config.json') or FileExists(AddBackslash(D) + 'memevault.py') or FileExists(AddBackslash(D) + 'engine.py')) then
  begin
    SuppressibleMsgBox(CustomMessage('BadMV') + #13#10 + D, mbError, MB_OK, IDOK); Result := False; Exit;
  end;
  D := Clean(EnginePage.Values[1]);
  if (D <> '') and not FileExists(AddBackslash(D) + 'studio\studio_server.py') then
  begin
    SuppressibleMsgBox(CustomMessage('BadMS') + #13#10 + D, mbError, MB_OK, IDOK); Result := False; Exit;
  end;
  D := Clean(EnginePage.Values[2]);
  if (D <> '') and not FileExists(AddBackslash(D) + 'trilomo.py') then
  begin
    SuppressibleMsgBox(CustomMessage('BadOld') + #13#10 + D, mbError, MB_OK, IDOK); Result := False; Exit;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if TrilomoRunning then
  begin
    if SuppressibleMsgBox(CustomMessage('CloseTrilomo'), mbConfirmation, MB_OKCANCEL, IDOK) = IDOK then
      CloseTrilomo;
    if TrilomoRunning then Result := CustomMessage('StillRunning');
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Rc: Integer;
  App, VenvPy, Wheels, Req, Args, D: String;
begin
  if CurStep <> ssPostInstall then Exit;
  App := ExpandConstant('{app}');
  ForceDirectories(App + '\logs');
  SetupLog := App + '\logs\setup.log';
  VenvPy := App + '\.venv\Scripts\python.exe';
  Wheels := App + '\installer\wheels';
  Req := App + '\requirements.txt';
  WizardForm.ProgressGauge.Style := npbstMarquee;
  try
    // 1. Python + Trilomo's own .venv
    PyExe := '';
    FindPython(PyExe);
    if not FileExists(VenvPy) then
    begin
      if PyExe = '' then
      begin
        Status(CustomMessage('StPython'));
        ExtractTemporaryFile('{#PyInstaller}');
        Exec(ExpandConstant('{tmp}\{#PyInstaller}'),
             '/quiet InstallAllUsers=0 PrependPath=0 Include_test=0 Include_doc=0 Include_launcher=0 Shortcuts=0 AssociateFiles=0',
             '', SW_HIDE, ewWaitUntilTerminated, Rc);
        Log('python installer exit code ' + IntToStr(Rc));
        FindPython(PyExe);
      end;
      if PyExe = '' then
        SuppressibleMsgBox(CustomMessage('NoPython'), mbError, MB_OK, IDOK)
      else
      begin
        Status(CustomMessage('StVenv'));
        RunLogged(PyExe, '-m venv "' + App + '\.venv"');
      end;
    end;
    // 2. Trilomo's parts: offline first, then online as a fallback
    if FileExists(VenvPy) then
    begin
      Status(CustomMessage('StPip'));
      Rc := RunLogged(VenvPy, '-m pip install --no-index --find-links "' + Wheels + '" -r "' + Req + '" --disable-pip-version-check');
      if Rc <> 0 then
        Rc := RunLogged(VenvPy, '-m pip install --find-links "' + Wheels + '" -r "' + Req + '" --disable-pip-version-check --timeout 60 --retries 5');
      if Rc <> 0 then
        SuppressibleMsgBox(CustomMessage('PipFailed'), mbInformation, MB_OK, IDOK);
    end;
    // 3. WebView2 (the engine of the app window) only if missing
    if not WebView2Installed then
    begin
      Status(CustomMessage('StWebView'));
      Exec(App + '\installer\MicrosoftEdgeWebview2Setup.exe', '/silent /install', '', SW_HIDE, ewWaitUntilTerminated, Rc);
      Log('webview2 setup exit code ' + IntToStr(Rc));
    end;
    // 4. folders + imported settings (+ 5. engines' .venv if asked)
    if FileExists(VenvPy) then
    begin
      Args := '-u "' + App + '\trilomo.py" --post-install --by setup';
      D := Clean(EnginePage.Values[0]); if D <> '' then Args := Args + ' --memevault "' + D + '"';
      D := Clean(EnginePage.Values[1]); if D <> '' then Args := Args + ' --mascot "' + D + '"';
      D := Clean(EnginePage.Values[2]); if D <> '' then Args := Args + ' --import-from "' + D + '"';
      if WizardIsTaskSelected('engines') or WizardIsTaskSelected('lumoengine') then
      begin
        Args := Args + ' --setup-engines';
        if WizardIsTaskSelected('lumoengine') then Args := Args + ' --lumo';
        if PyExe <> '' then Args := Args + ' --base-python "' + PyExe + '"';
        Status(CustomMessage('StEngines'));
      end
      else
        Status(CustomMessage('StSettings'));
      RunLogged(VenvPy, Args);
    end;
    // 6. the After Effects panel "Trilomo Lumo" (the script finds After Effects itself and asks Windows for permission)
    if WizardIsTaskSelected('aepanel') and FileExists(App + '\lumo\AE\install_panel.ps1') then
    begin
      Status(CustomMessage('StPanel'));
      Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -File "' + App + '\lumo\AE\install_panel.ps1" -NoPause', App + '\lumo', SW_SHOW, ewWaitUntilTerminated, Rc);
      Log('ae panel exit code ' + IntToStr(Rc));
    end;
  finally
    WizardForm.ProgressGauge.Style := npbstNormal;
  end;
end;

// ---------- uninstall
function InitializeUninstall: Boolean;
begin
  Result := True;
  if TrilomoRunning then CloseTrilomo;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  App: String;
begin
  if CurUninstallStep <> usPostUninstall then Exit;
  App := ExpandConstant('{app}');
  if SuppressibleMsgBox(CustomMessage('DelSettings'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
  begin
    DeleteFile(App + '\config.json');
    DeleteFile(App + '\PARITY.json');
    DelTree(App + '\logs', True, True, True);
    DelTree(App + '\backups', True, True, True);
    DelTree(ExpandConstant('{localappdata}\TrilomoStudio'), True, True, True);
  end;
  RemoveDir(App + '\voices');      // only if empty
  RemoveDir(App + '\installer');
  RemoveDir(App);
end;
