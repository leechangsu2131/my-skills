@echo off
rem Shared 9222 Chrome only - opens NO site, no bot server. NEIS, K-Edufine, foreman look all share this Chrome.
rem Used by the morning bundle of util-bat-launcher. Profile folder: %LOCALAPPDATA%\my-skills\chrome-9222 (ISSUE-014).
rem Messages are English on purpose: Korean text can break cmd parsing (ISSUE-014).

powershell -NoProfile -Command "$c=New-Object Net.Sockets.TcpClient; try { $c.Connect('127.0.0.1',9222); exit 0 } catch { exit 1 } finally { $c.Close() }" >nul 2>nul
if errorlevel 1 goto notrunning
rem Already running: bring its window to the front instead of silently exiting (ISSUE-017).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0focus_chrome_9222.ps1" >nul 2>nul
if not errorlevel 1 (
    echo 9222 Chrome is already running - window brought to front.
    exit /b 0
)
rem Running with no window (all windows closed, background process left): the start line below opens one in it.
echo 9222 Chrome is running but has no window - opening a new window.
:notrunning

rem Port 9222 may still be held on ::1 by a Chrome with ANOTHER profile folder; two Chromes on 9222 fight (knowhow/neis.md 1).
powershell -NoProfile -Command "$c = Get-CimInstance Win32_Process -Filter \"name='chrome.exe'\" | Where-Object { $_.CommandLine -like '*remote-debugging-port=9222*' -and $_.CommandLine -notlike '*--type=*' -and $_.CommandLine -notlike '*my-skills\chrome-9222*' }; if ($c) { exit 2 }; exit 0"
if errorlevel 2 (
    echo [STOP] Port 9222 is used by a Chrome with a different profile folder.
    echo        Close that Chrome window first, then run this again.
    pause
    exit /b 2
)

set "CHROME_EXE="
if exist "%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe" set "CHROME_EXE=%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"
if exist "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe" set "CHROME_EXE=C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
if exist "C:\Program Files\Google\Chrome\Application\chrome.exe" set "CHROME_EXE=C:\Program Files\Google\Chrome\Application\chrome.exe"
if not defined CHROME_EXE (
    echo [ERROR] Chrome installation not found.
    pause
    exit /b 1
)

start "" "%CHROME_EXE%" --remote-debugging-port=9222 --user-data-dir="%LOCALAPPDATA%\my-skills\chrome-9222" --profile-directory=Default
exit /b 0
