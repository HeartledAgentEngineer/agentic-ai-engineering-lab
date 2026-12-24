@echo off
powershell -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*azure_kosten_wache*' -and $_.CommandLine -like '*-Watcher*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force; Write-Host ('Watcher-Prozess ' + $_.ProcessId + ' gestoppt.') }"
echo Azure Kosten-Wache beendet.
