<#
Sendet die Agentenverlaeufe jeden Abend von selbst in die eigene pCloud (Issue #653).

  -Einrichten   sendet einmal sofort und meldet danach die taegliche Aufgabe an
  -Entfernen    meldet die Aufgabe ab; Paket und pCloud bleiben unveraendert

War der PC um 20:30 Uhr aus, holt Windows den Lauf nach dem naechsten Start nach.
#>
param([switch]$Einrichten, [switch]$Entfernen)
$ErrorActionPreference = 'Stop'
$name = 'Personal AI Agent - Agentenverlaeufe'
$projekt = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$python = Join-Path $projekt 'backend\.venv\Scripts\python.exe'
$pythonLeise = Join-Path $projekt 'backend\.venv\Scripts\pythonw.exe'
$skript = Join-Path $PSScriptRoot 'agentenverlaeufe_senden.py'

if ($Entfernen) {
    Unregister-ScheduledTask -TaskName $name -Confirm:$false
    Write-Host 'Taegliche Aufgabe abgemeldet.'
    exit 0
}
if (-not $Einrichten) { Write-Host 'Bitte mit -Einrichten oder -Entfernen aufrufen.'; exit 2 }

& $python -B -X utf8 $skript --schreiben
if ($LASTEXITCODE -ne 0) { Write-Host "Erster Lauf fehlgeschlagen (Exit $LASTEXITCODE). Nichts angemeldet."; exit 1 }

$aktion = New-ScheduledTaskAction -Execute $pythonLeise -Argument "-B -X utf8 `"$skript`" --schreiben" -WorkingDirectory $projekt
$zeit = New-ScheduledTaskTrigger -Daily -At '20:30'
$regeln = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
Register-ScheduledTask -TaskName $name -Action $aktion -Trigger $zeit -Settings $regeln -Force | Out-Null
Write-Host 'Fertig. Ab jetzt laeuft das jeden Abend um 20:30 Uhr.'
