@echo off
setlocal
cd /d "%~dp0"
python scripts\share_demo.py
if errorlevel 1 pause
