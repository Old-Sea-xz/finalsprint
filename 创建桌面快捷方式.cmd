@echo off
powershell.exe -NoProfile -File "%~dp0tools\desktop_shortcut.ps1"
if errorlevel 1 (pause & exit /b 1)
timeout /t 3 /nobreak >nul
