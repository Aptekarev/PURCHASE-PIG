[Setup]
AppName=PURCHASE PIG
AppVersion=1.4.0.0
VersionInfoVersion=1.4.0.0
DisableProgramGroupPage=yes
DefaultGroupName=PURCHASE PIG
; Installs to the user's AppData folder to avoid Admin/UAC permission errors when writing token.json
DefaultDirName={userappdata}\PurchasePig
OutputDir=.
OutputBaseFilename=PurchasePig_Setup_v1.4
PrivilegesRequired=lowest
Compression=lzma
SolidCompression=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"

[Files]
; Make sure these source files are in the same directory as this .iss script
Source: "PurchasePig.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "credentials.json"; DestDir: "{app}"; Flags: ignoreversion
Source: "UNDO-REDO ICON.png"; DestDir: "{app}"; Flags: ignoreversion
Source: "Cito_White.jpg"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
; Creates the Start Menu shortcut inside the "PURCHASE PIG" folder
Name: "{group}\PURCHASE PIG"; Filename: "{app}\PurchasePig.exe"
; Creates the Desktop shortcut ONLY if the user checks the box
Name: "{userdesktop}\PURCHASE PIG"; Filename: "{app}\PurchasePig.exe"; Tasks: desktopicon

[Code]
var
  FolderPage: TInputDirWizardPage;
  DocsPage: TInputQueryWizardPage;

procedure InitializeWizard;
begin
  // Create the custom wizard page
  FolderPage := CreateInputDirPage(wpSelectDir,
    'Select Local Data Folders', 'Where should Purchase Pig store local files?',
    'Please select the folders for POs, Estimates, Receipts, and Packing Slips.',
    False, '');

  FolderPage.Add('PO Folder:');
  FolderPage.Add('Estimates Folder:');
  FolderPage.Add('Receipts Folder:');
  FolderPage.Add('Packing Slips Folder:');

  // Set default fallback directories (creates a 'Purchase Pig' folder in their Documents)
  FolderPage.Values[0] := ExpandConstant('{userdocs}\Purchase Pig\POs');
  FolderPage.Values[1] := ExpandConstant('{userdocs}\Purchase Pig\Estimates');
  FolderPage.Values[2] := ExpandConstant('{userdocs}\Purchase Pig\Receipts');
  FolderPage.Values[3] := ExpandConstant('{userdocs}\Purchase Pig\Packing Slips');

  // Create the custom wizard page for Google Docs IDs
  DocsPage := CreateInputQueryPage(FolderPage.ID,
    'Google Docs & AI Configuration', 'Configure API and Google Docs identifiers',
    'Please enter the IDs for your Google Sheets and Docs, along with the Gemini API Key.');

  DocsPage.Add('Purchase Log Document ID:', False);
  DocsPage.Add('PO Template ID:', False);
  DocsPage.Add('Receiving Sheet ID:', False);
  DocsPage.Add('Gemini API Key:', False);

  // Set default fallback IDs
  DocsPage.Values[0] := '';
  DocsPage.Values[1] := '';
  DocsPage.Values[2] := '';
  DocsPage.Values[3] := '';
end;

// Helper function to escape Windows backslashes for the JSON file
function EscapeStr(const S: String): String;
var
  I: Integer;
begin
  Result := '';
  for I := 1 to Length(S) do
  begin
    if S[I] = '\' then
      Result := Result + '\\'
    else
      Result := Result + S[I];
  end;
end;

// This runs immediately after the .exe is extracted to the user's computer
procedure CurStepChanged(CurStep: TSetupStep);
var
  JsonContent: String;
begin
  if CurStep = ssPostInstall then
  begin
    // Create the directories if they don't already exist
    ForceDirectories(FolderPage.Values[0]);
    ForceDirectories(FolderPage.Values[1]);
    ForceDirectories(FolderPage.Values[2]);
    ForceDirectories(FolderPage.Values[3]);

    // Build the config.json string using their chosen paths and IDs
    JsonContent := '{' + #13#10 +
      '  "document_id": "' + DocsPage.Values[0] + '",' + #13#10 +
      '  "po_template_id": "' + DocsPage.Values[1] + '",' + #13#10 +
      '  "receiving_sheet_id": "' + DocsPage.Values[2] + '",' + #13#10 +
      '  "tab_name_receiving": "Sheet1",' + #13#10 +
      '  "github_repo": "",' + #13#10 +
      '  "folder_po_save": "' + EscapeStr(FolderPage.Values[0]) + '",' + #13#10 +
      '  "folder_estimates": "' + EscapeStr(FolderPage.Values[1]) + '",' + #13#10 +
      '  "folder_receipts": "' + EscapeStr(FolderPage.Values[2]) + '",' + #13#10 +
      '  "folder_packing": "' + EscapeStr(FolderPage.Values[3]) + '",' + #13#10 +
      '  "file_debug_log": "app_debug.log",' + #13#10 +
      '  "file_icon_undo_redo": "UNDO-REDO ICON.png",' + #13#10 +
      '  "file_logo": "Cito_White.jpg",' + #13#10 +
      '  "font_family": "Arimo",' + #13#10 +
      '  "font_size": 12,' + #13#10 +
      '  "gemini_api_key": "' + DocsPage.Values[3] + '"' + #13#10 +
      '}';

    // Write the JSON file into the installation directory ONLY if it does not already exist
    if not FileExists(ExpandConstant('{app}\config.json')) then
    begin
      SaveStringToFile(ExpandConstant('{app}\config.json'), JsonContent, False);
    end;
  end;
end;