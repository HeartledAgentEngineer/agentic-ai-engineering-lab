# Baut das ShotReader-Icon (shotreader.ico) neu: dunkle Karte, weisse Seite, eine gelb
# markierte Zeile - dieselbe Marke wie im Fenster. Mehrere Groessen in einer Datei,
# damit Taskleiste, Titelleiste und Verknuepfung scharf bleiben.
param([string]$Ziel)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
if (-not $Ziel) { $Ziel = Join-Path (Split-Path $PSScriptRoot -Parent) 'shotreader.ico' }

function New-Bild([int]$groesse) {
  $n=$groesse*4
  $bmp=New-Object System.Drawing.Bitmap($n,$n)
  $g=[System.Drawing.Graphics]::FromImage($bmp)
  $g.SmoothingMode=[System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
  $g.Clear([System.Drawing.Color]::Transparent)
  # Karte
  $r=[int]($n*0.18); $d=$r*2
  $form=New-Object System.Drawing.Drawing2D.GraphicsPath
  $form.AddArc(0,0,$d,$d,180,90)
  $form.AddArc($n-$d,0,$d,$d,270,90)
  $form.AddArc($n-$d,$n-$d,$d,$d,0,90)
  $form.AddArc(0,$n-$d,$d,$d,90,90)
  $form.CloseFigure()
  $dunkel=New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(255,24,26,32))
  $g.FillPath($dunkel,$form)
  $kante=New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(255,86,96,116),[Math]::Max(1,[int]($n*0.02)))
  $g.DrawPath($kante,$form)
  # Seite
  $sx=[int]($n*0.23); $sy=[int]($n*0.15); $sw=[int]($n*0.54); $sh=[int]($n*0.70)
  $seite=New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(255,248,250,252))
  $g.FillRectangle($seite,$sx,$sy,$sw,$sh)
  # Zeilen, die mittlere gelb markiert
  $grau=New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(255,150,160,176))
  $gelb=New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(255,255,196,0))
  $lx=[int]($sx+$sw*0.11); $lw=[int]($sw*0.78); $lh=[Math]::Max(1,[int]($sh*0.085))
  $g.FillRectangle($grau,$lx,[int]($sy+$sh*0.13),$lw,$lh)
  $g.FillRectangle($gelb,$lx,[int]($sy+$sh*0.32),$lw,[int]($lh*1.35))
  $g.FillRectangle($grau,$lx,[int]($sy+$sh*0.54),[int]($lw*0.72),$lh)
  $g.FillRectangle($grau,$lx,[int]($sy+$sh*0.72),[int]($lw*0.45),$lh)
  $g.Dispose()
  $klein=New-Object System.Drawing.Bitmap($groesse,$groesse)
  $g2=[System.Drawing.Graphics]::FromImage($klein)
  $g2.InterpolationMode=[System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
  $g2.PixelOffsetMode=[System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
  $g2.DrawImage($bmp,(New-Object System.Drawing.Rectangle(0,0,$groesse,$groesse)))
  $g2.Dispose(); $bmp.Dispose()
  return $klein
}

$groessen=@(16,24,32,48,64,128,256)
$eintraege=New-Object System.Collections.Generic.List[object]
foreach ($gr in $groessen) {
  $bild=New-Bild $gr
  $ms=New-Object System.IO.MemoryStream
  $bild.Save($ms,[System.Drawing.Imaging.ImageFormat]::Png)
  $eintraege.Add([pscustomobject]@{ Groesse=$gr; Bytes=$ms.ToArray() })
  $ms.Dispose(); $bild.Dispose()
}
$fs=[System.IO.File]::Create($Ziel)
$bw=New-Object System.IO.BinaryWriter($fs)
try {
  $bw.Write([uint16]0); $bw.Write([uint16]1); $bw.Write([uint16]$eintraege.Count)
  $offset=6+16*$eintraege.Count
  foreach ($e in $eintraege) {
    $kante=0
    if ($e.Groesse -lt 256) { $kante=$e.Groesse }
    $bw.Write([byte]$kante); $bw.Write([byte]$kante)
    $bw.Write([byte]0); $bw.Write([byte]0)
    $bw.Write([uint16]1); $bw.Write([uint16]32)
    $bw.Write([uint32]$e.Bytes.Length); $bw.Write([uint32]$offset)
    $offset+=$e.Bytes.Length
  }
  foreach ($e in $eintraege) { $bw.Write($e.Bytes) }
} finally { $bw.Dispose(); $fs.Dispose() }

$icon=New-Object System.Drawing.Icon($Ziel)
$probe=$icon.ToBitmap()
Write-Output ('Icon: ' + $Ziel)
Write-Output ('Groessen: ' + (($eintraege | ForEach-Object { $_.Groesse }) -join ', '))
Write-Output ('Titelleisten-Bild: ' + $probe.Width + 'x' + $probe.Height)
$probe.Dispose(); $icon.Dispose()
