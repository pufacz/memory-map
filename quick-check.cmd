@echo off
setlocal
cd /d "%~dp0"
if exist "..\.tools\make\xpack-windows-build-tools-4.4.1-3\bin\make.exe" set "PATH=%PATH%;%CD%\..\.tools\make\xpack-windows-build-tools-4.4.1-3\bin"
if exist "..\.cache\browsers\chromium_headless_shell-1259" set "PLAYWRIGHT_BROWSERS_PATH=%CD%\..\.cache\browsers"
make check
exit /b %errorlevel%
