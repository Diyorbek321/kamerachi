# Avtomatik ishga tushishni o'chirish (fayllar, baza va sozlamalar qoladi).
#Requires -RunAsAdministrator
foreach ($task in @("Kamerachi", "KamerachiPanel")) {
    Stop-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $task -Confirm:$false -ErrorAction SilentlyContinue
}
Get-NetFirewallRule -DisplayName "Kamerachi *" -ErrorAction SilentlyContinue | Remove-NetFirewallRule
Write-Host "Kamerachi vazifalari o'chirildi. Fayllar joyida qoldi."
