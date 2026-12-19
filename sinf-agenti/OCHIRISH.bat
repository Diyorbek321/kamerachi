@echo off
rem Agentni sinf kompyuteridan o'chirish.
net session >nul 2>&1
if errorlevel 1 (
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
powershell -NoProfile -Command "Stop-ScheduledTask KamerachiAgent -ErrorAction SilentlyContinue; Unregister-ScheduledTask KamerachiAgent -Confirm:$false -ErrorAction SilentlyContinue; Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*kamerachi-agent*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }; Remove-Item C:\kamerachi-agent -Recurse -Force -ErrorAction SilentlyContinue; 'Agent o''chirildi.'"
pause
