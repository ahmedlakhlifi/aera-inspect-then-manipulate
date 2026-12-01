@echo off
setlocal
title AERA Inspection - Recorded Reasoning
cd /d "%~dp0"
echo Opening the latest completed INSPECTION run in AERA Visualizer.
echo This is recorded reasoning. Press Play in the Visualizer.
python visualizer_replay.py
if errorlevel 1 pause
