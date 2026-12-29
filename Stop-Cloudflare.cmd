@echo off
setlocal
cd /d "%~dp0"
rem Stop only the portable connector from this checkout. Leave the servers alone.
powershell.exe -NoProfile -Command "$tool = Join-Path (Get-Location).Path '.git\gatescribe-tools\cloudflared.exe'; Get-Process -Name cloudflared -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $tool } | Stop-Process"
