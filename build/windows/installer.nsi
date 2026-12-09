!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "nsDialogs.nsh"
!define YWD_UNINSTALL "Software\Microsoft\Windows\CurrentVersion\Uninstall\YouWantDownload"
Var DesktopChoice
Var DesktopOwned
Var DesktopCheckbox

!ifndef APP_VERSION
  !error "APP_VERSION must be provided from wails.json productVersion"
!endif
Name "You Want Download ${APP_VERSION}"
OutFile "..\..\release\You-Want-Download-${APP_VERSION}-x64-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\You Want Download"
InstallDirRegKey HKCU "${YWD_UNINSTALL}" "InstallLocation"
RequestExecutionLevel user
Unicode true
SetCompressor /SOLID lzma
BrandingText "You Want Download · Free and open source"
VIProductVersion "${APP_VERSION}.0"
VIAddVersionKey "ProductName" "You Want Download"
VIAddVersionKey "FileDescription" "You Want Download installer"
VIAddVersionKey "FileVersion" "${APP_VERSION}"
!define MUI_ICON "icon.ico"
!define MUI_UNICON "icon.ico"
!insertmacro MUI_PAGE_DIRECTORY
Page custom DesktopOptionsPage DesktopOptionsLeave
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
Function .onInit
  SetShellVarContext current
  StrCpy $DesktopOwned 0
  StrCpy $DesktopChoice ${BST_UNCHECKED}
  ReadRegDWORD $0 HKCU "${YWD_UNINSTALL}" "DesktopShortcut"
  ${If} $0 == 1
    StrCpy $DesktopOwned 1
    StrCpy $DesktopChoice ${BST_CHECKED}
  ${EndIf}
FunctionEnd

Function DesktopOptionsPage
  !insertmacro MUI_HEADER_TEXT "Installation options" "Choose where Windows can open You Want Download."
  nsDialogs::Create 1018
  Pop $0
  ${If} $0 == error
    Abort
  ${EndIf}
  ${NSD_CreateLabel} 0 0 100% 20u "A Start Menu shortcut is always included."
  Pop $0
  ${NSD_CreateCheckbox} 0 25u 100% 16u "Create a desktop shortcut"
  Pop $DesktopCheckbox
  ${NSD_SetState} $DesktopCheckbox $DesktopChoice
  nsDialogs::Show
FunctionEnd

Function DesktopOptionsLeave
  ${NSD_GetState} $DesktopCheckbox $DesktopChoice
FunctionEnd

Section "Install"
  SetOutPath "$INSTDIR"
  File "..\bin\You-Want-Download.exe"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  ; First-time setup never replaces a same-named shortcut it does not own.
  ${If} $DesktopChoice == ${BST_CHECKED}
    ${If} $DesktopOwned == 1
      Goto WriteDesktopLink
    ${EndIf}
    IfFileExists "$DESKTOP\You Want Download.lnk" SaveDesktopChoice
    WriteDesktopLink:
      ClearErrors
      CreateShortCut "$DESKTOP\You Want Download.lnk" "$INSTDIR\You-Want-Download.exe"
      IfErrors SaveDesktopChoice
      StrCpy $DesktopOwned 1
  ${ElseIf} $DesktopOwned == 1
    ClearErrors
    Delete "$DESKTOP\You Want Download.lnk"
    IfErrors SaveDesktopChoice
    StrCpy $DesktopOwned 0
  ${EndIf}
  SaveDesktopChoice:
    WriteRegDWORD HKCU "${YWD_UNINSTALL}" "DesktopShortcut" $DesktopOwned

  CreateDirectory "$SMPROGRAMS\You Want Download"
  CreateShortCut "$SMPROGRAMS\You Want Download\You Want Download.lnk" "$INSTDIR\You-Want-Download.exe"
  CreateShortCut "$SMPROGRAMS\You Want Download\Uninstall.lnk" "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\YouWantDownload" "DisplayName" "You Want Download"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\YouWantDownload" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\YouWantDownload" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\YouWantDownload" "InstallLocation" "$INSTDIR"
SectionEnd
Section "Uninstall"
  SetShellVarContext current
  ; Only remove the sign-in entry if it belongs to this exact installed copy.
  ReadRegStr $0 HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "KavianPCX.YouWantDownload"
  ${If} $0 == '"$INSTDIR\You-Want-Download.exe" --windows-sign-in'
    DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "KavianPCX.YouWantDownload"
  ${EndIf}
  ReadRegDWORD $0 HKCU "${YWD_UNINSTALL}" "DesktopShortcut"
  ${If} $0 == 1
    Delete "$DESKTOP\You Want Download.lnk"
  ${EndIf}
  Delete "$INSTDIR\You-Want-Download.exe"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\You Want Download\You Want Download.lnk"
  Delete "$SMPROGRAMS\You Want Download\Uninstall.lnk"
  RMDir "$SMPROGRAMS\You Want Download"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\YouWantDownload"
  ; User download files and settings are deliberately preserved.
SectionEnd
