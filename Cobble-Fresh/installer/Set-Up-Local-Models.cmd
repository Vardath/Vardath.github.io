@echo off
setlocal
set "ROOT=%~dp0"
echo These optional CPU models are downloaded directly from their pinned public repositories.
echo 1. Technical model for supported software jobs (about 4.5 GB)
echo 2. Image understanding model (about 4.4 GB)
echo 3. Optional active and long-term recall model (about 0.9 GB)
echo Q. Cancel
choice /C 123Q /N /M "Choose 1, 2, 3 or Q: "
if errorlevel 4 exit /b 0
if errorlevel 3 (
 set "PROFILE=recall"
 goto setup
)
if errorlevel 2 (
 set "PROFILE=vision"
) else (
 set "PROFILE=technical"
)
:setup
"%ROOT%python\python.exe" -I "%ROOT%provision_model.py" --data "%ROOT%data" --profile %PROFILE%
if errorlevel 1 (
 echo Setup failed. Reopen this tool after checking the connection and disk space.
 pause
 exit /b 1
)
echo Setup complete. Restart Cobble to use the additional model.
pause
