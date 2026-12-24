<#
.SYNOPSIS
    Azure Cost Management Monitor, Watcher & Automatische Reißleine für Personal AI Agent.
.DESCRIPTION
    - Fragt die echten Azure Month-to-Date Kosten via Azure CLI / REST ab.
    - Berechnet das verbleibende Restbudget (Basis: 160,26 € Start + 15,00 € Puffer = 175,26 € Limit).
    - Watcher-Modus (-Watcher): Prüft zyklisch die Kosten.
    - Automatische Reißleine: Regeneriert sofort die API-Keys von Azure Foundry, wenn der
      verbleibende Puffer unter die Sicherheitsschwelle (Standard: 1,00 €) fällt, um
      sofort alle Verbindungen hart zu kappen (HTTP 401).
    - Manueller Not-Aus (-Reissleine): Zieht sofort per Hand die Reißleine.
#>

param(
    [double]$AusgangsBasis = 160.26,
    [double]$ZusatzPuffer = 15.00,
    [double]$NotbremseRestSchwelle = 1.00,
    [switch]$SetAzureBudget,
    [switch]$Watcher,
    [int]$IntervallSekunden = 300,
    [switch]$Reissleine,
    [string]$AlertEmail = $env:AZURE_ALERT_EMAIL,
    [string]$ResourceGroup = "rg-ai-testing",
    [string[]]$Accounts = @("foundry-ai-testing-sw", "aif-content-test-swe"),
    [string]$LogPfad = "$PSScriptRoot\azure_kosten_wache.log"
)

$ErrorActionPreference = "Stop"

$SubscriptionId = (az account show --query id -o tsv)
if (-not $SubscriptionId) {
    Write-Error "Nicht bei Azure CLI eingeloggt. Bitte 'az login' ausführen."
    exit 1
}

$LimitGesamt = $AusgangsBasis + $ZusatzPuffer

function Invoke-Reissleine {
    param([string]$Grund = "Manuell ausgelöst")

    Write-Host "`n!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!" -ForegroundColor Red
    Write-Host "   [REISSLEINE WIRD GEZOGEN] - NOT-STOPP DER AZURE-DIENSTE" -ForegroundColor Red
    Write-Host "   Grund: $Grund" -ForegroundColor Yellow
    Write-Host "!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!" -ForegroundColor Red

    foreach ($acc in $Accounts) {
        Write-Host "-> Regeneriere Key1 & Key2 für '$acc' in '$ResourceGroup'..." -ForegroundColor Yellow
        try {
            az cognitiveservices account keys regenerate -g $ResourceGroup -n $acc --key-name Key1 --output none
            az cognitiveservices account keys regenerate -g $ResourceGroup -n $acc --key-name Key2 --output none
            Write-Host "   [OK] Keys für '$acc' erfolgreich invalidiert." -ForegroundColor Green
        } catch {
            Write-Warning "Fehler beim Regenerieren für '$acc': $_"
        }
    }

    $zeit = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    $logInhalt = @"
==================================================================
AZURE REISSLEINE AUSGELÖST - NOT-AUS ERFOLGREICH DURCHGEFÜHRT
==================================================================
Zeitpunkt:      $zeit
Grund:          $Grund
Resource-Group: $ResourceGroup
Accounts:       $($Accounts -join ', ')

Wirkung:
Alle alten API-Keys wurden sofort entwertet.
Laufende und neue Anfragen des Personal AI Agents an diese Azure-Endpunkte
werden ab sofort mit HTTP 401 Unauthorized abgelehnt.
Es können keine weiteren Kosten auf Azure Foundry anfallen.

Wiederinbetriebnahme:
Sobald ein neues Budget zur Verfügung steht, können die neuen Keys per
'az cognitiveservices account keys list -g $ResourceGroup -n foundry-ai-testing-sw'
ausgelesen und neu hinterlegt werden.
==================================================================
"@

    $logPfad = "$PSScriptRoot\..\REISSLEINE_AUSGELOEST.txt"
    $logInhalt | Set-Content -Path $logPfad -Encoding UTF8
    Write-Host "`nNotfall-Protokoll abgelegt unter:" -ForegroundColor Cyan
    Write-Host "  $logPfad" -ForegroundColor White
    Write-Host "`nVERBINDUNGEN SOFORT GEKAPPT. KOSTEN GESTOPPT." -ForegroundColor Red
}

# Manueller Not-Aus
if ($Reissleine) {
    Invoke-Reissleine -Grund "Manueller Not-Aus per CLI-Befehl (-Reissleine)"
    exit 0
}

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "   AZURE COST MONITOR, WATCHER & REISSLEINE" -ForegroundColor Cyan
Write-Host "   Subscription: $SubscriptionId" -ForegroundColor DarkGray
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Azure Budget in Azure anlegen (falls gewünscht)
if ($SetAzureBudget) {
    Write-Host "`n[Setup] Richte Azure Consumption Budget ein ($LimitGesamt EUR)..." -ForegroundColor Yellow
    $startDate = (Get-Date -Day 1).ToString("yyyy-MM-01T00:00:00Z")
    $endDate = (Get-Date -Day 1).AddYears(1).ToString("yyyy-MM-01T00:00:00Z")

    $budgetPayload = @{
        properties = @{
            category = "Cost"
            amount = [Math]::Round($LimitGesamt, 2)
            timeGrain = "Monthly"
            timePeriod = @{
                startDate = $startDate
                endDate = $endDate
            }
            notifications = @{
                "Warnung_95_Prozent" = @{
                    enabled = $true
                    operator = "GreaterThanOrEqualTo"
                    threshold = 95
                    contactEmails = @($AlertEmail)
                    thresholdType = "Actual"
                }
                "Limit_100_Prozent" = @{
                    enabled = $true
                    operator = "GreaterThanOrEqualTo"
                    threshold = 100
                    contactEmails = @($AlertEmail)
                    thresholdType = "Actual"
                }
            }
        }
    } | ConvertTo-Json -Depth 6

    $budgetPath = "$env:TEMP\azure_budget_put.json"
    $budgetPayload | Set-Content -Path $budgetPath -Encoding UTF8

    try {
        az rest --method put `
            --uri "https://management.azure.com/subscriptions/$SubscriptionId/providers/Microsoft.Consumption/budgets/RestBudget15Euro?api-version=2023-11-01" `
            --headers "Content-Type=application/json" `
            --body "@$budgetPath" | Out-Null
        Write-Host "-> Azure Budget 'RestBudget15Euro' erfolgreich in Azure angelegt!" -ForegroundColor Green
        Write-Host "   Alerts werden bei 95% (~166,50 €) und 100% (175,26 €) an $AlertEmail gesendet." -ForegroundColor Green
    } catch {
        Write-Warning "Fehler beim Anlegen des Budgets: $_"
    }
}

function Query-CostData {
    $queryPayload = @{
        type = "Usage"
        timeframe = "MonthToDate"
        dataset = @{
            granularity = "None"
            aggregation = @{
                totalCost = @{
                    name = "PreTaxCost"
                    function = "Sum"
                }
            }
            grouping = @(
                @{
                    type = "Dimension"
                    name = "ServiceName"
                }
            )
        }
    } | ConvertTo-Json -Depth 5

    $tempQuery = "$env:TEMP\cost_live_query.json"
    $queryPayload | Set-Content -Path $tempQuery -Encoding UTF8

    for ($versuch = 1; $versuch -le 3; $versuch++) {
        $resultRaw = az rest --method post `
            --uri "https://management.azure.com/subscriptions/$SubscriptionId/providers/Microsoft.CostManagement/query?api-version=2023-11-01" `
            --headers "Content-Type=application/json" `
            --body "@$tempQuery" 2>&1

        if ($LASTEXITCODE -eq 0) {
            $parsed = $resultRaw | ConvertFrom-Json
            if ($parsed.properties) {
                return $parsed
            }
        }

        if ($resultRaw -match "429|Too Many Requests") {
            if ($versuch -lt 3) {
                Write-Host "  (Azure Cost API Rate-Limit aktiv. Warte 20s vor Wiederholung $versuch/3...)" -ForegroundColor DarkGray
                Start-Sleep -Seconds 20
                continue
            }
        }
        throw "Azure Cost API Abfrage fehlgeschlagen: $resultRaw"
    }
}

function Show-CostReport {
    param($Result)

    $rows = $Result.properties.rows
    $totalCost = 0.0

    Write-Host "`nAufschlüsselung nach Service:" -ForegroundColor Gray
    foreach ($row in $rows) {
        $cost = [double]$row[0]
        $service = [string]$row[1]
        $currency = [string]$row[2]
        $totalCost += $cost
        if ($cost -gt 0.001) {
            Write-Host ("  - {0,-25} : {1,8:N2} {2}" -f $service, $cost, $currency) -ForegroundColor White
        }
    }

    $verbrauchtVomPuffer = [Math]::Max(0.0, $totalCost - $AusgangsBasis)
    $verbleibendVomPuffer = $ZusatzPuffer - $verbrauchtVomPuffer

    Write-Host "----------------------------------------------------------" -ForegroundColor DarkGray
    Write-Host ("Aktuelle Gesamtkosten:     {0,8:N2} EUR" -f $totalCost) -ForegroundColor Cyan
    Write-Host ("Ausgangsbasis (bisher):    {0,8:N2} EUR" -f $AusgangsBasis) -ForegroundColor Gray
    Write-Host ("Verfügbarer 15€-Puffer:    {0,8:N2} EUR" -f $ZusatzPuffer) -ForegroundColor Gray
    Write-Host ("Aus Puffer verbraucht:     {0,8:N2} EUR" -f $verbrauchtVomPuffer) -ForegroundColor White
    Write-Host ("Notbremsen-Schwelle:       {0,8:N2} EUR Restpuffer (Reißleine bei >= {1:N2} EUR Gesamtkosten)" -f $NotbremseRestSchwelle, ($LimitGesamt - $NotbremseRestSchwelle)) -ForegroundColor DarkGray

    return [PSCustomObject]@{
        TotalCost = $totalCost
        VerbrauchtVomPuffer = $verbrauchtVomPuffer
        VerbleibendVomPuffer = $verbleibendVomPuffer
    }
}

# Watcher-Schleife
if ($Watcher) {
    Write-Host "`n[WATCHER-MODUS AKTIV]" -ForegroundColor Green
    Write-Host "Prüfintervall: alle $IntervallSekunden Sekunden. Drücke [Strg+C] zum Beenden." -ForegroundColor Gray
    Write-Host "Sicherheits-Reißleine zieht automatisch bei Restpuffer <= $NotbremseRestSchwelle EUR." -ForegroundColor Yellow
    Write-Host "Log-Datei: $LogPfad`n" -ForegroundColor DarkGray

    $startMsg = "[$((Get-Date).ToString('yyyy-MM-dd HH:mm:ss'))] Watcher gestartet (Intervall: ${IntervallSekunden}s, Reißleine-Schwelle: ${NotbremseRestSchwelle} EUR Restpuffer, Gesamtlimit: ${LimitGesamt} EUR)."
    Add-Content -Path $LogPfad -Value $startMsg -Encoding UTF8

    while ($true) {
        $zeitpunkt = (Get-Date).ToString("HH:mm:ss")
        Write-Host "[$zeitpunkt] Prüfe Azure-Kosten..." -NoNewline -ForegroundColor Cyan
        try {
            $res = Query-CostData
            $rows = $res.properties.rows
            $total = 0.0
            foreach ($r in $rows) { $total += [double]$r[0] }
            $pufferVerbraucht = [Math]::Max(0.0, $total - $AusgangsBasis)
            $pufferRest = $ZusatzPuffer - $pufferVerbraucht

            Write-Host (" Total: {0:N2} EUR | Restpuffer: {1:N2} EUR" -f $total, $pufferRest) -ForegroundColor White

            $logZeile = "[$((Get-Date).ToString('yyyy-MM-dd HH:mm:ss'))] Status: OK | Gesamtkosten: $($total.ToString('N2')) EUR | Verbleibender Puffer: $($pufferRest.ToString('N2')) EUR"
            Add-Content -Path $LogPfad -Value $logZeile -Encoding UTF8

            if ($pufferRest -le $NotbremseRestSchwelle) {
                $alarmGrund = "Automatischer Schwellwert erreicht: Restpuffer nur noch $($pufferRest.ToString('N2')) EUR (Gesamtkosten: $($total.ToString('N2')) EUR >= Schwelle $($LimitGesamt - $NotbremseRestSchwelle) EUR)"
                Add-Content -Path $LogPfad -Value "[$((Get-Date).ToString('yyyy-MM-dd HH:mm:ss'))] ALARM: $alarmGrund" -Encoding UTF8
                Invoke-Reissleine -Grund $alarmGrund
                break
            }
        } catch {
            Write-Warning "Fehler bei der Abfrage: $_"
            Add-Content -Path $LogPfad -Value "[$((Get-Date).ToString('yyyy-MM-dd HH:mm:ss'))] FEHLER bei Abfrage: $_" -Encoding UTF8
        }

        Start-Sleep -Seconds $IntervallSekunden
    }
    exit 0
}

# Einmalige Status-Abfrage
Write-Host "`n[Live-Abfrage] Rufe aktuelle Monatskosten von Azure Cost Management ab..." -ForegroundColor Cyan
try {
    $res = Query-CostData
    if ($res -and $res.properties) {
        $status = Show-CostReport -Result $res

        if ($status.VerbleibendVomPuffer -le $NotbremseRestSchwelle) {
            Write-Host "`n[KRITISCH] Restpuffer liegt unter der Sicherheitsschwelle ($NotbremseRestSchwelle EUR)!" -ForegroundColor Red
            Write-Host "Soll die Reißleine JETZT gezogen werden? Führen Sie aus:" -ForegroundColor Yellow
            Write-Host "  pwsh `"$PSCommandPath`" -Reissleine" -ForegroundColor White
        } elseif ($status.VerbleibendVomPuffer -lt 3.00) {
            Write-Host ("`n[WARNUNG] Nur noch {0:N2} EUR Puffer verbleibend!" -f $status.VerbleibendVomPuffer) -ForegroundColor Yellow
        } else {
            Write-Host ("`n[GRÜNER BEREICH] Noch {0:N2} EUR Puffer verfügbar." -f $status.VerbleibendVomPuffer) -ForegroundColor Green
            Write-Host "Mit DeepSeek V4.1 Flash (ca. 0,14$/1M Tokens) reicht das für viele Millionen Tokens." -ForegroundColor DarkGray
        }
    }
} catch {
    Write-Warning "Abfrage fehlgeschlagen: $_"
}
Write-Host "==========================================================" -ForegroundColor Cyan
