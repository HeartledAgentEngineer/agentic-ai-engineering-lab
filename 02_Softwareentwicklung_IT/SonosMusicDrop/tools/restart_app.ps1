# Startet SonosMusicDrop neu: alte Instanz(en) beenden, dann über den Desktop-Starter starten.
# Filtert auf pythonw.exe aus dem Projekt-venv mit "src.main" – trifft keine anderen Python-Apps.
$projekt = Split-Path -Parent $PSScriptRoot
$alt = Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" |
    Where-Object { $_.CommandLine -like '*src.main*' -and $_.ExecutablePath -like "$projekt*" }
foreach ($p in $alt) {
    Write-Output "Beende alte Instanz PID $($p.ProcessId)"
    Stop-Process -Id $p.ProcessId -Force
}
Start-Sleep -Milliseconds 800
$vbs = Join-Path $env:USERPROFILE 'Desktop\SonosMusicDrop.vbs'
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
    CommandLine = "wscript.exe `"$vbs`""; CurrentDirectory = $projekt }
Write-Output "Neu gestartet (ReturnValue $($r.ReturnValue))"
