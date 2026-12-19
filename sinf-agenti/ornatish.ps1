# Sinf kompyuteriga agentni o'rnatish. ORNATISH.bat orqali ishga tushiriladi.
#Requires -RunAsAdministrator
$ErrorActionPreference = "Stop"
$TaskName = "KamerachiAgent"
$Dir = "C:\kamerachi-agent"

Write-Host "`n== Kamerachi sinf kompyuteri agenti ==`n" -ForegroundColor Cyan
$Server = (Read-Host "Monoblok IP manzili (masalan 192.168.1.50)").Trim()
if ($Server -notmatch "^https?://") { $Server = "http://$Server" }
if ($Server -notmatch ":\d+/?$") { $Server = $Server.TrimEnd("/") + ":8080" }
$Room = (Read-Host "Shu xonaning id'si (config.yaml dagi, masalan f2-201)").Trim()
$Token = (Read-Host "Shu xonaning agent_token qiymati (config.yaml dan)").Trim()

Write-Host "`nMonoblok bilan aloqa tekshirilmoqda..."
try {
    $body = @{ room_id = $Room; process = "kamerachi-ornatish.exe"; title = "ornatish sinovi" } | ConvertTo-Json -Compress
    $answer = Invoke-RestMethod -Method Post -Uri "$Server/api/agent/heartbeat" -TimeoutSec 5 `
        -Headers @{ "X-Agent-Token" = $Token } -ContentType "application/json" -Body $body
    Write-Host "OK - monoblok qabul qildi." -ForegroundColor Green
} catch {
    $status = $_.Exception.Response.StatusCode.value__
    if ($status -eq 401) {
        Write-Host "Token yoki xona id noto'g'ri (config.yaml bilan solishtiring)." -ForegroundColor Red
        exit 1
    }
    Write-Host "Monoblokka ulanib bo'lmadi ($Server). Kamerachi ishlayaptimi, IP to'g'rimi?" -ForegroundColor Yellow
    if ((Read-Host "Baribir o'rnatilsinmi? (h/y)") -ne "h") { exit 1 }
}

New-Item -ItemType Directory -Force -Path $Dir | Out-Null
Copy-Item (Join-Path $PSScriptRoot "agent.ps1") $Dir -Force
$arguments = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$Dir\agent.ps1`" " +
             "-Server `"$Server`" -Room `"$Room`" -Token `"$Token`""
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $arguments
$trigger = New-ScheduledTaskTrigger -AtLogOn
# Kompyuterga kirgan har qanday foydalanuvchi uchun (S-1-5-32-545 = Users guruhi).
$principal = New-ScheduledTaskPrincipal -GroupId "S-1-5-32-545" -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
    -Principal $principal -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName $TaskName

Write-Host "`nTayyor. Agent ishlayapti va har safar kompyuterga kirilganda o'zi ishga tushadi." -ForegroundColor Green
Write-Host "Bir necha daqiqadan keyin dashboard'da shu xonaning 'Material' ustuni to'la boshlaydi."
