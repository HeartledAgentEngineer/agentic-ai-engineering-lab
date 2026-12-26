# Prueft ShotReader.ps1 ohne Bildschirm: Syntax (Parser) und erwartete Parameter,
# Funktionen und Verweise. Exit 0 = ok, Exit 1 = Befund (Meldung auf stdout).
param([string]$Datei)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
if (-not $Datei) { $Datei = Join-Path $PSScriptRoot '..\ShotReader.ps1' }
if (-not (Test-Path -LiteralPath $Datei -PathType Leaf)) { Write-Output "Datei fehlt: $Datei"; exit 1 }
$pfad = (Resolve-Path -LiteralPath $Datei).Path
$tokens = $null
$fehler = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($pfad, [ref]$tokens, [ref]$fehler)
if ($fehler -and $fehler.Count -gt 0) {
  $fehler | ForEach-Object { Write-Output ('Syntaxfehler: ' + $_.Message) }
  exit 1
}
$namen = @($ast.ParamBlock.Parameters | ForEach-Object { $_.Name.VariablePath.UserPath })
foreach ($erwartet in @('Test', 'AutoStart')) {
  if ($namen -notcontains $erwartet) { Write-Output "Parameter fehlt: -$erwartet"; exit 1 }
}
$funktionen = @($ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] }, $true) | ForEach-Object { $_.Name })
foreach ($erwartet in @('Get-FileFactor', 'Get-PlayerRate', 'Read-Image', 'Get-BildKennung', 'Test-NurBild', 'Get-AutomatikEntscheidung', 'Add-BekanntesBild', 'Write-Protokoll', 'Get-WortNorm', 'Get-WortGewicht', 'Finde-WortBereich', 'Get-WortBeiAnteil', 'Get-WortMitAnteil', 'Setze-Layout', 'Finde-PlanEintrag')) {
  if ($funktionen -notcontains $erwartet) { Write-Output "Funktion fehlt: $erwartet"; exit 1 }
}
$text = Get-Content -LiteralPath $pfad -Raw -Encoding UTF8
foreach ($erwartet in @('shotreader_tts.py', 'WMPlayer.OCX', '--stimme', 'Sadaltager', 'Erinome', 'vorbereitet.txt', 'bildPanel', 'shotreader.ico')) {
  if ($text -notlike "*$erwartet*") { Write-Output "Verweis fehlt: $erwartet"; exit 1 }
}
# Wortmarke rechnen lassen, ohne das Fenster zu starten: nur die beiden Funktionen laden.
foreach ($name in @('Get-WortGewicht', 'Get-WortMitAnteil', 'Get-WortBeiAnteil')) {
  $def = $ast.Find({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $name }, $true)
  . ([scriptblock]::Create($def.Extent.Text))
}
$probe = @([pscustomobject]@{Text='abcd'}, [pscustomobject]@{Text='efgh'})
$mitte = Get-WortMitAnteil @(0, 1) $probe 0.25
if ($mitte.Index -ne 0 -or [Math]::Abs($mitte.Anteil - 0.5) -gt 0.01) { Write-Output 'Wortanteil falsch (Mitte des ersten Worts)'; exit 1 }
$ende = Get-WortMitAnteil @(0, 1) $probe 1.0
if ($ende.Index -ne 1 -or $ende.Anteil -lt 0.99) { Write-Output 'Wortanteil falsch (Ende)'; exit 1 }
if ((Get-WortBeiAnteil @(0, 1) $probe 0.75) -ne 1) { Write-Output 'Wort falsch bei 75 Prozent'; exit 1 }
if ($null -ne (Get-WortMitAnteil @() $probe 0.5)) { Write-Output 'Leerer Abschnitt braucht keine Marke'; exit 1 }
Write-Output 'PS1 ok'
exit 0
