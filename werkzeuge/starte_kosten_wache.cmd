@echo off
REM Startet die Azure Kosten-Wache minimiert im Hintergrund
start "Azure Kosten Wache" /min pwsh -NoProfile -Command "& '%~dp0azure_kosten_wache.ps1' -Watcher -IntervallSekunden 300"
echo Azure Kosten-Wache im Hintergrund gestartet (Pruefung alle 5 Minuten).
echo Log-Ausgabe einsehbar unter: %~dp0azure_kosten_wache.log
