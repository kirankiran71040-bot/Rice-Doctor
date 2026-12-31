@echo off
title Rice Doctor - Start
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0rice_doctor_launcher.ps1" -Action Start
pause
