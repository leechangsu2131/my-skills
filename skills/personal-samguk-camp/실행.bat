@echo off
cd /d "%~dp0"
python scripts\serve.py
rem pause only on error (reusing an open camp exits 0 and the tab closes)
if errorlevel 1 pause
