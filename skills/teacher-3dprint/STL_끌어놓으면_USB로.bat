@echo off
chcp 65001 >nul
if "%~1"=="" (
  echo STL or ZIP file: drag and drop onto this icon.
  pause
  exit /b 1
)
python "%~dp0scripts\slice_to_usb.py" %*
pause
