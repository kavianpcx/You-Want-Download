!include "LogicLib.nsh"
!include "WinVer.nsh"
!include "nova-ui.nsh"
!define YWD_UNINSTALL "Software\Microsoft\Windows\CurrentVersion\Uninstall\YouWantDownload"
!define YWD_RUN "Software\Microsoft\Windows\CurrentVersion\Run"
Var DesktopChoice
Var DesktopOwned
Var StageDir
Var NewApp
Var NewUninstaller
Var OldApp
Var OldUninstaller
Var OldDisplayName
Var OldDisplayVersion
Var OldDisplayIcon
Var OldUninstallString
Var OldInstallLocation
Var HadUninstallKey

!ifndef APP_VERSION
  !error "APP_VERSION must be provided from wails.json productVersion"
!endif
; /S, /D, and silent exit codes remain executable contracts for the internal updater.
Name "You Want Download"
Caption "You Want Download Setup"
UninstallCaption "You Want Download Uninstall"
OutFile "..\..\release\You-Want-Download-${APP_VERSION}-x64-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\You Want Download"
InstallDirRegKey HKCU "${YWD_UNINSTALL}" "InstallLocation"
RequestExecutionLevel user
Unicode true
ManifestDPIAware true
SetCompressor /SOLID lzma
AutoCloseWindow true
ShowInstDetails hide
ShowUninstDetails hide
BrandingText " "
SetFont "Segoe UI" 9
InstallColors /windows
Icon "yd-installer.ico"
UninstallIcon "yd-uninstaller.ico"
VIProductVersion "${APP_VERSION}.0"
VIFileVersion "${APP_VERSION}.0"
VIAddVersionKey "LegalCopyright" "Copyright (c) You Want Download contributors"
VIAddVersionKey "ProductName" "You Want Download"
VIAddVersionKey "FileDescription" "You Want Download Setup and Uninstall"
VIAddVersionKey "ProductVersion" "${APP_VERSION}"
VIAddVersionKey "FileVersion" "${APP_VERSION}"

PageEx custom
  PageCallbacks NovaWelcome NovaWelcomeLeave
  Caption " "
PageExEnd
PageEx instfiles
  PageCallbacks "" NovaProgress ""
  Caption " "
PageExEnd
PageEx custom
  PageCallbacks NovaOutcome NovaFinish
  Caption " "
PageExEnd
PageEx un.custom
  PageCallbacks un.NovaConfirm
  Caption " "
PageExEnd
PageEx un.instfiles
  PageCallbacks "" un.NovaProgress ""
  Caption " "
PageExEnd
PageEx un.custom
  PageCallbacks un.NovaOutcome
  Caption " "
PageExEnd
LoadLanguageFile "${NSISDIR}\Contrib\Language files\English.nlf"
LangString ^NextBtn ${LANG_ENGLISH} "&Install"
LangString ^UninstallBtn ${LANG_ENGLISH} "&Uninstall"
LangString ^CloseBtn ${LANG_ENGLISH} "&Finish"

!insertmacro NovaLayoutFunctions ""
!insertmacro NovaLayoutFunctions "un."

Function .onInit
  SetShellVarContext current
  StrCpy $DesktopOwned 0
  StrCpy $DesktopChoice ${BST_UNCHECKED}
  StrCpy $NovaLaunchChoice ${BST_UNCHECKED}
  StrCpy $NovaFailure ""
  ReadRegDWORD $0 HKCU "${YWD_UNINSTALL}" "DesktopShortcut"
  ${If} $0 == 1
    StrCpy $DesktopOwned 1
    StrCpy $DesktopChoice ${BST_CHECKED}
  ${EndIf}
FunctionEnd

Function .onGUIInit
  Call NovaInit
FunctionEnd

Function un.onInit
  SetShellVarContext current
  StrCpy $NovaFailure ""
  ReadRegStr $NovaUninstallVersion HKCU "${YWD_UNINSTALL}" "DisplayVersion"
  ${IfThen} $NovaUninstallVersion == "" ${|} StrCpy $NovaUninstallVersion "${APP_VERSION}" ${|}
FunctionEnd

Function un.onGUIInit
  Call un.NovaInit
FunctionEnd

Function NovaBrowse
  Pop $0
  ${NSD_GetText} $NovaPath $0
  nsDialogs::SelectFolderDialog "Choose the installation folder" "$0"
  Pop $NovaFolderResult
  ${If} $NovaFolderResult != error
    ${NSD_SetText} $NovaPath "$NovaFolderResult"
  ${EndIf}
FunctionEnd

; Silent and interactive use the same path and compatibility validation.
Function NovaValidatePath
  StrCpy $NovaFailure ""
  ${IfNot} ${AtLeastWin10}
    StrCpy $NovaFailure "You Want Download requires Windows 10 or later."
    Return
  ${EndIf}
  ${If} $INSTDIR == ""
    StrCpy $NovaFailure "Choose an installation folder."
    Return
  ${EndIf}
  StrCpy $0 $INSTDIR 3
  StrCpy $1 $0 2 1
  StrCpy $2 $0 2
  ${If} $1 != ":\"
  ${AndIf} $2 != "\\"
    StrCpy $NovaFailure "Enter a full folder path, such as C:\Apps\You Want Download."
    Return
  ${EndIf}
  ; NSIS GetFullPathName requires the final name to exist. The target of a
  ; fresh install does not yet exist; use the wide Win32 lexical API instead.
  System::Call 'kernel32::GetFullPathNameW(w "$INSTDIR", i ${NSIS_MAX_STRLEN}, w .r3, p 0) i .r4'
  ${If} $4 <= 0
  ${OrIf} $4 >= ${NSIS_MAX_STRLEN}
    StrCpy $NovaFailure "Choose a valid installation folder."
    Return
  ${EndIf}
  StrCpy $INSTDIR $3
  ${GetRoot} "$INSTDIR" $0
  ${GetParent} "$INSTDIR" $1
  ${If} $INSTDIR == ""
  ${OrIf} $0 == ""
  ${OrIf} $INSTDIR == $0
  ${OrIf} $1 == ""
    StrCpy $NovaFailure "Choose a folder other than the drive root."
  ${EndIf}
FunctionEnd

Function NovaWelcome
  Call NovaPage
  Call NovaLogo
  !insertmacro NovaText 19% 10% 76% 7% "Version ${APP_VERSION}" ${NOVA_BLUE} $NovaLabelFont
  !insertmacro NovaText 19% 17% 76% 13% "Install You Want Download" ${NOVA_FG} $NovaHeadingFont
  !insertmacro NovaText 19% 30% 76% 8% "Choose where to install your download manager." ${NOVA_DIM} $NovaBodyFont
  !insertmacro NovaSurfaceText 8% 46% 38% 7% "Installation location" ${NOVA_FG} $NovaLabelFont
  ${NSD_CreateText} 8% 54% 66% 9% "$INSTDIR"
  Pop $NovaPath
  !insertmacro NovaColorField $NovaPath
  ${NSD_CreateButton} 76% 54% 16% 9% "&Browse..."
  Pop $0
  !insertmacro NovaButton $0 0
  ${NSD_OnClick} $0 NovaBrowse
  !insertmacro NovaSurfaceText 8% 65% 84% 7% "" ${NOVA_DIM} $NovaBodyFont
  StrCpy $NovaDisk $R0
  ${NSD_CreateCheckbox} 8% 74% 84% 8% "Create a &desktop shortcut"
  Pop $NovaDesktop
  !insertmacro NovaCheckbox $NovaDesktop
  ${NSD_SetState} $NovaDesktop $DesktopChoice
  ; Launch is offered once, on successful completion, not before installation.
  !insertmacro NovaText 5% 88% 90% 9% "Start Menu shortcut included. Downloads, history, queues and settings are kept." ${NOVA_DIM} $NovaBodyFont
  ${NSD_OnChange} $NovaPath NovaPathChanged
  Call NovaDiskSpace
  !insertmacro NovaSurface 5% 43% 90% 41% ${NOVA_CARD} 22
  GetDlgItem $0 $HWNDPARENT 1
  ${NSD_SetText} $0 "&Install"
  nsDialogs::Show
  ${NSD_FreeBitmap} $NovaBitmap
FunctionEnd

Function NovaWelcomeLeave
  ${NSD_GetText} $NovaPath $INSTDIR
  ${NSD_GetState} $NovaDesktop $DesktopChoice
  Call NovaValidatePath
  ${If} $NovaFailure != ""
    MessageBox MB_OK|MB_ICONEXCLAMATION "$NovaFailure"
    Abort
  ${EndIf}
FunctionEnd

Function NovaOpenFolder
  Pop $0
  ExecShell "open" "$INSTDIR"
FunctionEnd

!macro NovaCopyPathFunction Prefix
Function ${Prefix}NovaCopyPath
  Pop $0
  System::Call '$PLUGINSDIR\nova-controls.dll::NovaCopyText(p $HWNDPARENT, w "$INSTDIR")i.r1'
  ${If} $1 == 0
    ; Clipboard is locked. Expose and select the full original value for a
    ; retry with Ctrl+C; never report successful copy on failure.
    ${NSD_SetText} $NovaPath "$INSTDIR"
    SendMessage $NovaPath ${EM_SETSEL} 0 -1
    System::Call 'user32::SetFocus(p $NovaPath)p'
  ${EndIf}
FunctionEnd
!macroend
!insertmacro NovaCopyPathFunction ""
!insertmacro NovaCopyPathFunction "un."

!macro NovaOutcomePage Prefix SuccessTitle SuccessDescription FailureTitle
Function ${Prefix}NovaOutcome
  Call ${Prefix}NovaPage
  GetDlgItem $0 $HWNDPARENT 2
  ShowWindow $0 ${SW_HIDE}
  GetDlgItem $0 $HWNDPARENT 1
  !insertmacro NovaButton $0 1
  ${If} $NovaFailure == ""
    ${NSD_SetText} $0 "&Finish"
    !insertmacro NovaOutcomeMark 6
    !insertmacro NovaText 18% 10% 77% 11% "${SuccessTitle}" ${NOVA_FG} $NovaHeadingFont
    !insertmacro NovaText 18% 22% 77% 9% "${SuccessDescription}" ${NOVA_DIM} $NovaBodyFont
    !if "${Prefix}" == ""
      !insertmacro NovaSurfaceText 8% 43% 53% 7% "Installation location" ${NOVA_FG} $NovaLabelFont
      !insertmacro NovaSurfaceText 68% 43% 24% 7% "Version ${APP_VERSION}" ${NOVA_DIM} $NovaBodyFont
      ; One native read-only line, measured middle elision, exact explicit copy.
      ; Native single-line EDIT aligns ink to top. Center the read-only line
      ; within the taller Copy path hit area instead of faking vertical alignment
      ; with multiline/owner-drawn controls (which break selection and UIA).
      ${NSD_CreateText} 8% 54% 67% 6% "$INSTDIR"
      Pop $NovaPath
      !insertmacro NovaColorField $NovaPath
      SendMessage $NovaPath ${EM_SETREADONLY} 1 0
      System::Call '$PLUGINSDIR\nova-controls.dll::NovaDisplayPath(p $NovaPath, w "$INSTDIR")i'
      ${NSD_CreateButton} 77% 52% 15% 10% "&Copy path"
      Pop $R0
      !insertmacro NovaButton $R0 0
      ${NSD_OnClick} $R0 NovaCopyPath
      ${NSD_CreateCheckbox} 6% 74% 53% 10% "&Launch You Want Download"
      Pop $NovaLaunch
      !insertmacro NovaCheckbox $NovaLaunch
      ${NSD_SetState} $NovaLaunch $NovaLaunchChoice
      ${NSD_CreateButton} 64% 74% 31% 10% "&Open Install Folder"
      Pop $R0
      !insertmacro NovaButton $R0 0
      ${NSD_OnClick} $R0 NovaOpenFolder
      !insertmacro NovaSurface 5% 39% 90% 30% ${NOVA_CARD} 22
    !else
      !insertmacro NovaSurfaceText 8% 44% 84% 7% "Preserved on this computer" ${NOVA_FG} $NovaLabelFont
      !insertmacro NovaSurfaceText 8% 53% 84% 7% "Downloads, history, queues, settings and partial/temporary data." ${NOVA_DIM} $NovaBodyFont
      !insertmacro NovaSurfaceText 8% 62% 84% 7% "Optional external media tools are untouched." ${NOVA_DIM} $NovaBodyFont
      !insertmacro NovaSurface 5% 40% 90% 33% ${NOVA_CARD} 22
    !endif
  ${Else}
    ${NSD_SetText} $0 "&Close"
    !insertmacro NovaOutcomeMark 7
    !insertmacro NovaText 18% 10% 77% 11% "${FailureTitle}" ${NOVA_FG} $NovaHeadingFont
    ; Readable distinct summary and recovery instruction. Longer actual
    ; errors (including rollback backup paths) remain available in the
    ; scrollable diagnostics, never in an overflowing static label.
    StrLen $R1 $NovaFailure
    StrCpy $R2 $NovaFailure
    ${If} $R1 > 130
      StrCpy $R2 $NovaFailure 118
      StrCpy $R2 "$R2... (see details)"
    ${EndIf}
    !insertmacro NovaSurfaceText 8% 36% 84% 12% "$R2" ${NOVA_FG} $NovaBodyFont
    !if "${Prefix}" == ""
      ${If} $NovaFailure == "This folder contains application files not owned by this installation."
        !insertmacro NovaSurfaceText 8% 48% 84% 10% "Close Setup and restart it to choose another folder." ${NOVA_DIM} $NovaBodyFont
      ${Else}
        !insertmacro NovaSurfaceText 8% 48% 84% 10% "Close Setup, resolve the issue, then run Setup again." ${NOVA_DIM} $NovaBodyFont
      ${EndIf}
    !else
      !insertmacro NovaSurfaceText 8% 48% 84% 10% "Close this window before trying another removal." ${NOVA_DIM} $NovaBodyFont
    !endif
    ${NSD_CreateButton} 8% 59% 34% 9% "Show technical details"
    Pop $R0
    !insertmacro NovaButton $R0 0
    ${NSD_OnClick} $R0 ${Prefix}NovaToggleError
    ${NSD_CreateButton} 45% 59% 29% 9% "Copy diagnostic details"
    Pop $NovaCopyDetails
    !insertmacro NovaButton $NovaCopyDetails 0
    ${NSD_OnClick} $NovaCopyDetails ${Prefix}NovaCopyError
    ShowWindow $NovaCopyDetails ${SW_HIDE}
    ; Read-only, selectable native edit: the actual failure, not a generic
    ; placeholder. Ctrl+A/Ctrl+C work without changing the user clipboard
    ; unless they explicitly copy.
    nsDialogs::CreateControl "EDIT" 0x50210844 ${WS_EX_CLIENTEDGE} 8% 71% 84% 21% "$NovaFailure$\r$\nPackage ${APP_VERSION}$\r$\nInstallation folder: $INSTDIR"
    Pop $NovaErrorDetails
    !insertmacro NovaColorField $NovaErrorDetails
    SendMessage $NovaErrorDetails ${EM_SETREADONLY} 1 0
    StrCpy $NovaErrorExpanded 0
    ShowWindow $NovaErrorDetails ${SW_HIDE}
    ; Give the hidden diagnostic disclosure a compact card; reserve the
    ; full child viewport but paint the longer card only when details are open.
    StrCpy $NovaErrorCard 0
    !insertmacro NovaSurface 5% 32% 90% 40% ${NOVA_CARD} 22
    ${If} $NovaContrast == 0
      StrCpy $NovaErrorCard $R0
    ${EndIf}
  ${EndIf}
  GetDlgItem $0 $HWNDPARENT 1
  ShowWindow $0 ${SW_SHOW}
  nsDialogs::Show
FunctionEnd

Function ${Prefix}NovaToggleError
  Pop $0
  ${If} $NovaErrorExpanded == 0
    ShowWindow $NovaErrorDetails ${SW_SHOW}
    ShowWindow $NovaCopyDetails ${SW_SHOW}
    ${NSD_SetText} $0 "Hide technical details"
    StrCpy $NovaErrorExpanded 1
  ${Else}
    ShowWindow $NovaErrorDetails ${SW_HIDE}
    ShowWindow $NovaCopyDetails ${SW_HIDE}
    ${NSD_SetText} $0 "Show technical details"
    StrCpy $NovaErrorExpanded 0
  ${EndIf}
  ${If} $NovaErrorCard != 0
    ; Resize only the card's hidden geometry marker. Keep the actual controls
    ; and window stationary, and repaint both old and new card bounds.
    IntOp $R2 $NovaWidth * 90
    IntOp $R2 $R2 / 100
    ${If} $NovaErrorExpanded == 1
      IntOp $R3 $NovaBodyHeight * 63
    ${Else}
      IntOp $R3 $NovaBodyHeight * 40
    ${EndIf}
    IntOp $R3 $R3 / 100
    System::Call 'user32::SetWindowPos(p $NovaErrorCard,p 0,i 0,i 0,i $R2,i $R3,i 0x16)'
    System::Call 'user32::RedrawWindow(p $NovaDlg,p 0,p 0,i 0x185)'
  ${EndIf}
FunctionEnd

Function ${Prefix}NovaCopyError
  Pop $0
  ; An explicit user action selects and copies the real read-only text.
  SendMessage $NovaErrorDetails ${EM_SETSEL} 0 -1
  SendMessage $NovaErrorDetails ${WM_COPY} 0 0
FunctionEnd
!macroend

!insertmacro NovaOutcomePage "" "Installation completed" "You Want Download is ready to use on this Windows account." "Installation failed"
!insertmacro NovaOutcomePage "un." "Uninstallation completed" "The application and its shortcuts were removed." "Uninstallation failed"

Function NovaFinish
  ${If} $NovaFailure == ""
    ${NSD_GetState} $NovaLaunch $NovaLaunchChoice
    ${If} $NovaLaunchChoice == ${BST_CHECKED}
      ExecShell "open" "$INSTDIR\You-Want-Download.exe"
    ${EndIf}
  ${EndIf}
FunctionEnd

Function un.NovaConfirm
  Call un.NovaPage
  Call un.NovaLogo
  !insertmacro NovaText 19% 9% 76% 7% "REMOVE APPLICATION" ${NOVA_BLUE} $NovaBodyFont
  !insertmacro NovaText 19% 18% 76% 14% "Uninstall You Want Download" ${NOVA_FG} $NovaHeadingFont
  !insertmacro NovaSurfaceText 8% 47% 84% 7% "Installation location  /  Version $NovaUninstallVersion" ${NOVA_FG} $NovaLabelFont
  ${NSD_CreateText} 8% 57% 67% 6% "$INSTDIR"
  Pop $NovaPath
  !insertmacro NovaColorField $NovaPath
  SendMessage $NovaPath ${EM_SETREADONLY} 1 0
  System::Call '$PLUGINSDIR\nova-controls.dll::NovaDisplayPath(p $NovaPath, w "$INSTDIR")i'
  ${NSD_CreateButton} 77% 55% 15% 10% "&Copy path"
  Pop $R0
  !insertmacro NovaButton $R0 0
  ${NSD_OnClick} $R0 un.NovaCopyPath
  !insertmacro NovaSurfaceText 8% 69% 84% 7% "Remove: installed app, shortcuts and owned browser registration." ${NOVA_DIM} $NovaBodyFont
  !insertmacro NovaSurfaceText 8% 77% 84% 7% "Keep: downloads, history, queues, settings and partial/temporary data." ${NOVA_DIM} $NovaBodyFont
  !insertmacro NovaSurfaceText 8% 85% 84% 7% "Optional external media tools are untouched." ${NOVA_DIM} $NovaBodyFont
  !insertmacro NovaSurface 5% 43% 90% 50% ${NOVA_CARD} 22
  GetDlgItem $0 $HWNDPARENT 1
  ${NSD_SetText} $0 "&Uninstall"
  !insertmacro NovaButton $0 2
  nsDialogs::Show
  ${NSD_FreeBitmap} $NovaBitmap
FunctionEnd

; NSIS can store an 8.3 path while a different entry point resolves the
; same directory to its long path. Do not equate failed path expansions.
!macro NovaJumpIfRegisteredDirectoryMatches TARGET
  ${If} $OldInstallLocation == $INSTDIR
    Goto ${TARGET}
  ${EndIf}
  ${If} $OldInstallLocation != ""
    System::Call 'kernel32::GetLongPathNameW(w "$OldInstallLocation", w .r3, i ${NSIS_MAX_STRLEN}) i .r4'
    System::Call 'kernel32::GetLongPathNameW(w "$INSTDIR", w .r5, i ${NSIS_MAX_STRLEN}) i .r6'
    ${If} $4 > 0
    ${AndIf} $4 < ${NSIS_MAX_STRLEN}
    ${AndIf} $6 > 0
    ${AndIf} $6 < ${NSIS_MAX_STRLEN}
    ${AndIf} $3 == $5
      Goto ${TARGET}
    ${EndIf}
  ${EndIf}
!macroend

; Keep the section before functions that reference its compiler-generated ID.
Section "Install" YWD_INSTALL_SECTION
  Call NovaValidatePath
  ${If} $NovaFailure != ""
    Goto Failed
  ${EndIf}
  ; Do not replace an executable or uninstaller that belongs to a different
  ; install (or an unrelated program copied into a custom directory).
  ReadRegStr $OldInstallLocation HKCU "${YWD_UNINSTALL}" "InstallLocation"
  !insertmacro NovaJumpIfRegisteredDirectoryMatches InstallOwnerAccepted
  IfFileExists "$INSTDIR\You-Want-Download.exe" DirectoryAlreadyOwned
  IfFileExists "$INSTDIR\Uninstall.exe" DirectoryAlreadyOwned
  InstallOwnerAccepted:
  DetailPrint "Preparing the selected installation folder..."
  SetDetailsPrint listonly
  ClearErrors
  CreateDirectory "$INSTDIR"
  ${If} ${Errors}
    StrCpy $NovaFailure "Setup could not create the installation folder."
    Goto Failed
  ${EndIf}
  SectionGetSize ${YWD_INSTALL_SECTION} $0
  IntOp $0 $0 + 1024
  System::Int64Op $0 * 1024
  Pop $0
  System::Call 'kernel32::GetDiskFreeSpaceExW(w "$INSTDIR",*l .r1,p 0,p 0)i.r2'
  ${If} $2 == 0
    StrCpy $NovaFailure "Setup could not check free space on the selected drive."
    Goto Failed
  ${EndIf}
  System::Int64Op $1 < $0
  Pop $0
  ${If} $0 == 1
    StrCpy $NovaFailure "There is not enough space on the selected drive."
    Goto Failed
  ${EndIf}
  ; Stage on the destination volume. Keep the prior app and uninstaller available
  ; for rollback until both replacement operations and required registration succeed.
  ClearErrors
  GetTempFileName $StageDir "$INSTDIR"
  ${If} ${Errors}
    StrCpy $NovaFailure "Setup cannot write to the selected folder."
    Goto Failed
  ${EndIf}
  ClearErrors
  Delete "$StageDir"
  CreateDirectory "$StageDir"
  ${If} ${Errors}
    StrCpy $NovaFailure "Setup could not create a staging folder."
    Goto Failed
  ${EndIf}
  SetOutPath "$StageDir"
  SetDetailsPrint both
  DetailPrint "Installing application files..."
  ; Keep the native extraction filenames in Show details. The visible
  ; status describes the real phase; NSIS still owns the live progress.
  SetDetailsPrint listonly
  ClearErrors
  File "..\bin\You-Want-Download.exe"
  ${If} ${Errors}
    StrCpy $NovaFailure "Setup could not extract the application. Check the drive and available space."
    Goto Rollback
  ${EndIf}
  ClearErrors
  WriteUninstaller "$StageDir\Uninstall.exe"
  ${If} ${Errors}
    StrCpy $NovaFailure "Setup could not create the uninstaller."
    Goto Rollback
  ${EndIf}
  SetOutPath "$INSTDIR"
  IfFileExists "$INSTDIR\You-Want-Download.exe" 0 FreshApp
  ; Atomic same-volume replacement keeps the old executable live until the new
  ; one is ready. Protect the old file even on unusual ReplaceFile failure modes.
  System::Call 'kernel32::ReplaceFileW(w "$INSTDIR\You-Want-Download.exe",w "$StageDir\You-Want-Download.exe",w "$StageDir\previous-app.exe",i 0,p 0,p 0)i.r0'
  IfFileExists "$StageDir\previous-app.exe" 0 +2
    StrCpy $OldApp 1
  ${If} $0 == 0
    StrCpy $NovaFailure "Setup could not replace the application. Close You Want Download and try again."
    Goto Rollback
  ${EndIf}
  StrCpy $NewApp 1
  Goto InstallPlaceUninstaller
  FreshApp:
  ClearErrors
  Rename "$StageDir\You-Want-Download.exe" "$INSTDIR\You-Want-Download.exe"
  ${If} ${Errors}
    StrCpy $NovaFailure "Setup could not put the application in the selected folder."
    Goto Rollback
  ${EndIf}
  StrCpy $NewApp 1

  InstallPlaceUninstaller:
  IfFileExists "$INSTDIR\Uninstall.exe" 0 FreshUninstaller
  System::Call 'kernel32::ReplaceFileW(w "$INSTDIR\Uninstall.exe",w "$StageDir\Uninstall.exe",w "$StageDir\previous-uninstaller.exe",i 0,p 0,p 0)i.r0'
  IfFileExists "$StageDir\previous-uninstaller.exe" 0 +2
    StrCpy $OldUninstaller 1
  ${If} $0 == 0
    StrCpy $NovaFailure "Setup could not replace the uninstaller. Close Uninstall and try again."
    Goto Rollback
  ${EndIf}
  StrCpy $NewUninstaller 1
  Goto RegisterInstall
  FreshUninstaller:
  ClearErrors
  Rename "$StageDir\Uninstall.exe" "$INSTDIR\Uninstall.exe"
  ${If} ${Errors}
    StrCpy $NovaFailure "Setup could not put the uninstaller in the selected folder."
    Goto Rollback
  ${EndIf}
  StrCpy $NewUninstaller 1

  RegisterInstall:

  SetDetailsPrint both
  DetailPrint "Registering the installation and creating shortcuts..."
  SetDetailsPrint listonly
  ReadRegStr $OldDisplayName HKCU "${YWD_UNINSTALL}" "DisplayName"
  ReadRegStr $OldDisplayVersion HKCU "${YWD_UNINSTALL}" "DisplayVersion"
  ReadRegStr $OldDisplayIcon HKCU "${YWD_UNINSTALL}" "DisplayIcon"
  ReadRegStr $OldUninstallString HKCU "${YWD_UNINSTALL}" "UninstallString"
  ReadRegStr $OldInstallLocation HKCU "${YWD_UNINSTALL}" "InstallLocation"
  ${IfThen} $OldInstallLocation != "" ${|} StrCpy $HadUninstallKey 1 ${|}
  ClearErrors
  WriteRegStr HKCU "${YWD_UNINSTALL}" "DisplayName" "You Want Download"
  IfErrors InstallRegistryFailed
  WriteRegStr HKCU "${YWD_UNINSTALL}" "DisplayVersion" "${APP_VERSION}"
  IfErrors InstallRegistryFailed
  WriteRegStr HKCU "${YWD_UNINSTALL}" "DisplayIcon" "$INSTDIR\You-Want-Download.exe,0"
  IfErrors InstallRegistryFailed
  WriteRegStr HKCU "${YWD_UNINSTALL}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  IfErrors InstallRegistryFailed
  WriteRegStr HKCU "${YWD_UNINSTALL}" "InstallLocation" "$INSTDIR"
  IfErrors InstallRegistryFailed

  ; Optional shortcuts do not affect validity of the installed app and its uninstall entry.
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
  SetDetailsPrint both
  DetailPrint "Finishing installation..."
  SetDetailsPrint listonly
  Delete "$StageDir\previous-app.exe"
  Delete "$StageDir\previous-uninstaller.exe"
  RMDir "$StageDir"
  Goto InstallDone

  InstallRegistryFailed:
    ${If} $HadUninstallKey == 1
      WriteRegStr HKCU "${YWD_UNINSTALL}" "DisplayName" "$OldDisplayName"
      WriteRegStr HKCU "${YWD_UNINSTALL}" "DisplayVersion" "$OldDisplayVersion"
      WriteRegStr HKCU "${YWD_UNINSTALL}" "DisplayIcon" "$OldDisplayIcon"
      WriteRegStr HKCU "${YWD_UNINSTALL}" "UninstallString" "$OldUninstallString"
      WriteRegStr HKCU "${YWD_UNINSTALL}" "InstallLocation" "$OldInstallLocation"
    ${Else}
      DeleteRegKey HKCU "${YWD_UNINSTALL}"
    ${EndIf}
    StrCpy $NovaFailure "Setup could not register the installation with Windows."
  Rollback:
    SetOutPath "$INSTDIR"
    ClearErrors
    ${IfThen} $NewApp == 1 ${|} Delete "$INSTDIR\You-Want-Download.exe" ${|}
    ${IfThen} $NewUninstaller == 1 ${|} Delete "$INSTDIR\Uninstall.exe" ${|}
    ${IfThen} $OldApp == 1 ${|} Rename "$StageDir\previous-app.exe" "$INSTDIR\You-Want-Download.exe" ${|}
    ${IfThen} $OldUninstaller == 1 ${|} Rename "$StageDir\previous-uninstaller.exe" "$INSTDIR\Uninstall.exe" ${|}
    ${If} ${Errors}
      StrCpy $NovaFailure "$NovaFailure Previous files could not be restored; any backups remain in $StageDir."
    ${EndIf}
    Delete "$StageDir\You-Want-Download.exe"
    Delete "$StageDir\Uninstall.exe"
    RMDir "$StageDir"
    Goto Failed
  DirectoryAlreadyOwned:
    StrCpy $NovaFailure "This folder contains application files not owned by this installation."
  Failed:
    SetDetailsPrint both
    DetailPrint "$NovaFailure"
    SetErrorLevel 1
    ${IfThen} ${Silent} ${|} Abort ${|}
  InstallDone:
    SetDetailsPrint both
SectionEnd

Function NovaDiskSpace
  ; GetDiskFreeSpaceEx on the closest existing parent (includes per-user quotas).
  ; Return the real values on the same volume before any writes.
  ${NSD_GetText} $NovaPath $0
  StrCpy $1 0
  ${Do}
    ${IfThen} $0 == "" ${|} ${ExitDo} ${|}
    System::Call 'kernel32::GetDiskFreeSpaceExW(w r0,*l .r2,p 0,p 0)i.r1'
    ${IfThen} $1 != 0 ${|} ${ExitDo} ${|}
    ${GetParent} "$0" $3
    ${IfThen} $3 == $0 ${|} ${ExitDo} ${|}
    StrCpy $0 $3
  ${Loop}
  SectionGetSize ${YWD_INSTALL_SECTION} $3
  IntOp $3 $3 + 1024
  IntOp $3 $3 + 1023
  IntOp $3 $3 / 1024
  ${If} $1 == 0
    ${NSD_SetText} $NovaDisk "Required: $3 MiB (estimate)   |   Available: Could not check this path."
  ${Else}
    System::Int64Op $2 / 1048576
    Pop $2
    ${NSD_SetText} $NovaDisk "Required: $3 MiB (estimate)   |   Available: $2 MiB"
  ${EndIf}
FunctionEnd

Function NovaPathChanged
  Pop $0
  Call NovaDiskSpace
FunctionEnd

!macro NovaRemoveNativeHost key
  ReadRegStr $0 HKCU "${key}\NativeMessagingHosts\com.you_want_download.browser" ""
  ${If} $0 == "$APPDATA\YouWantDownload\browser-setup\com.you_want_download.browser.json"
    ; Remove only our value. Preserve any extra metadata/subkeys.
    DeleteRegValue HKCU "${key}\NativeMessagingHosts\com.you_want_download.browser" ""
    DeleteRegKey /ifempty HKCU "${key}\NativeMessagingHosts\com.you_want_download.browser"
  ${EndIf}
!macroend

!macro NovaRemoveNativeHostView
  !insertmacro NovaRemoveNativeHost "Software\Google\Chrome"
  !insertmacro NovaRemoveNativeHost "Software\Microsoft\Edge"
  !insertmacro NovaRemoveNativeHost "Software\BraveSoftware\Brave-Browser"
  !insertmacro NovaRemoveNativeHost "Software\Vivaldi"
  !insertmacro NovaRemoveNativeHost "Software\Chromium"
!macroend

Function un.NovaRemoveOwnedBrowserRegistry
  ; x64 portable/installed applications and historically 32-bit host clients
  ; may have written either registry view. Only our per-user value is touched.
  SetRegView 64
  !insertmacro NovaRemoveNativeHostView
  SetRegView 32
  !insertmacro NovaRemoveNativeHostView
FunctionEnd

Section "Uninstall"
  ; NSIS defaults the uninstaller's instfiles page to manual advancement,
  ; even when AutoCloseWindow is true for Setup. Advance into the custom
  ; result page, which remains visible until the user chooses Finish or Close.
  SetAutoClose true
  SetShellVarContext current
  ; An old copy must not unregister or remove shortcuts owned by a newer installation.
  ReadRegStr $OldInstallLocation HKCU "${YWD_UNINSTALL}" "InstallLocation"
  !insertmacro NovaJumpIfRegisteredDirectoryMatches UninstallOwnerAccepted
  ${If} $OldInstallLocation != ""
    StrCpy $NovaFailure "Another installation is registered. Remove it through Windows Installed Apps."
    Goto UninstallFailed
  ${EndIf}
  UninstallOwnerAccepted:
  DetailPrint "Removing the installed application..."
  SetDetailsPrint listonly
  ClearErrors
  IfFileExists "$INSTDIR\You-Want-Download.exe" 0 UninstallRemoveSelf
  Delete "$INSTDIR\You-Want-Download.exe"
  ${If} ${Errors}
    StrCpy $NovaFailure "Close You Want Download and run Uninstall again."
    Goto UninstallFailed
  ${EndIf}
  UninstallRemoveSelf:
  ClearErrors
  Delete "$INSTDIR\Uninstall.exe"
  ${If} ${Errors}
    StrCpy $NovaFailure "Windows could not remove all installation files."
    Goto UninstallFailed
  ${EndIf}
  SetDetailsPrint both
  DetailPrint "Removing application shortcuts..."
  SetDetailsPrint listonly
  ; Only remove the sign-in entry if it belongs to this exact installed copy.
  ReadRegStr $0 HKCU "${YWD_RUN}" "KavianPCX.YouWantDownload"
  ${If} $0 == '"$INSTDIR\You-Want-Download.exe" --windows-sign-in'
    DeleteRegValue HKCU "${YWD_RUN}" "KavianPCX.YouWantDownload"
  ${EndIf}
  ReadRegDWORD $0 HKCU "${YWD_UNINSTALL}" "DesktopShortcut"
  ${If} $0 == 1
    Delete "$DESKTOP\You Want Download.lnk"
  ${EndIf}
  Delete "$SMPROGRAMS\You Want Download\You Want Download.lnk"
  Delete "$SMPROGRAMS\You Want Download\Uninstall.lnk"
  RMDir "$SMPROGRAMS\You Want Download"
  ReadRegStr $OldInstallLocation HKCU "${YWD_UNINSTALL}" "InstallLocation"
  !insertmacro NovaJumpIfRegisteredDirectoryMatches UninstallOwnedRegistration
  Goto UninstallFinish
  UninstallOwnedRegistration:
  Call un.NovaRemoveOwnedBrowserRegistry
  DeleteRegKey HKCU "${YWD_UNINSTALL}"
  ; User download files, settings, resumable downloads and browser preferences are preserved.
  Goto UninstallFinish
  UninstallFailed:
    SetDetailsPrint both
    DetailPrint "$NovaFailure"
    SetErrorLevel 1
    ${IfThen} ${Silent} ${|} Abort ${|}
  Goto UninstallDone
  UninstallFinish:
  ; Resolve registered aliases while the directory still exists. Do not remove
  ; the directory first: that would make GetLongPathNameW fail after deletion.
  RMDir "$INSTDIR"
  UninstallDone:
    SetDetailsPrint both
SectionEnd
