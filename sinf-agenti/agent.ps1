# Kamerachi sinf kompyuteri agenti. Har 15 soniyada faol oyna (dastur va sarlavha)
# monoblokka yuboriladi: prezentatsiya/video/PDF ishlatildimi - shu orqali aniqlanadi.
# Ekran, fayl, klaviatura yozilmaydi. O'rnatish: ORNATISH.bat
param(
    [Parameter(Mandatory = $true)][string]$Server,
    [Parameter(Mandatory = $true)][string]$Room,
    [Parameter(Mandatory = $true)][string]$Token,
    [int]$Interval = 15
)

Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
using System.Text;
public static class KamerachiWindow {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    public static extern int GetWindowText(IntPtr hWnd, StringBuilder text, int count);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
}
"@

$uri = $Server.TrimEnd("/") + "/api/agent/heartbeat"
$headers = @{ "X-Agent-Token" = $Token }

function Get-ActiveWindow {
    $hwnd = [KamerachiWindow]::GetForegroundWindow()
    if ($hwnd -eq [IntPtr]::Zero) { return @("", "") }
    $buffer = New-Object System.Text.StringBuilder 512
    [void][KamerachiWindow]::GetWindowText($hwnd, $buffer, $buffer.Capacity)
    $processId = [uint32]0
    [void][KamerachiWindow]::GetWindowThreadProcessId($hwnd, [ref]$processId)
    $process = Get-Process -Id $processId -ErrorAction SilentlyContinue
    $name = if ($process) { $process.ProcessName + ".exe" } else { "" }
    return @($name, $buffer.ToString())
}

while ($true) {
    try {
        $process, $title = Get-ActiveWindow
        if ($title.Length -gt 200) { $title = $title.Substring(0, 200) }
        $body = @{ room_id = $Room; process = $process; title = $title } | ConvertTo-Json -Compress
        Invoke-RestMethod -Method Post -Uri $uri -Headers $headers -TimeoutSec 5 `
            -ContentType "application/json; charset=utf-8" `
            -Body ([System.Text.Encoding]::UTF8.GetBytes($body)) | Out-Null
    } catch {
        # Monoblok o'chiq yoki tarmoq yo'q - keyingi safar qayta uriniladi.
    }
    Start-Sleep -Seconds $Interval
}
