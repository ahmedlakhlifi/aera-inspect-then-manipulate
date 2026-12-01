@echo off
setlocal
title AERA - Inspect then Manipulate
cd /d "%~dp0"
echo 1. Inspect then manipulate - find ATLAS and place it on the target
echo 2. Failed grasp - watch the teaching attempts and test what AERA learns
choice /c 12 /n /m "Choose 1 or 2: "
if errorlevel 3 exit /b 1
if errorlevel 2 goto exception
if not errorlevel 1 exit /b 1

echo AERA chooses high-level commands using supplied models.
echo AERA compares the SIFT evidence in each wrist view with past successful and failed grasps.
echo It can inspect again, start moving, or finish without a grasp.
python prepare_experiments.py inspection
if errorlevel 1 exit /b 1
python run.py --camera wrist
if errorlevel 1 (
  echo Experiment stopped. See the latest results folder.
  pause
  exit /b 1
)
if not defined AERA_VISUALIZER_REPLAY exit /b 0
echo Opening the recorded reasoning for this completed run.
python visualizer_replay.py
if errorlevel 1 pause
exit /b

:exception
python prepare_experiments.py grasp
if errorlevel 1 exit /b 1
python -u grasp_exception_demo.py
if errorlevel 1 (
  echo The grasp experiment stopped. See the message above.
  pause
  exit /b 1
)
pause
