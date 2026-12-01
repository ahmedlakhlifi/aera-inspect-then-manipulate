@echo off
setlocal
cd /d "%~dp0"
set "studyPython=python"
python prepare_experiments.py grasp
if errorlevel 1 exit /b 1
if /I "%~1"=="numeric" (
  "%studyPython%" native_grasp_study.py native-studies/alignment-01
) else (
  "%studyPython%" value_preserving_study.py
)
if errorlevel 1 (
  echo Native grasp evaluation failed.
) else (
  echo The output above gives the location of the comparison report.
)
pause
