@echo off
setlocal
cd /d "%~dp0"
rem Desktop dependency wheels are verified for Python 3.10-3.13, not 3.15.
for %%V in (3.13 3.12 3.11 3.10) do (
    py -%%V -c "import tkinter, struct; assert struct.calcsize('P') == 8" >nul 2>&1
    if not errorlevel 1 (
        set "TRIAD_PY=%%V"
        goto launch
    )
)
echo DeepThorTriad requires a 64-bit Python 3.10-3.13 installation with Tkinter.
echo Install Python 3.13 with the Windows Python launcher, then try again.
pause
exit /b 1
:launch
py -%TRIAD_PY% desktop_launcher.py
if errorlevel 1 pause
