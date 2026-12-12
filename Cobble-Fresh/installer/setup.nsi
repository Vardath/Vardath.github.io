Unicode true
RequestExecutionLevel user
SetCompressor /SOLID lzma
Name "Cobble (Fresh Install)"
InstallDir "$LOCALAPPDATA\Programs\Cobble-Fresh"
OutFile "Cobble-Fresh-Setup.exe"
ShowInstDetails show

!include "x64.nsh"
!ifndef COBBLE_PAYLOAD
  !error "COBBLE_PAYLOAD must name the verified fresh payload folder"
!endif
!if /FileExists "${COBBLE_PAYLOAD}\Cobble.pyz"
!else
  !error "Cobble.pyz missing"
!endif
!if /FileExists "${COBBLE_PAYLOAD}\python\python.exe"
!else
  !error "Windows Python runtime missing"
!endif
!if /FileExists "${COBBLE_PAYLOAD}\Launch-Cobble.cmd"
!else
  !error "The verified launch entry point is missing"
!endif

Page directory
Page instfiles

Function .onInit
  ${IfNot} ${RunningX64}
    SetErrorLevel 1
    MessageBox MB_OK|MB_ICONSTOP "This Cobble installer targets Windows x64." /SD IDOK
    Abort
  ${EndIf}
FunctionEnd

Function VerifyFreshDirectory
  IfFileExists "$INSTDIR\*.*" open_dir clean
open_dir:
  ClearErrors
  FindFirst $0 $1 "$INSTDIR\*"
  IfErrors bad
loop:
  StrCmp $1 "." next
  StrCmp $1 ".." next
  StrCmp $1 "" close_good
  FindClose $0
  Goto bad
next:
  ClearErrors
  FindNext $0 $1
  IfErrors close_good
  Goto loop
close_good:
  FindClose $0
  Goto clean
bad:
  SetErrorLevel 3
  MessageBox MB_OK|MB_ICONSTOP "Select a new or empty folder. This fresh installer will not overwrite another installation." /SD IDOK
  Abort
clean:
FunctionEnd

Section "Fresh Cobble" SEC_MAIN
  Call VerifyFreshDirectory
  SetOverwrite off
  SetOutPath "$INSTDIR"
  File /r "${COBBLE_PAYLOAD}\*"
  IfFileExists "$INSTDIR\python\python.exe" 0 stopped
  IfFileExists "$INSTDIR\Cobble.pyz" 0 stopped
  IfFileExists "$INSTDIR\Launch-Cobble.cmd" 0 stopped
  ClearErrors
  SetShellVarContext current
  CreateShortCut "$SMPROGRAMS\Cobble Fresh.lnk" "$INSTDIR\Launch-Cobble.cmd"
  IfErrors stopped
  CreateShortCut "$SMPROGRAMS\Cobble Fresh - Set up optional models.lnk" "$INSTDIR\Set-Up-Local-Models.cmd"
  IfErrors stopped done
stopped:
  MessageBox MB_OK|MB_ICONSTOP "Setup could not finish writing the fresh installation. No old installation was used." /SD IDOK
  SetErrorLevel 1
  Abort
done:
SectionEnd
