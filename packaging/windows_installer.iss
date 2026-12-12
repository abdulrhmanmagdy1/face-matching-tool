; Inno Setup script for the Windows installer. Built in CI:
;   iscc /DAppVersion=1.1.0 packaging\windows_installer.iss          (basic)
;   iscc /DAppVersion=1.1.0 /DPro packaging\windows_installer.iss    (pro)
; Packs the PyInstaller onedir output (dist\<AppName>) into
; dist\FaceMatchingTool-windows-setup.exe or dist\FaceMatchingTool-Pro-windows-setup.exe.

#ifndef AppVersion
  #define AppVersion "1.1.0"
#endif
; Separate AppIds, so both editions install side by side.
#ifdef Pro
  #define AppName "Face Matching Tool Pro"
  #define AppIdStr "{{9E2A41D7-3C5B-4F8E-A1D6-7B3C5E9F2A18}"
  #define SetupName "FaceMatchingTool-Pro-windows-setup"
#else
  #define AppName "Face Matching Tool"
  #define AppIdStr "{{6B0F3C52-8A1E-4C7B-9D2E-3F5A7C9B1D40}"
  #define SetupName "FaceMatchingTool-windows-setup"
#endif
#define AppExe AppName + ".exe"

[Setup]
AppId={#AppIdStr}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Abdulrhman Magdy
; Per-user by default ({autopf} = %LOCALAPPDATA%\Programs), no admin needed;
; the user can still choose an all-users install in Program Files.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={autopf}\{#AppName}
DisableProgramGroupPage=yes
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
OutputDir=..\dist
OutputBaseFilename={#SetupName}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

; An upgrade must not keep files that the new build no longer ships.
[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\{#AppName}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
