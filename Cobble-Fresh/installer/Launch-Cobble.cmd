@echo off
setlocal
set "ROOT=%~dp0"
set "DATA=%ROOT%data"
set "HF_HUB_DISABLE_IMPLICIT_TOKEN=1"
if not exist "%DATA%\models\receptionist\source-receipt.json" (
 echo First launch needs internet access to download the pinned local chat model, approximately 2.3 GB.
 "%ROOT%python\python.exe" -I "%ROOT%provision_model.py" --data "%DATA%"
 if errorlevel 1 (
  echo Local chat setup failed. No other Cobble installation was used. Try again after checking connectivity and available disk space.
  pause
  exit /b 1
 )
)
if not exist "%ROOT%workspace" mkdir "%ROOT%workspace"
"%ROOT%python\python.exe" -I "%ROOT%Cobble.pyz" --state "%DATA%\state.sqlite" --workspace "%ROOT%workspace"
if errorlevel 1 (
 echo Cobble did not start. The error above identifies the failed check.
 pause
 exit /b 1
)
