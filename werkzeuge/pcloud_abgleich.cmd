@echo off
rem ============================================================================
rem  pCloud auf die Platte am Router spiegeln
rem  Ohne Schalter: gleicht jetzt ab. Der erste Lauf dauert viele Stunden.
rem  Nur schauen:      pcloud_abgleich.cmd -Trockenlauf
rem  Nachtbetrieb ein: pcloud_abgleich.cmd -AufgabeAnlegen
rem ============================================================================
setlocal
set "SKRIPT=%~dp0pcloud_abgleich.ps1"

if not exist "%SKRIPT%" (
    echo Skript nicht gefunden: %SKRIPT%
    pause
    exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%SKRIPT%" %*
if errorlevel 1 (
    echo.
    echo Der Abgleich endete mit einem Fehler. Protokoll:
    echo   %%LOCALAPPDATA%%\PcloudAbgleich\abgleich.log
    pause
)
endlocal
