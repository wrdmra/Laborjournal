; Windows-Installer (Inno Setup 6), gebaut in .github/workflows/windows.yml: iscc /DVersion=x.y.z tools\installer.iss
#ifndef Version
  #define Version "0.0.0"
#endif

[Setup]
AppId={{B2D0E7A4-61C8-4F0B-9A37-5D8E1C2F7A90}
AppName=Laborjournal
AppVersion={#Version}
AppPublisher=wrdmra
DefaultDirName={autopf}\Laborjournal
DisableProgramGroupPage=yes
; ohne Administratorrechte installierbar (dann in den Benutzerordner)
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=laborjournal-setup
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\laborjournal.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; Sprache nach Windows, ohne Nachfrage
ShowLanguageDialog=no

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
de.Verknuepfung=Verknüpfung auf dem Desktop
en.Verknuepfung=Create a desktop shortcut
de.Starten=Laborjournal starten
en.Starten=Launch Laborjournal

[Tasks]
Name: "desktopicon"; Description: "{cm:Verknuepfung}"

[Files]
Source: "..\dist\laborjournal\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Laborjournal"; Filename: "{app}\laborjournal.exe"
Name: "{autodesktop}\Laborjournal"; Filename: "{app}\laborjournal.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\laborjournal.exe"; Description: "{cm:Starten}"; Flags: nowait postinstall skipifsilent
; Update aus dem Programm heraus: danach von selbst wieder starten
Filename: "{app}\laborjournal.exe"; Flags: nowait runasoriginaluser; Check: WizardSilent
