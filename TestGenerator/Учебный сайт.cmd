@echo off
cd /d "%~dp0"
python -B practice.py %*
if errorlevel 1 pause
