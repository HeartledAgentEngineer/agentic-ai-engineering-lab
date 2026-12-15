<#
.SYNOPSIS
  System aufraeumen (Administrator): Windows-Reste, Update-Cache, WinSxS, Ruhezustand.

.DESCRIPTION
  Ohne Schalter passiert nichts. Das Skript zeigt nur, was es entfernen wuerde
  und wie gross die Brocken sind (Trockenlauf, auch ohne Administrator nutzbar).

  Mit -Ausfuehren werden die Windows-Reste entfernt:
    1. C:\Windows\Temp                (temporaere Dateien der Programme)
    2. Windows-Update-Cache           (C:\Windows\SoftwareDistribution\Download)
    3. Update-Reste                   (C:\$WinREAgent, C:\$SysReset)
    4. Protokolle + Vorschau          (C:\Windows\Logs, C:\Windows\Prefetch)
    5. Papierkorb
    6. Liefer-Optimierung             (Delivery Optimization)

  Mit -MitDism zusaetzlich WinSxS bereinigen
    (DISM /Online /Cleanup-Image /StartComponentCleanup).
    Mit -DismResetBase zusaetzlich /ResetBase. ACHTUNG: /ResetBase macht
    bereits installierte Updates unwiderruflich - danach laesst sich kein
    Windows-Update mehr zuruecknehmen. Dauert 10 bis 30 Minuten.

  Mit -MitRuhezustand zusaetzlich den Ruhezustand abschalten (powercfg /h off).
    Danach gibt es kein Energie sparen (Hibernate) mehr, und der Schnellstart
    ist aus. Spart rund 6,8 GB (hiberfil.sys). Rueckgaengig: powercfg /h on.

  Alles wird protokolliert: %LOCALAPPDATA%\SystemAufraeumen\protokoll.csv
  (Zeit, Aktion, frei gewordene MB, Exit-Code).

.PARAMETER Ausfuehren
  Wirklich loeschen. Ohne diesen Schalter wird nur angezeigt.

.PARAMETER MitDism
  Zusaetzlich WinSxS bereinigen (StartComponentCleanup).

.PARAMETER DismResetBase
  Wie -MitDism, aber zusaetzlich /ResetBase. Unwiderruflich.

.PARAMETER MitRuhezustand
  Zusaetzlich Ruhezustand abschalten (gibt hiberfil.sys frei).

.EXAMPLE
  # Nur ansehen (kein Administrator noetig):
  & ".\werkzeuge\system_aufraeumen_admin.ps1"

.EXAMPLE
  # Als Administrator ausfuehren:
  & ".\werkzeuge\system_aufraeumen_admin.ps1" -Ausfuehren

.EXAMPLE
  # Mit WinSxS und Ruhezustand:
  & ".\werkzeuge\system_aufraeumen_admin.ps1" -Ausfuehren -MitDism -MitRuhezustand
#>
param(
    [switch]$Ausfuehren,
    [switch]$MitDism,
    [switch]$DismResetBase,
    [switch]$MitRuhezustand
)

$ErrorActionPreference = 'Continue'

# ── Selbst mit Administratorrechten neu starten ──────────────────────────────
# Beim Doppelklick auf die .cmd fehlen die Rechte. Statt den Starter mit einem
# Pfad herumzureichen, der Leerzeichen enthaelt (das ging am 11.11.2026 schief:
# der Pfad zerfiel in Einzelargumente, das Fenster schloss sich sofort), startet
# sich das Skript selbst erhoeht neu. Der Pfad wird dabei in Anfuehrungszeichen
# in EINEN Argument-String gesetzt - so bleibt er zusammen.
$SkriptPfad = $MyInvocation.MyCommand.Path
$LaeuftErhoeht = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

if ($Ausfuehren -and -not $LaeuftErhoeht) {
    $argumente = '-NoExit -NoProfile -ExecutionPolicy Bypass -File "' + $SkriptPfad + '" -Ausfuehren'
    if ($MitDism)       { $argumente += ' -MitDism' }
    if ($DismResetBase) { $argumente += ' -DismResetBase' }
    if ($MitRuhezustand){ $argumente += ' -MitRuhezustand' }
    Write-Host ''
    Write-Host '  Startet mit Administratorrechten neu - bitte die UAC-Frage bestaetigen.' -ForegroundColor Yellow
    Write-Host ''
    Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList $argumente
    exit
}

$Ablage = Join-Path $env:LOCALAPPDATA 'SystemAufraeumen'
if (-not (Test-Path -LiteralPath $Ablage)) { New-Item -ItemType Directory -Path $Ablage -Force | Out-Null }
$Protokoll = Join-Path $Ablage 'protokoll.csv'

$IstAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

function Get-FreiGB {
    [math]::Round((Get-PSDrive C).Free / 1GB, 2)
}

function Get-GroesseGB {
    param([string]$Pfad)
    if (-not (Test-Path -LiteralPath $Pfad)) { return 0 }
    $sum = (Get-ChildItem -LiteralPath $Pfad -Recurse -Force -File -ErrorAction SilentlyContinue |
            Measure-Object Length -Sum).Sum
    if ($null -eq $sum) { return 0 }
    [math]::Round($sum / 1GB, 2)
}

function Write-Protokoll {
    param([string]$Aktion, [double]$MB, [string]$Ergebnis)
    $Zeile = '{0};{1};{2};{3}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Aktion, $MB, $Ergebnis
    Add-Content -LiteralPath $Protokoll -Value $Zeile -Encoding UTF8
}

# ── Die Ziele ────────────────────────────────────────────────────────────────

$Ziele = @(
    [pscustomobject]@{ Name = 'Windows-Temp';            Pfad = 'C:\Windows\Temp';                              Art = 'Ordner' },
    [pscustomobject]@{ Name = 'Update-Cache';            Pfad = 'C:\Windows\SoftwareDistribution\Download';     Art = 'Dienst' },
    [pscustomobject]@{ Name = 'Update-Rest WinRE';       Pfad = 'C:\$WinREAgent';                               Art = 'Ordner' },
    [pscustomobject]@{ Name = 'Update-Rest SysReset';    Pfad = 'C:\$SysReset';                                 Art = 'Ordner' },
    [pscustomobject]@{ Name = 'Windows-Protokolle';      Pfad = 'C:\Windows\Logs';                              Art = 'Ordner' },
    [pscustomobject]@{ Name = 'Vorschau-Cache';          Pfad = 'C:\Windows\Prefetch';                          Art = 'Ordner' },
    [pscustomobject]@{ Name = 'Papierkorb';              Pfad = $null;                                          Art = 'Papierkorb' },
    [pscustomobject]@{ Name = 'Liefer-Optimierung';      Pfad = $null;                                          Art = 'DeliveryOptimization' }
)

Write-Host ''
Write-Host '  System aufraeumen - Windows-Reste' -ForegroundColor Cyan
Write-Host '  ---------------------------------' -ForegroundColor DarkGray
Write-Host ("  Administrator: {0}" -f $(if ($IstAdmin) { 'ja' } else { 'nein' }))
Write-Host ("  Frei auf C:   {0} GB" -f (Get-FreiGB))
Write-Host ''

if (-not $IstAdmin) {
    Write-Host '  Hinweis: Ohne Administratorrechte laesst sich kaum etwas loeschen.' -ForegroundColor Yellow
    Write-Host '  PowerShell als Administrator starten, dann erneut aufrufen.' -ForegroundColor Yellow
    Write-Host ''
}

Write-Host '  Was ansteht:' -ForegroundColor Cyan
foreach ($z in $Ziele) {
    if ($z.Art -eq 'Ordner') {
        $gb = Get-GroesseGB $z.Pfad
        Write-Host ('    {0,-24} {1,8:N2} GB   {2}' -f $z.Name, $gb, $z.Pfad)
    } else {
        Write-Host ('    {0,-24} {1,8}      {2}' -f $z.Name, '', $z.Art)
    }
}
if ($MitDism) {
    Write-Host ('    {0,-24} {1,8}      WinSxS (DISM{2})' -f 'WinSxS bereinigen', '', $(if ($DismResetBase) { ' + ResetBase' } else { '' }))
}
if ($MitRuhezustand) {
    $hib = if (Test-Path -LiteralPath 'C:\hiberfil.sys') { [math]::Round((Get-Item -LiteralPath 'C:\hiberfil.sys' -Force).Length / 1GB, 2) } else { 0 }
    Write-Host ('    {0,-24} {1,8:N2} GB   powercfg /h off' -f 'Ruhezustand abschalten', $hib)
}
Write-Host ''

if (-not $Ausfuehren) {
    Write-Host '  Trockenlauf - es wurde nichts geloescht.' -ForegroundColor DarkGray
    Write-Host '  Zum Ausfuehren:  -Ausfuehren  anhaengen.' -ForegroundColor DarkGray
    Write-Host ''
    return
}

if (-not $IstAdmin) {
    Write-Host '  Abbruch: Zum Loeschen werden Administratorrechte gebraucht.' -ForegroundColor Red
    return
}

$Start = Get-FreiGB
Write-Host '  Es wird geloescht. Das kann einige Minuten dauern.' -ForegroundColor Yellow
Write-Host ''

# 1-6: Ordner und Caches
foreach ($z in $Ziele) {
    $vorher = Get-FreiGB
    $ergebnis = 'ok'
    switch ($z.Art) {
        'Ordner' {
            Write-Host ('    {0} ...' -f $z.Name)
            if (Test-Path -LiteralPath $z.Pfad) {
                Get-ChildItem -LiteralPath $z.Pfad -Force -ErrorAction SilentlyContinue | ForEach-Object {
                    Remove-Item -LiteralPath $_.FullName -Recurse -Force -ErrorAction SilentlyContinue
                }
                # Bei Windows-Temp und Prefetch den Ordner selbst behalten.
                if ($z.Pfad -notin @('C:\Windows\Temp', 'C:\Windows\Prefetch')) {
                    Remove-Item -LiteralPath $z.Pfad -Recurse -Force -ErrorAction SilentlyContinue
                }
            }
        }
        'Dienst' {
            Write-Host ('    {0} (Dienst stoppen, loeschen, starten) ...' -f $z.Name)
            $dienst = 'wuauserv'
            Stop-Service -Name $dienst -Force -ErrorAction SilentlyContinue
            Start-Sleep -Seconds 2
            if (Test-Path -LiteralPath $z.Pfad) {
                Get-ChildItem -LiteralPath $z.Pfad -Force -ErrorAction SilentlyContinue | ForEach-Object {
                    Remove-Item -LiteralPath $_.FullName -Recurse -Force -ErrorAction SilentlyContinue
                }
            }
            Start-Service -Name $dienst -ErrorAction SilentlyContinue
        }
        'Papierkorb' {
            Write-Host ('    {0} ...' -f $z.Name)
            Clear-RecycleBin -Force -ErrorAction SilentlyContinue
        }
        'DeliveryOptimization' {
            Write-Host ('    {0} ...' -f $z.Name)
            try { Delete-DeliveryOptimizationCache -Force -ErrorAction Stop } catch { $ergebnis = 'uebersprungen' }
        }
    }
    $frei = [math]::Round((Get-FreiGB) - $vorher, 2)
    Write-Protokoll -Aktion $z.Name -MB ($frei * 1024) -Ergebnis $ergebnis
    Write-Host ('      -> {0,7:N2} GB frei' -f $frei) -ForegroundColor Green
}

# 7: WinSxS
if ($MitDism) {
    $vorher = Get-FreiGB
    Write-Host '    WinSxS bereinigen (DISM) - das dauert ...'
    $dismArgs = @('/Online', '/Cleanup-Image', '/StartComponentCleanup')
    if ($DismResetBase) { $dismArgs += '/ResetBase' }
    # Ausgabe mitschreiben: ohne sie ist bei einem Fehlercode nicht zu sehen,
    # woran es lag (am 12.11.2026 lief DISM auf 0x800F0806 und die Meldung war weg).
    $dismAusgabe = & Dism.exe @dismArgs 2>&1
    $code = $LASTEXITCODE
    $dismAusgabe | Where-Object { $_ -match '\S' } | Select-Object -Last 12 | ForEach-Object {
        Write-Log ('    DISM: ' + $_.ToString().Trim())
    }
    $frei = [math]::Round((Get-FreiGB) - $vorher, 2)
    Write-Protokoll -Aktion 'WinSxS (DISM)' -MB ($frei * 1024) -Ergebnis ("Exit $code")
    Write-Host ('      -> {0,7:N2} GB frei (Exit {1})' -f $frei, $code) -ForegroundColor Green
}

# 8: Ruhezustand
if ($MitRuhezustand) {
    $vorher = Get-FreiGB
    Write-Host '    Ruhezustand abschalten (powercfg /h off) ...'
    & powercfg.exe /h off
    $frei = [math]::Round((Get-FreiGB) - $vorher, 2)
    Write-Protokoll -Aktion 'Ruhezustand aus' -MB ($frei * 1024) -Ergebnis 'ok'
    Write-Host ('      -> {0,7:N2} GB frei' -f $frei) -ForegroundColor Green
    Write-Host '      Rueckgaengig: powercfg /h on' -ForegroundColor DarkGray
}

$Ende = Get-FreiGB
Write-Host ''
Write-Host ('  Fertig. Frei vorher: {0} GB, jetzt: {1} GB (dazu {2} GB)' -f $Start, $Ende, [math]::Round($Ende - $Start, 2)) -ForegroundColor Cyan
Write-Host ('  Protokoll: {0}' -f $Protokoll) -ForegroundColor DarkGray
Write-Host ''
