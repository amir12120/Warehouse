@echo off
cd /d "%~dp0"
chcp 65001
echo === AmirHesab license key ===
python tools\license_tool.py new
echo.
pause
