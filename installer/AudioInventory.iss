; Inno Setup script for the Windows installer (https://jrsoftware.org/isinfo.php).
; Don't run this directly: the GitHub Actions workflow (.github/workflows/build.yml) builds the app first and passes the version.

#ifndef AppVersion
  #define AppVersion "1.1.0"
#endif
#ifndef AppBuild
  #define AppBuild "dev"
#endif
#ifndef AppArch
  #define AppArch "x64"
#endif
#define AppName "Audio Inventory"
#define AppExe "AudioInventory.exe"
#define Publisher "Kyle Jensen Sound Design"

[Setup]
; The AppId identifies the app for upgrades and uninstall: never change it
AppId={{B399C365-B031-49C1-938F-BE499DF8DC23}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#Publisher}
AppCopyright=Copyright (c) 2026 {#Publisher}, MIT License
VersionInfoVersion={#AppVersion}
VersionInfoProductTextVersion={#AppVersion} (build {#AppBuild})
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; Asks "all users" (needs administrator, and can add the firewall rule) or "only for me"
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=AudioInventory-Setup-{#AppVersion}-{#AppArch}
SetupIconFile=..\icons\AudioInventory.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
; x64 builds also run on ARM Windows 11 (emulated); arm64 builds run natively on ARM only
#if AppArch == "arm64"
ArchitecturesAllowed=arm64
ArchitecturesInstallIn64BitMode=arm64
#else
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
#endif
MinVersion=10.0
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "firewall"; Description: "Let other computers, phones and tablets use the web server (adds a Windows Firewall rule)"; GroupDescription: "Network:"; Check: IsAdminInstallMode

[InstallDelete]
; an upgrade replaces the program's own files completely (the inventory database lives elsewhere)
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\AudioInventory\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "KyleJensenSoundDesign.AudioInventory"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "KyleJensenSoundDesign.AudioInventory"; Tasks: desktopicon

[Registry]
; "Start Audio Inventory when I log in" (File menu) writes this value; remove it when uninstalling
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "Audio Inventory"; Flags: dontcreatekey uninsdeletevalue

[Run]
; remove any old rules for this program (a cancelled firewall question leaves a "block" rule), then allow it
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=all dir=in program=""{app}\{#AppExe}"""; Flags: runhidden; Tasks: firewall; StatusMsg: "Configuring Windows Firewall..."
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""{#AppName}"" dir=in action=allow program=""{app}\{#AppExe}"" profile=any enable=yes"; Flags: runhidden; Tasks: firewall
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
; an update started from inside the app (/SILENT /RELAUNCH=1) starts the new version when it's done
Filename: "{app}\{#AppExe}"; Flags: nowait runasoriginaluser; Check: ShouldRelaunch

[UninstallRun]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=all dir=in program=""{app}\{#AppExe}"""; Flags: runhidden; RunOnceId: "RemoveFirewallRules"; Check: IsAdminInstallMode

[Code]
function ShouldRelaunch: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:RELAUNCH|0}') = '1');
end;
