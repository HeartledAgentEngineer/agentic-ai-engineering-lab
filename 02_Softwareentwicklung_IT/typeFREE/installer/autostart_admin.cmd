@echo off
setlocal
set "ERRORLEVEL="
title typeFREE Autostart einrichten
chcp 65001 >nul

REM Admin-Check und Erhöhung
openfiles >nul 2>&1
if errorlevel 1 goto :elevate
goto :after_elevate

:elevate
echo Starte als Administrator neu ...
set "SELF=%~f0"
powershell -NoProfile -Command "$ErrorActionPreference = 'Stop'; $q = [char]34; try { $p = Start-Process cmd -Wait -PassThru -ArgumentList ('/c ' + $q + $q + $env:SELF + $q + $q) -Verb RunAs; if ($null -eq $p) { exit 1 }; exit $p.ExitCode } catch { exit 1 }"
if errorlevel 1 exit /b 1
exit /b 0

:after_elevate

set "EXE=%~dp0typeFREE.exe"
if exist "%EXE%" goto :exe_ready
for %%I in ("%~dp0..") do set "TYPEFREE_DIR=%%~fI"
set "EXE=%TYPEFREE_DIR%\dist\typeFREE.exe"
:exe_ready

echo ============================================
echo   typeFREE Autostart einrichten
echo ============================================
echo.
echo EXE: "%EXE%"
echo.

if not exist "%EXE%" goto :missing_exe
goto :create_tasks

:missing_exe
echo FEHLER: EXE nicht gefunden: "%EXE%"
echo Bitte zuerst bauen oder den Installationsordner pruefen.
pause
exit /b 1

:create_tasks
set "FAILED=0"

echo [1/2] Erstelle 'typeFREE' (Start bei Anmeldung) ...
schtasks /Create /SC ONLOGON /TN "typeFREE" /TR "'%EXE%' --autostart" /RL HIGHEST /F /IT
if errorlevel 1 goto :task1_fail
echo OK
goto :task1_done
:task1_fail
echo FEHLER!
set "FAILED=1"
:task1_done
echo.

echo [2/2] Erstelle 'typeFREE-Aufwachen' (Start beim Aufwachen) ...
schtasks /Create /SC ONEVENT /EC System /MO "*[System[Provider[@Name='Microsoft-Windows-Kernel-Power'] and EventID=107]]" /TN "typeFREE-Aufwachen" /TR "'%EXE%' --autostart" /RL HIGHEST /F /IT
if errorlevel 1 goto :task2_fail
echo OK
goto :task2_done
:task2_fail
echo FEHLER!
set "FAILED=1"
:task2_done
echo.

echo ============================================
echo   Pruefe erstellte Aufgaben ...
echo ============================================
echo.
schtasks /Query /TN "typeFREE" /FO LIST /V
echo.
schtasks /Query /TN "typeFREE-Aufwachen" /FO LIST /V

echo.
if "%FAILED%"=="1" goto :failed_tasks
echo Fertig! Die Aufgaben werden nach dem naechsten Neustart wirksam.
echo.
pause
exit /b 0

:failed_tasks
echo FEHLER: Mindestens eine Aufgabe konnte nicht eingerichtet werden.
echo.
pause
exit /b 1
