@echo off
title AmirHesab Reset PIN
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0reset_pin.ps1"
pause
