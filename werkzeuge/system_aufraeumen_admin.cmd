@echo off
rem ============================================================================
rem  System aufraeumen - Windows-Reste entfernen
rem  Doppelklick genuegt: das PowerShell-Skript holt sich die Administratorrechte
rem  selbst (UAC-Frage bestaetigen). Der Grund, warum das nicht mehr hier passiert:
rem  der Skriptpfad enthaelt Leerzeichen ("workspace agentic engineering"), und
rem  beim Weiterreichen an den erhoehten Prozess zerfiel er am 11.11.2026 in
rem  Einzelargumente - das Fenster schloss sich sofort wieder.
rem
rem  Nur anschauen (ohne Admin, ohne Loeschen):
rem    powershell -NoProfile -File ".\system_aufraeumen_admin.ps1"
rem ============================================================================
setlocal
set "SKRIPT=%~dp0system_aufraeumen_admin.ps1"

if not exist "%SKRIPT%" (
    echo Skript nicht gefunden: %SKRIPT%
    pause
    exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%SKRIPT%" -Ausfuehren
endlocal
