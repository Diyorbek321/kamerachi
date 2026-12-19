# Kamerachi - markaz monoblokiga (Windows 10/11) o'rnatish yoki yangilash.
# KAMERACHI.bat menyusidan (1-band) ishga tushiriladi. Bir necha marta ishlatish mumkin.
#Requires -RunAsAdministrator
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$TaskName = "Kamerachi"
$PanelTask = "KamerachiPanel"
$Python = Join-Path $Root ".venv\Scripts\python.exe"

function Step($text) { Write-Host "`n== $text ==" -ForegroundColor Cyan }
function Kam { & $Python -m kamerachi.cli --config (Join-Path $Root "config.yaml") @args }
function New-Token {
    $bytes = New-Object byte[] 18
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    [Convert]::ToBase64String($bytes).Replace("+", "-").Replace("/", "_").TrimEnd("=")
}

Step "1/6 Python va kutubxonalar (internet kerak, birinchi marta 5-10 daqiqa)"
# Python loyiha ichiga o'rnatiladi - SYSTEM nomidan ishlaydigan vazifa ham uni topadi.
$env:UV_PYTHON_INSTALL_DIR = Join-Path $Root ".python"
$uv = Get-Command uv -ErrorAction SilentlyContinue
if (-not $uv) {
    $local = Join-Path $env:USERPROFILE ".local\bin\uv.exe"
    if (-not (Test-Path $local)) {
        powershell -NoProfile -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    }
    $env:Path = (Split-Path $local) + ";" + $env:Path
}
uv sync --frozen --no-dev --python-preference only-managed
if ($LASTEXITCODE -ne 0) { throw "Kutubxonalarni o'rnatib bo'lmadi - internetni tekshiring" }

Step "2/6 Sozlash fayllari"
# config.yaml va schedule.csv ni boshqaruv paneli yaratadi (namuna fayllar endi nusxalanmaydi).
if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
    Write-Host "Yaratildi: .env" -ForegroundColor Yellow
}
New-Item -ItemType Directory -Force -Path (Join-Path $Root "data") | Out-Null
# Bo'sh tokenlarni avtomatik to'ldirish (dashboard paroli va jonli monitor).
$envText = Get-Content .env -Raw -Encoding UTF8
foreach ($name in @("DASHBOARD_TOKEN", "LIVE_TOKEN")) {
    if ($envText -match "(?m)^$name=\s*$") {
        $envText = $envText -replace "(?m)^$name=\s*$", "$name=$(New-Token)"
        Write-Host "$name yaratildi (.env faylida)" -ForegroundColor Yellow
    }
}
Set-Content .env $envText -Encoding UTF8 -NoNewline
# .env da parollar bor - faqat Administratorlar va SYSTEM o'qiy olsin.
icacls .env /inheritance:r /grant:r "*S-1-5-32-544:F" "*S-1-5-18:F" | Out-Null

Step "3/6 Modellar"
Kam download-model
if ($LASTEXITCODE -ne 0) { throw "Modellarni yuklab bo'lmadi - internetni tekshiring" }
# Modellar aynan sinalgan nusxa ekanini tekshirish (models\SHA256SUMS).
foreach ($line in Get-Content (Join-Path $Root "models\SHA256SUMS")) {
    $parts = $line -split '\s+', 2
    $file = Join-Path $Root ("models\" + $parts[1].TrimStart('*'))
    $actual = (Get-FileHash $file -Algorithm SHA256).Hash.ToLower()
    if ($actual -ne $parts[0]) { throw "Model mos emas: $file - models papkasini o'chirib qayta o'rnating" }
}

Step "4/6 Kompyuter sozlamalari"
# Uyqu rejimi tahlilni to'xtatadi (ekran o'chishi zarar qilmaydi).
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
$port = 8080
if (Test-Path config.yaml) { $port = (Kam print-port | Select-Object -Last 1).Trim() }
if (-not (Get-NetFirewallRule -DisplayName "Kamerachi $port" -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName "Kamerachi $port" -Direction Inbound -Protocol TCP `
        -LocalPort $port -RemoteAddress LocalSubnet -Action Allow -Profile Any | Out-Null
}

Step "5/6 Avtomatik ishga tushish (Windows yoqilganda, hech kim kirmasa ham)"
$trigger = New-ScheduledTaskTrigger -AtStartup
$principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew
# a) Kuzatuv xizmati
$arguments = "-m kamerachi.cli --config `"$Root\config.yaml`" --log-file `"$Root\data\kamerachi.log`" run"
$action = New-ScheduledTaskAction -Execute $Python -Argument $arguments -WorkingDirectory $Root
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
    -Principal $principal -Settings $settings -Force | Out-Null
# b) Boshqaruv paneli (faqat shu kompyuterdan: http://localhost:8070)
$panelArgs = "-m kamerachi.cli --config `"$Root\config.yaml`" --log-file `"$Root\data\panel.log`" panel"
$panelAction = New-ScheduledTaskAction -Execute $Python -Argument $panelArgs -WorkingDirectory $Root
Register-ScheduledTask -TaskName $PanelTask -Action $panelAction -Trigger $trigger `
    -Principal $principal -Settings $settings -Force | Out-Null

Step "6/6 Ishga tushirish"
Stop-ScheduledTask -TaskName $PanelTask -ErrorAction SilentlyContinue
Start-Sleep -Seconds 2
Start-ScheduledTask -TaskName $PanelTask
$configured = $false
if (Test-Path config.yaml) {
    Kam check-schedule
    $configured = ($LASTEXITCODE -eq 0)
}
if ($configured) {
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 2
    Start-ScheduledTask -TaskName $TaskName
}
Start-Sleep -Seconds 6
Start-Process "http://localhost:8070/"
if ($configured) {
    $state = (Get-ScheduledTask -TaskName $TaskName).State
    Write-Host "`nTayyor. Kuzatuv holati: $state" -ForegroundColor Green
} else {
    Write-Host "`nO'rnatish tayyor. Endi brauzerda ochilgan BOSHQARUV PANELIDA sozlang:" -ForegroundColor Yellow
    Write-Host "  1) parol o'ylab toping  2) Kameralar -> Tarmoqdan qidirish  3) Zona  4) Jadval  5) Yoqish" -ForegroundColor Yellow
}
Write-Host @"
  Boshqaruv paneli: http://localhost:8070   (KAMERACHI.bat -> 12)
  Dashboard:        http://localhost:$port/dashboard
"@ -ForegroundColor Green
