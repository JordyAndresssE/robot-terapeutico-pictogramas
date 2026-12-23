# Mueve la cabeza con las flechas para encontrar sus límites, y los guarda.
# Con la batería prendida y el USB conectado. Cierra lo que use el puerto.
param([switch]$Prueba)
$ErrorActionPreference = 'Stop'
$n = (Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -match 'VID_2E8A' -and $_.FriendlyName -match 'COM\d+' } | Select-Object -First 1).FriendlyName
if ($n -notmatch 'COM\d+') { Write-Host 'No encuentro la RP2040. Prende la bateria y conecta el USB.'; exit 1 }
$codigo = @'
import time
from machine import Pin, PWM
for q in (9, 10, 11, 12):
    PWM(Pin(q)).duty_u16(0)
s = PWM(Pin(6)); s.freq(50); s.duty_u16(0)
def m(g, t=250):
    s.duty_u16((500 + g * 2000 // 180) * 65535 // 20000)
    time.sleep_ms(t)
    s.duty_u16(0)
print("LIS" + "TO")
'@
$p = New-Object System.IO.Ports.SerialPort $matches[0], 115200
$p.DtrEnable = $true; $p.Open()
try {
    $p.Write([string][char]3); Start-Sleep -Milliseconds 300
    $p.Write([string][char]5); Start-Sleep -Milliseconds 200
    $p.Write($codigo.Replace("`r`n", "`n")); $p.Write([string][char]4)
    $b = ''; $t = [Diagnostics.Stopwatch]::StartNew()
    while ($b -notmatch 'LISTO' -and $t.ElapsedMilliseconds -lt 5000) { Start-Sleep -Milliseconds 50; $b += $p.ReadExisting() }
    if ($b -notmatch 'LISTO') { throw "La placa no respondio: $b" }
    if ($Prueba) { 'La placa esta lista (no se movio nada).'; return }
    $g = 90; $r = [ordered]@{}
    Write-Host "`n  I = INVERTIR: la manda al lado contrario. Si topa, aprieta I otra vez."
    Write-Host '  FLECHAS ARRIBA / ABAJO: de a 2 grados     IZQUIERDA / DERECHA: de a 10'
    Write-Host '  1 = lo mas ARRIBA que quieres     2 = mira al FRENTE     3 = lo mas ABAJO sin topar'
    Write-Host "  ESC = terminar. Si zumba o topa, vuelve para atras.`n"
    while ($true) {
        Write-Host ("`r  Grados: {0,3}   guardado: {1}          " -f $g, (($r.Keys | ForEach-Object { "$_=$($r[$_])" }) -join '  ')) -NoNewline
        $k = [Console]::ReadKey($true); $nuevo = $g
        switch ($k.Key) {
            'I'         { $g = $(if ($g -ge 90) { 20 } else { 160 }); $nuevo = $g; $p.Write("m($g, 500)`r"); Start-Sleep -Milliseconds 600 }
            'RightArrow' { $nuevo = [Math]::Min(175, $g + 10) }
            'LeftArrow'  { $nuevo = [Math]::Max(5, $g - 10) }
            'C'         { $g = 90; $nuevo = 90; $p.Write("m(90, 1000)`r"); Start-Sleep -Milliseconds 1100 }
            'UpArrow'   { $nuevo = [Math]::Min(175, $g + 2) }
            'DownArrow' { $nuevo = [Math]::Max(5, $g - 2) }
            { $_ -in 'D1','NumPad1' } { $r['arriba'] = $g }
            { $_ -in 'D2','NumPad2' } { $r['frente'] = $g }
            { $_ -in 'D3','NumPad3' } { $r['abajo'] = $g }
        }
        if ($k.Key -eq 'Escape') { break }
        if ($nuevo -ne $g) { $g = $nuevo; $p.Write("m($g)`r"); Start-Sleep -Milliseconds 120; while ([Console]::KeyAvailable) { $null = [Console]::ReadKey($true) } }
    }
    $destino = Join-Path $PSScriptRoot 'calibracion_cabeza.json'
    ([pscustomobject]$r | ConvertTo-Json) | Set-Content -Encoding utf8 $destino
    Write-Host "`n`n  Guardado. Ya puedes cerrar esta ventana."
} finally { try { $p.Write("s.duty_u16(0)`r"); Start-Sleep -Milliseconds 100 } catch {}; $p.Close() }
