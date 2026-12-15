@echo off
rem ============================================================================
rem  Fortschritt des pCloud-Abgleichs live anzeigen
rem  Beenden mit Strg + C (der Abgleich selbst laeuft weiter)
rem  Einzelabruf ohne Schleife: pcloud_fortschritt.cmd -Einmal
rem ============================================================================
setlocal
set "SKRIPT=%~dp0pcloud_fortschritt.ps1"

if not exist "%SKRIPT%" (
    echo Skript nicht gefunden: %SKRIPT%
    pause
    exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%SKRIPT%" %*
set "RC=%ERRORLEVEL%"
if "%~1"=="" pause
endlocal & exit /b %RC%
