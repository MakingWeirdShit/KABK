@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
if not exist "%~dp0runtime\python.exe" (
    echo Extract the full ZIP first, then open START_WINDOWS.bat in the extracted folder.
    pause
    exit /b 1
)
echo Super Dinamiko - Curacao album cover research
echo The scraper can be stopped with Ctrl+C and restarted later.
echo.
"%~dp0runtime\python.exe" -X utf8 "%~dp0collect.py" %*
set "DinamikoExitCode=%errorlevel%"
if exist "%~dp0Covers\album_covers.csv" start "" "%~dp0Covers"
if not "%DinamikoExitCode%"=="0" echo The scraper stopped with an error. See the message above.
pause
exit /b %DinamikoExitCode%
