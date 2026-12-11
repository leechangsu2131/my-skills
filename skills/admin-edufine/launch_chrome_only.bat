@echo off
rem Start only the 9222 Chrome (Edufine/NEIS profile), no bot server. Skips if port 9222 is already open.
rem Used by the morning bundle of util-bat-launcher. Same profile folder as launch_chrome.bat (ISSUE-014).

powershell -NoProfile -Command "$c=New-Object Net.Sockets.TcpClient; try { $c.Connect('127.0.0.1',9222); exit 0 } catch { exit 1 } finally { $c.Close() }" >nul 2>nul
if not errorlevel 1 (
    echo 9222 Chrome is already running.
    exit /b 0
)

set "CHROME1=C:\Program Files\Google\Chrome\Application\chrome.exe"
set "CHROME2=C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
set "CHROME3=%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"

set "CHROME_EXE="
if exist "%CHROME1%" set "CHROME_EXE=%CHROME1%"
if exist "%CHROME2%" set "CHROME_EXE=%CHROME2%"
if exist "%CHROME3%" set "CHROME_EXE=%CHROME3%"

if not defined CHROME_EXE (
    echo [ERROR] Chrome installation not found.
    pause
    exit /b 1
)

start "" "%CHROME_EXE%" --remote-debugging-port=9222 --user-data-dir="%LOCALAPPDATA%\my-skills\chrome-9222" --profile-directory="Default" https://gbe.eduptl.kr/bpm_man_mn00_001.do
exit /b 0
