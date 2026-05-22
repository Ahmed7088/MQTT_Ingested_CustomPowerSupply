[Setup]
AppName=Keithley Power Supply Control
AppVersion=1.0
DefaultDirName={autopf}\Keithley Power Supply Control
DefaultGroupName=Keithley Power Supply Control
OutputDir=Output
OutputBaseFilename=KeithleyControl_Setup
Compression=lzma
SolidCompression=yes
UninstallDisplayIcon={app}\Keithley Control.exe
PrivilegesRequired=admin

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "quicklaunchicon"; Description: "{cm:CreateQuickLaunchIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked; OnlyBelowVersion: 6.1; Check: not IsAdminInstallMode

[Files]
Source: "..\..\dist\Keithley Control.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "resources\styles.json"; DestDir: "{app}"; Flags: ignoreversion
Source: "dependencies\NIVISA\setup.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall; Check: not IsNIVISAInstalled
Source: "dependencies\libusb\libusb-1.0.dll"; DestDir: "{sys}"; Flags: ignoreversion onlyifdoesntexist; Check: not IsLibUSBInstalled
Source: "dependencies\libusb\libusb-1.0.dll"; DestDir: "{app}"; Flags: ignoreversion; Check: not IsLibUSBInstalled

[Icons]
Name: "{group}\Keithley Power Supply Control"; Filename: "{app}\Keithley Control.exe"
Name: "{group}\{cm:UninstallProgram,Keithley Power Supply Control}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Keithley Power Supply Control"; Filename: "{app}\Keithley Control.exe"; Tasks: desktopicon
Name: "{userappdata}\Microsoft\Internet Explorer\Quick Launch\Keithley Power Supply Control"; Filename: "{app}\Keithley Control.exe"; Tasks: quicklaunchicon

[Run]
Filename: "{tmp}\setup.exe"; Parameters: "/AcceptLicenses=1"; StatusMsg: "Installing NI-VISA Runtime..."; Check: not IsNIVISAInstalled
Filename: "{app}\Keithley Control.exe"; Description: "{cm:LaunchProgram,Keithley Power Supply Control}"; Flags: nowait postinstall skipifsilent

[Code]
function IsNIVISAInstalled: Boolean;
var
  Version: String;
begin
  Result := RegQueryStringValue(HKEY_LOCAL_MACHINE, 'SOFTWARE\National Instruments\NI-VISA\CurrentVersion', '', Version);
end;

function IsLibUSBInstalled: Boolean;
begin
  Result := FileExists(ExpandConstant('{sys}\libusb-1.0.dll'));
end;

[Messages]
WelcomeLabel2=This will install [name] on your computer.%n%nNI-VISA Runtime will be installed if not already present.%n%nKeithley USB drivers must be downloaded separately from the Tektronix website.
