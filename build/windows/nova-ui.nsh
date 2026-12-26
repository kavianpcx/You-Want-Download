; Native nsDialogs UI. Shared installer/uninstaller geometry and accessible Win32 controls.
; The installer process stays per-user; NSIS does not run these pages or callbacks in /S mode.
!include "nsDialogs.nsh"
!include "FileFunc.nsh"
!include "WinMessages.nsh"

!define NOVA_BG 101722
!define NOVA_CARD 182231
!define NOVA_FIELD 111B28
!define NOVA_BORDER 354357
!define NOVA_FG F1F5F9
!define NOVA_DIM A2B0C3
!define NOVA_BLUE 86B5FF
!define NOVA_GREEN 36C98B
!define NOVA_RED FF8891
Var NovaDlg
Var NovaWidth
Var NovaHeight
Var NovaBodyHeight
Var NovaBodyTop
Var NovaDPI
Var NovaContrast
Var NovaHeadingFont
Var NovaBodyFont
Var NovaLabelFont
Var NovaProgressBitmap
Var NovaBitmap
Var NovaFailure
Var NovaLayout
Var NovaPath
Var NovaDisk
Var NovaLaunch
Var NovaLaunchChoice
Var NovaDesktop
Var NovaFolderResult
Var NovaUninstallVersion
Var NovaErrorExpanded
Var NovaErrorDetails
Var NovaErrorCard
Var NovaCopyDetails

!macro NovaText x y width height text color font
  ${NSD_CreateLabel} "${x}" "${y}" "${width}" "${height}" "${text}"
  Pop $R0
  ${If} $NovaContrast == 0
    SetCtlColors $R0 ${color} transparent
  ${EndIf}
  SendMessage $R0 ${WM_SETFONT} ${font} 1
!macroend

!macro NovaPillRegion HWND RADIUS
  ; Use a DPI-scaled rounded static surface; keep all real input controls
  ; as dialog siblings so the accessible tab order remains unchanged.
  System::Call '*(i 0,i 0,i 0,i 0)p.R5'
  System::Call 'user32::GetClientRect(p ${HWND},p $R5)'
  System::Call '*$R5(i,i,i.R6,i.R7)'
  System::Free $R5
  IntOp $R8 $NovaDPI * ${RADIUS}
  IntOp $R8 $R8 / 96
  System::Call 'gdi32::CreateRoundRectRgn(i 0,i 0,i $R6,i $R7,i $R8,i $R8)p.R5'
  System::Call 'user32::SetWindowRgn(p ${HWND},p $R5,i 1)i.R9'
  ${If} $R9 == 0
    System::Call 'gdi32::DeleteObject(p $R5)'
  ${EndIf}
!macroend

!macro NovaSurface x y w h fill radius
  ${If} $NovaContrast == 0
    ; Hidden geometry marker; the native page paints the card background.
    nsDialogs::CreateControl "STATIC" ${WS_CHILD} 0 "${x}" "${y}" "${w}" "${h}" ""
    Pop $R0
    System::Call '$PLUGINSDIR\nova-controls.dll::NovaStyle(p $R0,i 9)i'
  ${EndIf}
!macroend

!macro NovaSurfaceText x y w h body color font
  !insertmacro NovaText "${x}" "${y}" "${w}" "${h}" "${body}" ${color} ${font}
  ${If} $NovaContrast == 0
    SetCtlColors $R0 ${color} ${NOVA_CARD}
  ${EndIf}
!macroend

!macro NovaOutcomeMark ROLE
  ${If} $NovaContrast == 0
    IntOp $R3 $NovaDPI * 54
    IntOp $R3 $R3 / 96
    ${NSD_CreateLabel} 5% 10% $R3 $R3 ""
    Pop $R0
    !insertmacro NovaButton $R0 ${ROLE}
  ${EndIf}
!macroend

!macro NovaColorField hwnd
  ${If} $NovaContrast == 0
    SetCtlColors ${hwnd} ${NOVA_FG} ${NOVA_FIELD}
    System::Call '$PLUGINSDIR\nova-controls.dll::NovaStyle(p ${hwnd},i 5)i'
  ${EndIf}
  SendMessage ${hwnd} ${WM_SETFONT} $NovaBodyFont 1
  ; Use the native single-line edit's margins without changing its text model,
  ; accessibility, Unicode behavior or read-only selection.
  IntOp $R1 $NovaDPI * 12
  IntOp $R1 $R1 / 96
  IntOp $R2 $R1 << 16
  IntOp $R2 $R2 | $R1
  SendMessage ${hwnd} 0x00D3 3 $R2 ; EM_SETMARGINS, EC_LEFTMARGIN | EC_RIGHTMARGIN
!macroend

!macro NovaButton hwnd role
  SendMessage ${hwnd} ${WM_SETFONT} $NovaBodyFont 1
  ${If} $NovaContrast == 0
    System::Call '$PLUGINSDIR\nova-controls.dll::NovaStyle(p ${hwnd}, i ${role}) i'
  ${EndIf}
!macroend

!macro NovaCheckbox hwnd
  !insertmacro NovaButton ${hwnd} 3
!macroend

!macro NovaLayoutFunctions P
Function ${P}NovaInit
  StrCpy $NovaContrast 0
  System::Alloc 12
  Pop $0
  System::Call '*$0(i 12, i 0, p 0)'
  System::Call 'user32::SystemParametersInfoW(i 0x42, i 12, p r0, i 0)i.r1'
  ${If} $1 != 0
    System::Call '*$0(i, i.r2, p)'
    IntOp $NovaContrast $2 & 1
  ${EndIf}
  System::Free $0
  System::Call 'user32::GetDpiForWindow(p $HWNDPARENT)i.r0'
  ${If} $0 < 96
    System::Call 'user32::GetDC(p $HWNDPARENT)p.r1'
    System::Call 'gdi32::GetDeviceCaps(p r1,i 88)i.r0'
    System::Call 'user32::ReleaseDC(p $HWNDPARENT,p r1)'
  ${EndIf}
  ${IfThen} $0 < 96 ${|} StrCpy $0 96 ${|}
  StrCpy $NovaDPI $0
  ; Use the current monitor work area. Clamp the client size rather than bitmap-scaling text.
  System::Call 'user32::MonitorFromWindow(p $HWNDPARENT, i 2)p.r1'
  System::Alloc 40
  Pop $2
  System::Call '*$2(i 40, i 0, i 0, i 0, i 0, i 0, i 0, i 0, i 0, i 0)'
  System::Call 'user32::GetMonitorInfoW(p r1,p r2)i.r3'
  ${If} $3 != 0
    System::Call '*$2(i,i,i,i,i,i.r4,i.r5,i.r6,i.r7,i)'
  ${Else}
    StrCpy $4 0
    StrCpy $5 0
    System::Call 'user32::GetSystemMetrics(i 0)i.r6'
    System::Call 'user32::GetSystemMetrics(i 1)i.r7'
  ${EndIf}
  System::Free $2
  IntOp $8 $6 - $4
  IntOp $9 $7 - $5
  ; Use the actual native frame difference, including the accessibility-scaled caption.
  System::Alloc 16
  Pop $R0
  System::Alloc 16
  Pop $R1
  System::Call 'user32::GetWindowRect(p $HWNDPARENT,p $R0)'
  System::Call 'user32::GetClientRect(p $HWNDPARENT,p $R1)'
  System::Call '*$R0(i.R5,i.R4,i.R3,i.R2)'
  System::Call '*$R1(i,i,i.R7,i.R6)'
  IntOp $R3 $R3 - $R5
  IntOp $R2 $R2 - $R4
  IntOp $R3 $R3 - $R7
  IntOp $R2 $R2 - $R6
  System::Free $R0
  System::Free $R1
  IntOp $NovaWidth $NovaDPI * 760
  IntOp $NovaWidth $NovaWidth / 96
  IntOp $NovaHeight $NovaDPI * 520
  IntOp $NovaHeight $NovaHeight / 96
  IntOp $R0 $8 - $R3
  IntOp $R1 $9 - $R2
  IntOp $R0 $R0 - 20
  IntOp $R1 $R1 - 20
  ${IfThen} $NovaWidth > $R0 ${|} StrCpy $NovaWidth $R0 ${|}
  ${IfThen} $NovaHeight > $R1 ${|} StrCpy $NovaHeight $R1 ${|}
  IntOp $R0 $NovaWidth + $R3
  IntOp $R1 $NovaHeight + $R2
  IntOp $R2 $8 - $R0
  IntOp $R2 $R2 / 2
  IntOp $R2 $R2 + $4
  IntOp $R3 $9 - $R1
  IntOp $R3 $R3 / 2
  IntOp $R3 $R3 + $5
  System::Call 'user32::SetWindowPos(p $HWNDPARENT,p 0,i $R2,i $R3,i $R0,i $R1,i 0x14)'

  ; The parent retains its standard draggable caption, accessible Close and Minimize,
  ; and default fixed dialog styles: no maximize box or sizing frame.
  ${If} $NovaContrast == 0
    System::Call 'dwmapi::DwmSetWindowAttribute(p $HWNDPARENT,i 20,*i 1,i 4)i.r0'
    ${If} $0 != 0
      System::Call 'dwmapi::DwmSetWindowAttribute(p $HWNDPARENT,i 19,*i 1,i 4)'
    ${EndIf}
    System::Call 'dwmapi::DwmSetWindowAttribute(p $HWNDPARENT,i 35,*i 0x2D1E13,i 4)'
    System::Call 'dwmapi::DwmSetWindowAttribute(p $HWNDPARENT,i 36,*i 0xF9F5F1,i 4)'
    SetCtlColors $HWNDPARENT ${NOVA_FG} ${NOVA_CARD}
  ${EndIf}
  IntOp $0 $NovaDPI * 72
  IntOp $0 $0 / 96
  IntOp $NovaBodyHeight $NovaHeight - $0
  GetDlgItem $1 $HWNDPARENT 1018
  System::Call 'user32::SetWindowPos(p r1,p 0,i 0,i 0,i $NovaWidth,i $NovaBodyHeight,i 0x14)'
  ; Resize the real NSIS buttons without replacing their keyboard semantics.
  IntOp $2 $NovaDPI * 114
  IntOp $2 $2 / 96
  IntOp $3 $NovaDPI * 40
  IntOp $3 $3 / 96
  IntOp $4 $NovaDPI * 28
  IntOp $4 $4 / 96
  IntOp $5 $NovaDPI * 16
  IntOp $5 $5 / 96
  IntOp $5 $NovaHeight - $5
  IntOp $5 $5 - $3
  IntOp $6 $NovaWidth - $4
  IntOp $6 $6 - $2
  GetDlgItem $0 $HWNDPARENT 1
  System::Call 'user32::SetWindowPos(p r0,p 0,i r6,i r5,i r2,i r3,i 0x14)'
  GetDlgItem $0 $HWNDPARENT 2
  IntOp $6 $6 - $2
  IntOp $6 $6 - 8
  System::Call 'user32::SetWindowPos(p r0,p 0,i r6,i r5,i r2,i r3,i 0x14)'
  GetDlgItem $0 $HWNDPARENT 1028
  ShowWindow $0 ${SW_HIDE}
  GetDlgItem $0 $HWNDPARENT -1
  ShowWindow $0 ${SW_HIDE}
  IntOp $0 $NovaWidth * 96
  IntOp $0 $0 / $NovaDPI
  StrCpy $NovaLayout "wide"
  IntOp $1 $NovaBodyHeight * 96
  IntOp $1 $1 / $NovaDPI
  ${If} $0 < 650
  ${OrIf} $1 < 345
    StrCpy $NovaLayout "compact"
    CreateFont $NovaHeadingFont "Segoe UI" 15 650
  ${Else}
    CreateFont $NovaHeadingFont "Segoe UI" 19 650
  ${EndIf}
  CreateFont $NovaBodyFont "Segoe UI" 10 400
  CreateFont $NovaLabelFont "Segoe UI" 10 600
  GetDlgItem $0 $HWNDPARENT 1
  GetDlgItem $1 $HWNDPARENT 2
  ; The single-choice welcome, engine-owned progress, and terminal outcome
  ; never offer Back. NSIS can nevertheless show its legacy navigation HWND
  ; for one frame while transitioning out of instfiles (especially uninstall).
  ; Remove that unused control's geometry and suppress later visibility in
  ; the native subclass. This also applies in system high-contrast mode.
  InitPluginsDir
  File /oname=$PLUGINSDIR\nova-controls.dll "nova-controls.dll"
  GetDlgItem $R0 $HWNDPARENT 3 ; IDC_BACK
  System::Call 'user32::SetWindowPos(p $R0,p 0,i 0,i 0,i 0,i 0,i 0x94)'
  System::Call '$PLUGINSDIR\nova-controls.dll::NovaStyle(p $R0,i 10)i'
  !insertmacro NovaButton $0 1
  !insertmacro NovaButton $1 0
  StrCpy $NovaBodyTop 0
  ${If} $NovaContrast == 0
    System::Call '$PLUGINSDIR\nova-controls.dll::NovaStyle(p $HWNDPARENT,i 8)i.R0'
    ${If} $R0 != 0
      ; The custom caption identifies the product, while Windows keeps the
      ; distinct setup/uninstall executable and shortcut package icon.
      File /oname=$PLUGINSDIR\nova-caption.ico "yd-caption.ico"
      System::Call '$PLUGINSDIR\nova-controls.dll::NovaCaptionIcon(p $HWNDPARENT,w "$PLUGINSDIR\nova-caption.ico")i'
      IntOp $NovaBodyTop $NovaDPI * 40
      IntOp $NovaBodyTop $NovaBodyTop / 96
      IntOp $NovaBodyHeight $NovaBodyHeight - $NovaBodyTop
    ${EndIf}
  ${EndIf}
FunctionEnd

Function ${P}NovaPage
  ${If} $NovaProgressBitmap != 0
  ${AndIf} $NovaProgressBitmap != ""
    System::Call 'gdi32::DeleteObject(p $NovaProgressBitmap)'
    StrCpy $NovaProgressBitmap 0
  ${EndIf}
  nsDialogs::Create 1018
  Pop $NovaDlg
  ${IfThen} $NovaDlg == error ${|} Abort ${|}
  System::Call 'user32::SetWindowPos(p $NovaDlg,p 0,i 0,i $NovaBodyTop,i $NovaWidth,i $NovaBodyHeight,i 0x14)'
  ${If} $NovaContrast == 0
    ; Restore the action footer for interactive welcome and terminal pages.
    SetCtlColors $HWNDPARENT ${NOVA_FG} ${NOVA_CARD}
    SetCtlColors $NovaDlg ${NOVA_FG} ${NOVA_BG}
    System::Call 'user32::InvalidateRect(p $HWNDPARENT,p 0,i 1)'
  ${EndIf}
FunctionEnd

Function ${P}NovaLogo
  ; Approved vector rasterized onto the exact shared dark canvas.
  ${If} $NovaContrast != 0
    Return
  ${EndIf}
  InitPluginsDir
  File /oname=$PLUGINSDIR\nova-logo.bmp "yd-installer-brand.bmp"
  ; The approved master includes transparent padding around the mark.
  IntOp $R4 $NovaDPI * 88
  ${If} $NovaLayout == "compact"
    IntOp $R4 $NovaDPI * 54
  ${EndIf}
  IntOp $R4 $R4 / 96
  ${NSD_CreateBitmap} 5% 9% $R4 $R4 ""
  Pop $R1
  ${NSD_SetStretchedBitmap} $R1 "$PLUGINSDIR\nova-logo.bmp" $NovaBitmap
FunctionEnd

Function ${P}NovaProgress
  ; NSIS disables these on instfiles, so they cannot perform any action.
  ; Do not show the previous page's actions on the working screen.
  GetDlgItem $R0 $HWNDPARENT 1
  ShowWindow $R0 ${SW_HIDE}
  GetDlgItem $R0 $HWNDPARENT 2
  ShowWindow $R0 ${SW_HIDE}
  ; No available footer action while the engine owns progress. The fixed
  ; size and disclosure viewport remain; a continuous canvas removes the
  ; otherwise empty, visually competing footer band.
  ${If} $NovaContrast == 0
    SetCtlColors $HWNDPARENT ${NOVA_FG} ${NOVA_BG}
    System::Call 'user32::InvalidateRect(p $HWNDPARENT,p 0,i 1)'
  ${EndIf}
  FindWindow $NovaDlg "#32770" "" $HWNDPARENT
  ${If} $NovaDlg == 0
    Return
  ${EndIf}
  System::Call 'user32::SetWindowPos(p $NovaDlg,p 0,i 0,i $NovaBodyTop,i $NovaWidth,i $NovaBodyHeight,i 0x14)'
  ${If} $NovaContrast == 0
    SetCtlColors $NovaDlg ${NOVA_FG} ${NOVA_BG}
  ${EndIf}
  ; A branded fixed heading is independent of the engine-owned operation.
  ${If} $NovaContrast == 0
    InitPluginsDir
    File /oname=$PLUGINSDIR\nova-logo.bmp "yd-installer-brand.bmp"
    IntOp $0 $NovaWidth * 5
    IntOp $0 $0 / 100
    IntOp $2 $NovaBodyHeight * 8
    IntOp $2 $2 / 100
    ; Match the welcome mark's optical scale; compact windows use the
    ; same smaller mark in both steps.
    IntOp $3 $NovaDPI * 88
    ${If} $NovaLayout == "compact"
      IntOp $3 $NovaDPI * 54
    ${EndIf}
    IntOp $3 $3 / 96
    System::Call 'user32::LoadImageW(p 0,w "$PLUGINSDIR\nova-logo.bmp",i 0,i r3,i r3,i 0x10)p.R4'
    System::Call 'user32::CreateWindowExW(i 0,w "Static",w "",i 0x5000000E,i r0,i r2,i r3,i r3,p $NovaDlg,p 0,p 0,p 0)p.R0'
    ${If} $R0 != 0
    ${AndIf} $R4 != 0
      SendMessage $R0 0x0172 0 $R4 $NovaProgressBitmap
      ${If} $NovaProgressBitmap != 0
        System::Call 'gdi32::DeleteObject(p $NovaProgressBitmap)'
      ${EndIf}
      StrCpy $NovaProgressBitmap $R4
    ${ElseIf} $R4 != 0
      System::Call 'gdi32::DeleteObject(p $R4)'
    ${EndIf}
  ${EndIf}
  IntOp $0 $NovaWidth * 19
  IntOp $0 $0 / 100
  IntOp $1 $NovaWidth * 75
  IntOp $1 $1 / 100
  ; IDC_INTROTEXT is rewritten repeatedly by NSIS as operations advance.
  ; A transparent background leaves the previous glyphs in the child
  ; surface. Give the operation control an opaque page-colored brush and
  ; reserve a separate, fixed native label for the screen heading.
  IntOp $2 $NovaBodyHeight * 14
  IntOp $2 $2 / 100
  IntOp $3 $NovaDPI * 38
  IntOp $3 $3 / 96
  !if "${P}" == ""
    StrCpy $R4 "Installing You Want Download"
  !else
    StrCpy $R4 "Uninstalling You Want Download"
  !endif
  System::Call 'user32::CreateWindowExW(i 0,w "Static",w "$R4",i 0x50000000,i r0,i r2,i r1,i r3,p $NovaDlg,p 0,p 0,p 0)p.R0'
  ${If} $R0 != 0
    SendMessage $R0 ${WM_SETFONT} $NovaHeadingFont 1
    ${If} $NovaContrast == 0
      SetCtlColors $R0 ${NOVA_FG} ${NOVA_BG}
    ${EndIf}
  ${EndIf}
  IntOp $0 $NovaWidth * 8
  IntOp $0 $0 / 100
  IntOp $1 $NovaWidth * 84
  IntOp $1 $1 / 100
  ${If} $NovaContrast == 0
    IntOp $R1 $NovaWidth * 5
    IntOp $R1 $R1 / 100
    IntOp $R2 $NovaWidth - $R1
    IntOp $R2 $R2 - $R1
    IntOp $R3 $NovaBodyHeight * 34
    IntOp $R3 $R3 / 100
    IntOp $R4 $NovaBodyHeight * 62
    IntOp $R4 $R4 / 100
    System::Call 'user32::CreateWindowExW(i 0,w "Static",w "",i 0x40000000,i $R1,i $R3,i $R2,i $R4,p $NovaDlg,p 0,p 0,p 0)p.R0'
    ${If} $R0 != 0
      System::Call '$PLUGINSDIR\nova-controls.dll::NovaStyle(p $R0,i 9)i'
    ${EndIf}
  ${EndIf}
  IntOp $2 $NovaBodyHeight * 39
  IntOp $2 $2 / 100
  IntOp $2 $2 + 5
  IntOp $3 $NovaDPI * 20
  IntOp $3 $3 / 96
  GetDlgItem $R0 $NovaDlg 1006
  ; NSIS may call its progress caption Completed before the terminal outcome
  ; (including on failure). Keep that transient caption neutral, even in HC.
  System::Call '$PLUGINSDIR\nova-controls.dll::NovaStyle(p $R0,i 11)i'
  IntOp $R4 $1 * 75
  IntOp $R4 $R4 / 100
  System::Call 'user32::SetWindowPos(p $R0,p 0,i r0,i r2,i $R4,i r3,i 0x10)'
  ${If} $NovaContrast == 0
    SetCtlColors $R0 ${NOVA_DIM} ${NOVA_CARD}
  ${EndIf}
  SendMessage $R0 ${WM_SETFONT} $NovaBodyFont 1
  IntOp $2 $NovaBodyHeight * 39
  IntOp $2 $2 / 100
  IntOp $3 $NovaDPI * 44
  IntOp $3 $3 / 96
  GetDlgItem $R0 $NovaDlg 1004
  System::Call 'user32::GetWindowLongW(p $R0,i -16)i.R4'
  IntOp $R4 $R4 | 0x04000000 ; WS_CLIPSIBLINGS
  System::Call 'user32::SetWindowLongW(p $R0,i -16,i $R4)'
  System::Call 'user32::SetWindowPos(p $R0,p 0,i r0,i r2,i r1,i r3,i 0x14)'
  ${If} $NovaContrast == 0
    !insertmacro NovaButton $R0 4
  ${EndIf}
  GetDlgItem $R0 $NovaDlg 1031
  ShowWindow $R0 ${SW_HIDE}
  ; Use the existing NSIS command and log rather than duplicating status.
  IntOp $2 $NovaBodyHeight * 55
  IntOp $2 $2 / 100
  IntOp $3 $NovaDPI * 34
  IntOp $3 $3 / 96
  IntOp $R3 $NovaDPI * 152
  IntOp $R3 $R3 / 96
  GetDlgItem $R0 $NovaDlg 1027
  System::Call 'user32::SetWindowPos(p $R0,p 0,i r0,i r2,i $R3,i r3,i 0x14)'
  !insertmacro NovaButton $R0 0
  ; Reversible disclosure works in system high contrast too. The native log
  ; is never copied, recreated or populated by the presentation layer.
  System::Call '$PLUGINSDIR\nova-controls.dll::NovaStyle(p $R0,i 12)i'
  IntOp $2 $NovaBodyHeight * 67
  IntOp $2 $2 / 100
  IntOp $3 $NovaBodyHeight * 25
  IntOp $3 $3 / 100
  GetDlgItem $R0 $NovaDlg 1016
  System::Call 'user32::SetWindowPos(p $R0,p 0,i r0,i r2,i r1,i r3,i 0x14)'
  SendMessage $R0 ${WM_SETFONT} $NovaBodyFont 1
  ${If} $NovaContrast == 0
    SendMessage $R0 0x1001 0 0x2D1E13 ; LVM_SETBKCOLOR
    SendMessage $R0 0x1024 0 0xCFC6AE ; LVM_SETTEXTCOLOR
    SendMessage $R0 0x1026 0 0x2D1E13 ; LVM_SETTEXTBKCOLOR
  ${EndIf}
FunctionEnd
!macroend
