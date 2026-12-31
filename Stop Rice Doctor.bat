@echo off
title Rice Doctor - Stop
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0rice_doctor_launcher.ps1" -Action Stop
pause
