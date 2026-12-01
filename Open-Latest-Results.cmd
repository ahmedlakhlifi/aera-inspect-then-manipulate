@echo off
setlocal
cd /d "%~dp0"
if not exist latest-results.txt (
  echo No completed inspection experiment has been recorded yet.
  pause
  exit /b 1
)
for /f "usebackq delims=" %%R in ("latest-results.txt") do start "" "%%R\report.html"
