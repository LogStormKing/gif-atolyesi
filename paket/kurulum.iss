; Kurulum programı (Inno Setup 6). derle.py çalıştırır: Surum ve Kaynak dışarıdan gelir.
; Yönetici izni istemez, yalnız bu kullanıcıya kurulur.
[Setup]
AppId={{7C1B7C0E-6B0F-4B52-9C55-0D2E0B6A3F11}
AppName=GIF Atölyesi
AppVersion={#Surum}
AppVerName=GIF Atölyesi {#Surum}
AppPublisher=LogStormKing
AppPublisherURL=https://github.com/LogStormKing/gif-atolyesi
AppSupportURL=https://github.com/LogStormKing/gif-atolyesi/issues
VersionInfoVersion={#Surum}
VersionInfoDescription=GIF Atölyesi kurulumu
DefaultDirName={autopf}\GIF Atolyesi
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
AppMutex=GIFAtolyesi_acik
OutputBaseFilename=GIF_Atolyesi_Kurulum
SetupIconFile=..\web\simge.ico
UninstallDisplayIcon={app}\GIF Atolyesi.exe
UninstallDisplayName=GIF Atölyesi
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
LZMAUseSeparateProcess=yes

[Languages]
Name: "tr"; MessagesFile: "compiler:Languages\Turkish.isl"

[Tasks]
Name: "masaustu"; Description: "Masaüstüne kısayol koy"

[InstallDelete]
; eski sürümden kalan kitaplıklar yenisine karışmasın; kullanıcının dosyaları burada değil
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\lisanslar"

[Files]
Source: "{#Kaynak}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\GIF Atölyesi"; Filename: "{app}\GIF Atolyesi.exe"; Comment: "Videodan Discord pp ve banner GIF"
Name: "{autodesktop}\GIF Atölyesi"; Filename: "{app}\GIF Atolyesi.exe"; Comment: "Videodan Discord pp ve banner GIF"; Tasks: masaustu

[Run]
Filename: "{app}\GIF Atolyesi.exe"; Description: "GIF Atölyesi'ni aç"; Flags: postinstall nowait skipifsilent

[Code]
procedure CurUninstallStepChanged(Adim: TUninstallStep);
var
  Kayit: String;
begin
  Kayit := ExpandConstant('{localappdata}\GIF Atolyesi');
  if (Adim = usPostUninstall) and DirExists(Kayit) then
    if SuppressibleMsgBox('Uygulamanın ayarları ve çalışma kayıtları da silinsin mi?' + #13#10#13#10 +
        'Videoların ve GIF''lerin iki durumda da silinmez, Videolar\GIF Atölyesi klasöründe durur.',
        mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
      DelTree(Kayit, True, True, True);
end;
