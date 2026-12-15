# Zeigt den Fortschritt des pCloud-Abgleichs live im Terminal.
# Aufruf:  pcloud_fortschritt.cmd     (oder direkt diese .ps1, optional mit -Einmal)
# Beenden: Strg + C

param(
    [switch]$Einmal
)

$ErrorActionPreference = 'Continue'
$Log = Join-Path $env:LOCALAPPDATA 'PcloudAbgleich\abgleich.log'

function Laufwerk-Finden {
    foreach ($k in @('N:\INTENSO', 'D:', 'E:', 'F:', 'G:')) {
        $pfad = Join-Path $k 'pcloud-mirror'
        if (Test-Path -LiteralPath $pfad) { return $k }
    }
    return $null
}

$start = Get-Date

while ($true) {
    if (-not $Einmal) { Clear-Host }
    $jetzt = Get-Date
    $lw = Laufwerk-Finden

    Write-Host ''
    Write-Host '  pCloud-Spiegel - Fortschritt' -ForegroundColor Cyan
    Write-Host ('  ' + ('-' * 62)) -ForegroundColor DarkGray
    Write-Host ('  Uhrzeit          ' + $jetzt.ToString('dd.MM.yyyy HH:mm:ss'))
    Write-Host ('  Laeuft seit      ' + [string]::Format('{0:dd\.hh\:mm}', $jetzt - $start))

    if ($lw) {
        Write-Host ('  Platte           ' + $lw) -ForegroundColor Green
        if ($lw -match '^[A-Za-z]:$') {
            $buchstabe = $lw.Substring(0, 1)
            $v = Get-Volume -DriveLetter $buchstabe -ErrorAction SilentlyContinue
            if ($v -and $v.Size -gt 0) {
                $belegtGB = ($v.Size - $v.SizeRemaining) / 1GB
                $freiGB   = $v.SizeRemaining / 1GB
                Write-Host ''
                Write-Host ('  Laufwerk belegt  {0,7:N1} GB  (gesamtes Laufwerk)' -f $belegtGB) -ForegroundColor Green
                Write-Host ('  Noch frei        {0,7:N1} GB' -f $freiGB)
            }
        } else {
            Write-Host '  Speicherplatz    Router-Freigabe (Spiegelgroesse siehe Letzter Bestand)' -ForegroundColor DarkGray
        }
    } else {
        Write-Host ''
        Write-Host '  Keine Platte mit pcloud-mirror gefunden (N:\INTENSO, D:-G:).' -ForegroundColor Yellow
    }

    $laeuft = (Get-Process rclone -ErrorAction SilentlyContinue | Measure-Object).Count
    Write-Host ''
    if ($laeuft -gt 0) {
        Write-Host '  Zustand          laeuft' -ForegroundColor Green
    } else {
        Write-Host '  Zustand          gestoppt (kein rclone-Prozess)' -ForegroundColor Yellow
    }

    # Fortschritt, Tempo und letzter Bestand aus dem Protokoll-Ende (ohne Vollscan)
    if (Test-Path -LiteralPath $Log) {
        $tail = @(Get-Content -LiteralPath $Log -Tail 2000 -ErrorAction SilentlyContinue)
        $grenze = $jetzt.AddSeconds(-60)
        $anzahl = 0
        foreach ($zeile in $tail) {
            if ($zeile -match '^(\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}).*Copied \(new\)') {
                $ts = [datetime]::ParseExact($Matches[1], 'yyyy/MM/dd HH:mm:ss', [System.Globalization.CultureInfo]::InvariantCulture)
                if ($ts -ge $grenze -and $ts -le $jetzt) { $anzahl++ }
            }
        }
        Write-Host ('  Tempo            {0} Dateien in den letzten 60 Sekunden' -f $anzahl)

        $statsZeile = $tail | Where-Object { $_ -match 'INFO\s*:\s+.+ETA\s+\S' } | Select-Object -Last 1
        if ($statsZeile) {
            $statsText = ($statsZeile -replace '^\S+\s+\S+\s+INFO\s*:\s+', '').Trim()
            Write-Host ('  rclone-Status    ' + $statsText) -ForegroundColor Cyan
        }

        $bestandZeile = $tail | Where-Object { $_ -match 'Bestand auf der Platte:' } | Select-Object -Last 1
        if ($bestandZeile) {
            $bestandText = ($bestandZeile -replace '^.+Bestand auf der Platte:\s*', '').Trim()
            Write-Host ('  Letzter Bestand  ' + $bestandText)
        }

        $letzte = $tail | Select-Object -Last 1
        if ($letzte) {
            $kurz = $letzte -replace '^\S+ \S+ INFO  : ', ''
            if ($kurz.Length -gt 66) { $kurz = $kurz.Substring(0, 66) }
            Write-Host ''
            Write-Host ('  Zuletzt          ' + $kurz) -ForegroundColor DarkGray
        }
    } else {
        Write-Host '  Kein Protokoll gefunden.' -ForegroundColor Yellow
    }

    if ($Einmal) { break }

    Write-Host ''
    Write-Host '  Strg + C beendet diese Anzeige (der Abgleich laeuft weiter).' -ForegroundColor DarkGray
    Start-Sleep -Seconds 10
}
