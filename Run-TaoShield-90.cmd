@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
echo TaoShield - 90 Chutes calls, paid test. No automatic retry.
".venv\Scripts\python.exe" evaluation\run90.py --live
pause
