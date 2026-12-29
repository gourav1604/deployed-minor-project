@echo off
setlocal
cd /d "%~dp0"
python scripts\share_demo.py --pinggy
if errorlevel 1 pause
