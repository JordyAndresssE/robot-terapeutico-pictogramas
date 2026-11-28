# Sube main.py a la RP2040 por USB sin Thonny, verifica que quedó idéntico y la reinicia.
# Uso (PowerShell, desde la carpeta del repo):
#   .\firmware\rp2040\subir.ps1 -Port COM4
# Cierra Thonny u otro programa que use el puerto antes de correrlo.
param(
    [string]$Port = 'COM4',
    [string]$Source = (Join-Path $PSScriptRoot 'main.py'),
    [string]$Target = 'main.py'
)
$ErrorActionPreference = 'Stop'

$bytes = [System.IO.File]::ReadAllBytes($Source)
$p = New-Object System.IO.Ports.SerialPort $Port, 115200
$p.DtrEnable = $true
$p.ReadTimeout = 5000
$p.Open()

function Read-Until([string]$marker, [int]$timeoutMs = 8000) {
    $buf = ''
    $sw = [Diagnostics.Stopwatch]::StartNew()
    while ($sw.ElapsedMilliseconds -lt $timeoutMs) {
        $buf += $p.ReadExisting()
        if ($buf.Contains($marker)) { return $buf }
        Start-Sleep -Milliseconds 20
    }
    throw "Timeout esperando '$marker'. Recibido: $buf"
}

function Exec-Raw([string]$code) {
    $p.Write($code)
    $p.Write([string][char]4)
    # Respuesta: OK<salida><04><error><04>>
    $resp = Read-Until ([string][char]4 + [string][char]4 + '>') 15000
    $ok = $resp.IndexOf('OK')
    if ($ok -lt 0) { throw "La placa no respondió OK: $resp" }
    $resp = $resp.Substring($ok + 2)
    $parts = $resp.Split([char]4)
    if ($parts.Length -gt 1 -and $parts[1].Trim()) { throw "Error en la placa: $($parts[1])" }
    return $parts[0]
}

# Detener lo que esté corriendo y entrar al modo raw REPL
$p.Write([string][char]2); Start-Sleep -Milliseconds 300   # salir de un raw REPL anterior
$p.Write([string][char]3); Start-Sleep -Milliseconds 200
$p.Write([string][char]3); Start-Sleep -Milliseconds 300
$p.Write("`r"); Start-Sleep -Milliseconds 300
$null = Read-Until '>>> '
$null = $p.ReadExisting()
$p.Write([string][char]1)
$null = Read-Until ('CTRL-B to exit' + [char]13 + [char]10 + '>')

$null = Exec-Raw "f=open('$Target','wb')"
$chunk = 256
for ($i = 0; $i -lt $bytes.Length; $i += $chunk) {
    $len = [Math]::Min($chunk, $bytes.Length - $i)
    $hex = -join ($bytes[$i..($i + $len - 1)] | ForEach-Object { $_.ToString('x2') })
    $null = Exec-Raw "f.write(bytes.fromhex('$hex'))"
}
$null = Exec-Raw "f.close()"
$size = Exec-Raw "import os;print(os.stat('$Target')[6])"
$hash = Exec-Raw "import hashlib,binascii;h=hashlib.sha256();f=open('$Target','rb');h.update(f.read());f.close();print(binascii.hexlify(h.digest()).decode())"

# Reinicio en frío: así main.py arranca igual que al encender el robot
$p.Write("import machine;machine.reset()")
$p.Write([string][char]4)
Start-Sleep -Milliseconds 300
try { $p.Close() } catch {}
Start-Sleep -Seconds 4

# Comprobar que el programa responde
$p = New-Object System.IO.Ports.SerialPort $Port, 115200
$p.DtrEnable = $true
$p.Open()
Start-Sleep -Milliseconds 600
$null = $p.ReadExisting()
$p.Write("PING`r")
Start-Sleep -Milliseconds 600
$boot = $p.ReadExisting()
$p.Close()

$local = (Get-FileHash -Algorithm SHA256 $Source).Hash.ToLower()
"Bytes locales: $($bytes.Length) | en la placa: $($size.Trim())"
"SHA256 igual: $($local -eq $hash.Trim())"
"Respuesta a PING (debe decir OK RobotUPS):"
$boot
