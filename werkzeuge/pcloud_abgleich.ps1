<#
.SYNOPSIS
  pCloud auf die Platte am Router spiegeln (rclone-Abgleich).

.DESCRIPTION
  Spiegelt den kompletten pCloud-Bestand auf die USB-Platte der FRITZ!Box
  (N:\INTENSO\pcloud-mirror). Gedacht als autarke zweite Kopie: faellt die
  pCloud aus oder ist nicht erreichbar, liegt alles auf der Platte, die sich
  vom Router abstecken laesst.

  Ablauf je Lauf:
    1. Pruefen: rclone da? NAS erreichbar? pCloud erreichbar?
    2. rclone sync pcloud: -> N:\INTENSO\pcloud-mirror
    3. Geloeschte und geaenderte Dateien wandern nach N:\INTENSO\_papierkorb\<Datum>
       statt zu verschwinden (Schutz vor versehentlichem Loeschen).
    4. Ergebnis ins Protokoll: %LOCALAPPDATA%\PcloudAbgleich\abgleich.log

  Wiederaufnahme: rclone setzt nach einem Abbruch genau dort fort. Ein
  naechtlicher Lauf ueber mehrere Stunden ist ausdruecklich vorgesehen.

.PARAMETER Trockenlauf
  Nur anzeigen, was uebertragen wuerde. Es wird nichts geschrieben.

.PARAMETER NurPruefen
  Nur die drei Erreichbarkeitspruefungen, kein Abgleich.

.PARAMETER AufgabeAnlegen
  Legt die taegliche Aufgabe in der Windows-Aufgabenplanung an (03:00 Uhr,
  verpasste Laeufe werden nachgeholt). Braucht keine Administratorrechte.

.PARAMETER AufgabeEntfernen
  Entfernt die Aufgabe wieder.

.PARAMETER Uhrzeit
  Uhrzeit fuer -AufgabeAnlegen, Standard 03:00.

.EXAMPLE
  # Nur schauen, was passieren wuerde:
  & ".\werkzeuge\pcloud_abgleich.ps1" -Trockenlauf

.EXAMPLE
  # Jetzt abgleichen:
  & ".\werkzeuge\pcloud_abgleich.ps1"

.EXAMPLE
  # Nachtbetrieb einrichten:
  & ".\werkzeuge\pcloud_abgleich.ps1" -AufgabeAnlegen
#>
param(
    [switch]$Trockenlauf,
    [switch]$NurPruefen,
    [switch]$AufgabeAnlegen,
    [switch]$AufgabeEntfernen,
    [string]$Uhrzeit = '03:00',
    # Laufwerk der Platte. 'auto' sucht selbst: erst am Router (N:/INTENSO),
    # dann direkt am PC (D:/, E:/, F:/, G:/). Erkannt wird die Platte am
    # Ordner 'pcloud-mirror'. Feste Angabe moeglich, z. B. 'D:/'.
    [string]$Laufwerk = 'auto'
)

$ErrorActionPreference = 'Continue'

$AufgabeName = 'pCloud-Abgleich'
$Rclone      = Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links\rclone.exe'
$Quelle      = 'pcloud:'
# $Ziel, $ZielLokal und $Papierkorb werden nach der Laufwerkssuche gesetzt (s. u.).
$LogOrdner   = Join-Path $env:LOCALAPPDATA 'PcloudAbgleich'
$LogDatei    = Join-Path $LogOrdner 'abgleich.log'
$SkriptPfad  = $MyInvocation.MyCommand.Path

if (-not (Test-Path -LiteralPath $LogOrdner)) { New-Item -ItemType Directory -Path $LogOrdner -Force | Out-Null }

function Write-Log {
    param([string]$Text)
    $Zeile = '{0}  {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Text
    Write-Host $Zeile
    Add-Content -LiteralPath $LogDatei -Value $Zeile -Encoding UTF8
}

# ── Aufgabe in der Aufgabenplanung ───────────────────────────────────────────

if ($AufgabeEntfernen) {
    $vorhanden = Get-ScheduledTask -TaskName $AufgabeName -ErrorAction SilentlyContinue
    if ($vorhanden) {
        Unregister-ScheduledTask -TaskName $AufgabeName -Confirm:$false
        Write-Log "Aufgabe '$AufgabeName' entfernt."
    } else {
        Write-Log "Aufgabe '$AufgabeName' war nicht vorhanden."
    }
    return
}

if ($AufgabeAnlegen) {
    $aktion = New-ScheduledTaskAction -Execute 'powershell.exe' `
        -Argument ('-NoProfile -ExecutionPolicy Bypass -File "{0}"' -f $SkriptPfad)
    # Zwei Ausloeser: taeglich nachts UND bei der Anmeldung. So laeuft der
    # Abgleich nach jedem Neustart von selbst weiter, statt bis 03:00 zu warten.
    $taeglich = New-ScheduledTaskTrigger -Daily -At $Uhrzeit
    $anmeldung = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
    $anmeldung.Delay = 'PT5M'
    $ausloeser = @($taeglich, $anmeldung)
    $einstellungen = New-ScheduledTaskSettingsSet `
        -StartWhenAvailable `
        -DontStopOnIdleEnd `
        -ExecutionTimeLimit (New-TimeSpan -Hours 12) `
        -MultipleInstances IgnoreNew `
        -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries
    Register-ScheduledTask -TaskName $AufgabeName -Action $aktion -Trigger $ausloeser `
        -Settings $einstellungen -Description 'Spiegelt die pCloud auf die Platte am Router.' -Force | Out-Null
    Write-Log "Aufgabe '$AufgabeName' angelegt: taeglich $Uhrzeit und bei der Anmeldung, verpasste Laeufe werden nachgeholt."
    return
}

# ── Vorpruefungen ────────────────────────────────────────────────────────────

Write-Log '--- Abgleich startet ---'

if (-not (Test-Path -LiteralPath $Rclone)) {
    Write-Log "ABBRUCH: rclone nicht gefunden ($Rclone)"
    Write-Log "Nachinstallieren: winget install --id Rclone.Rclone"
    exit 2
}

# Laufwerk suchen, wenn 'auto': erst am Router, dann direkt am PC.
if ($Laufwerk -eq 'auto') {
    $gefunden = $null
    foreach ($k in @('N:/INTENSO', 'D:/', 'E:/', 'F:/', 'G:/')) {
        $kLokal = $k -replace '/', '\'
        if ((Test-Path -LiteralPath $kLokal) -and
            (Test-Path -LiteralPath (Join-Path $kLokal 'pcloud-mirror'))) {
            $gefunden = $k
            break
        }
    }
    if (-not $gefunden) {
        Write-Log 'ABBRUCH: Keine Platte mit dem Ordner pcloud-mirror gefunden - weder am Router noch am PC. Fuer einen Erstlauf auf neuer Platte: -Laufwerk angeben (z. B. -Laufwerk "N:/INTENSO" oder -Laufwerk "D:/").'
        exit 3
    }
    $Laufwerk = $gefunden
    Write-Log ('Platte gefunden: {0}' -f $Laufwerk)
}

$Basis      = ($Laufwerk -replace '\\', '/').TrimEnd('/')
$BasisLokal = $Basis -replace '/', '\'
if ($BasisLokal -match '^[A-Za-z]:$') { $BasisLokal = $BasisLokal + '\' }

if (-not (Test-Path -LiteralPath $BasisLokal)) {
    Write-Log ('ABBRUCH: Laufwerk/Basisordner nicht erreichbar ({0} fehlt).' -f $BasisLokal)
    exit 3
}

$Ziel       = ($Basis + '/pcloud-mirror')
$ZielLokal  = $Ziel -replace '/', '\'
$Papierkorb = ($Basis + '/_papierkorb/' + (Get-Date -Format 'yyyy-MM-dd'))

$konto = & $Rclone about $Quelle 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Log 'ABBRUCH: pCloud nicht erreichbar.'
    Write-Log ($konto -join ' ')
    exit 4
}
$belegt = ($konto | Select-String -Pattern '^Used:' | Select-Object -First 1).Line
Write-Log ("pCloud erreichbar. {0}" -f $belegt)

if ($NurPruefen) {
    Write-Log 'Nur-Pruefung beendet.'
    return
}

# ── Abgleich ─────────────────────────────────────────────────────────────────

$argumente = @(
    'sync', $Quelle, $Ziel,
    '--create-empty-src-dirs',
    '--exclude', 'System Volume Information/**',
    '--backup-dir', $Papierkorb,
    '--transfers', '16',
    '--checkers', '16',
    '--retries', '5',
    '--low-level-retries', '20',
    '--stats', '60s',
    '--stats-one-line',
    '--log-file', $LogDatei,
    '--log-level', 'INFO'
)
if ($Trockenlauf) { $argumente += '--dry-run'; Write-Log 'TROCKENLAUF - es wird nichts geschrieben.' }

Write-Log ('Ziel: {0}' -f $Ziel)
Write-Log ('Papierkorb fuer Aenderungen: {0}' -f $Papierkorb)

$uhrStart = Get-Date
& $Rclone @argumente
$code = $LASTEXITCODE
$dauer = (Get-Date) - $uhrStart

Write-Log ('rclone beendet mit Code {0} nach {1:hh\:mm\:ss}' -f $code, $dauer)
if (Test-Path -LiteralPath $ZielLokal) {
    $groesse = & $Rclone size $Ziel 2>&1 | Select-Object -Last 2
    Write-Log ('Bestand auf der Platte: {0}' -f (($groesse -join ' | ') -replace '\s+', ' '))
}
Write-Log '--- Abgleich fertig ---'
exit $code
