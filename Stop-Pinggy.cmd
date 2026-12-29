@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -Command "$dir = if (Test-Path -LiteralPath '.git' -PathType Container) {'.git\gatescribe-tools'} else {'backend\data\.cache'}; $file=Join-Path $dir 'pinggy.pid'; if (Test-Path -LiteralPath $file) { $idToStop=[int](Get-Content -LiteralPath $file -First 1); $p=Get-CimInstance Win32_Process -Filter ('ProcessId='+$idToStop); if ($p.Name -eq 'ssh.exe' -and $p.CommandLine -like '*-i pinggy-demo-id *' -and $p.CommandLine -like '*-R 0:127.0.0.1:8124 -p 443 demo@free.pinggy.io*') {Stop-Process -Id $idToStop} }"
