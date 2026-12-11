@echo off
rem Shared 9222 Chrome - opens no site (NEIS, K-Edufine, foreman look all share it). See docs/knowhow/neis.md 1.
rem Comments and messages are English on purpose: Korean text can break cmd parsing (admin-edufine ISSUE-014).

set "UDD=%LOCALAPPDATA%\my-skills\chrome-9222"
set "CHROME_EXE="
if exist "%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe" set "CHROME_EXE=%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"
if exist "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe" set "CHROME_EXE=C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
if exist "C:\Program Files\Google\Chrome\Application\chrome.exe" set "CHROME_EXE=C:\Program Files\Google\Chrome\Application\chrome.exe"
if not defined CHROME_EXE (
    echo [ERROR] Chrome not found.
    pause
    exit /b 1
)

rem If port 9222 is already taken by a Chrome with ANOTHER profile folder, starting ours makes two Chromes fight over 9222.
powershell -NoProfile -Command "$c = Get-CimInstance Win32_Process -Filter \"name='chrome.exe'\" | Where-Object { $_.CommandLine -like '*remote-debugging-port=9222*' -and $_.CommandLine -notlike '*--type=*' }; if ($c -and -not ($c | Where-Object { $_.CommandLine -like '*my-skills\chrome-9222*' })) { exit 2 }; exit 0"
if errorlevel 2 (
    echo [STOP] Port 9222 is used by a Chrome with a different profile folder.
    echo        Close that Chrome window first, then run this again.
    pause
    exit /b 2
)

rem Already running with our folder: Chrome just opens a new window there. Not running: starts it on 9222.
start "" "%CHROME_EXE%" --remote-debugging-port=9222 --user-data-dir="%UDD%" --profile-directory=Default
exit /b 0
