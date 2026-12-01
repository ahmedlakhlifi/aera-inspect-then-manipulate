@echo off
setlocal
cd /d "%~dp0"
for /f "delims=" %%P in ('wsl.exe -d Ubuntu -- wslpath -u "%~dp0build_linux.py"') do set "INSPECTION_BUILD_SCRIPT=%%P"
wsl.exe -d Ubuntu -- python3 "%INSPECTION_BUILD_SCRIPT%"
pause
