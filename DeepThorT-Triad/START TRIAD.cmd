@echo off
setlocal
cd /d "%~dp0"
rem Prefer the install-owned desktop runtime on a fresh installation.
set "COBBLE_DESKTOP_PY=%~dp0runtime\desktop-python\python.exe"
if not exist "%COBBLE_DESKTOP_PY%" goto external
"%COBBLE_DESKTOP_PY%" -E -c "import tkinter, struct; assert struct.calcsize('P') == 8" >nul 2>&1
if errorlevel 1 (
    echo The Cobble desktop runtime is damaged or incomplete. Repair with a verified installer.
    exit /b 1
)
"%COBBLE_DESKTOP_PY%" -E "%~dp0desktop_launcher.py"
exit /b %errorlevel%
:external
rem Desktop dependency wheels are verified for Python 3.10-3.13, not 3.15.
for %%V in (3.13 3.12 3.11 3.10) do (
    py -%%V -c "import tkinter, struct; assert struct.calcsize('P') == 8" >nul 2>&1
    if not errorlevel 1 (
        set "TRIAD_PY=%%V"
        goto launch
    )
)
echo Cobble requires a 64-bit Python 3.10-3.13 installation with Tkinter.
echo Install Python 3.13 with the Windows Python launcher, then try again.
pause
exit /b 1
:launch
py -%TRIAD_PY% desktop_launcher.py
if errorlevel 1 pause
