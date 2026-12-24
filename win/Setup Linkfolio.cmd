@echo off
title Linkfolio setup
cd /d "%~dp0"
echo.
echo   Linkfolio setup
echo.
if not exist "app\main.py" (
  echo   Please extract the zip first: right-click it, then choose Extract All.
  echo   Then open this file again from the new folder.
  pause & exit /b 1
)
call :find
if not defined PY (
  echo   Linkfolio needs Python, which is free. Installing it now from Microsoft's winget.
  echo   If you are asked to agree to terms, type Y and press Enter.
  echo.
  winget install -e --id Python.Python.3.12 --scope user --source winget %LF_WINGET%
  call :find
)
if not defined PY (
  echo.
  echo   Python 3.12 could not be installed. Get it from python.org, then open this file again.
  if not defined LF_TEST pause
  exit /b 1
)
%PY% setup.py
set RC=%errorlevel%
if not defined LF_TEST pause
exit /b %RC%

:find
set PY=
if defined LF_FORCE goto :local
for %%v in (3.12 3.13 3.11) do if not defined PY py -%%v -c "import venv" >nul 2>&1 && set PY=py -%%v
:local
for %%p in ("%LOCALAPPDATA%\Programs\Python\Python312\python.exe" "%ProgramFiles%\Python312\python.exe") do if not defined PY if exist %%p set PY=%%p
exit /b 0
