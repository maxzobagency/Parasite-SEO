Unicode true
SetCompressor /SOLID lzma
!include MUI2.nsh
Name "Linkfolio"
OutFile "${OUTFILE}"
InstallDir "$LOCALAPPDATA\Programs\Linkfolio"
RequestExecutionLevel user
BrandingText " "
!define UN "Software\Microsoft\Windows\CurrentVersion\Uninstall\Linkfolio"
!define MUI_ICON "${ICO}"
!define MUI_UNICON "${ICO}"
!define MUI_FINISHPAGE_TITLE "Linkfolio is ready"
!define MUI_FINISHPAGE_TEXT "You find it on your desktop and in the Start menu."
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Open Linkfolio"
!define MUI_FINISHPAGE_RUN_FUNCTION Launch
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
Function Launch
  Exec '"$INSTDIR\Linkfolio.exe" "$INSTDIR\app\main.py"'
FunctionEnd
Section
  nsExec::Exec 'taskkill /F /IM Linkfolio.exe'
  Sleep 800
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\Lib"
  SetOutPath "$INSTDIR"
  File /r "${SRC}\*.*"
  CreateShortcut "$DESKTOP\Linkfolio.lnk" "$INSTDIR\Linkfolio.exe" '"$INSTDIR\app\main.py"' "$INSTDIR\Linkfolio.exe" 0
  CreateShortcut "$SMPROGRAMS\Linkfolio.lnk" "$INSTDIR\Linkfolio.exe" '"$INSTDIR\app\main.py"' "$INSTDIR\Linkfolio.exe" 0
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "${UN}" "DisplayName" "Linkfolio"
  WriteRegStr HKCU "${UN}" "DisplayIcon" "$INSTDIR\Linkfolio.exe"
  WriteRegStr HKCU "${UN}" "DisplayVersion" "1.0"
  WriteRegStr HKCU "${UN}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${UN}" "NoModify" 1
  WriteRegDWORD HKCU "${UN}" "NoRepair" 1
SectionEnd
Section "Uninstall"
  nsExec::Exec 'taskkill /F /IM Linkfolio.exe'
  Sleep 800
  Delete "$DESKTOP\Linkfolio.lnk"
  Delete "$SMPROGRAMS\Linkfolio.lnk"
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "Linkfolio"
  DeleteRegKey HKCU "${UN}"
  RMDir /r "$INSTDIR"
  ; your data in %LOCALAPPDATA%\Linkfolio stays
SectionEnd
