# Undo redirect_on.ps1. Run in an Administrator PowerShell.
$ip = '209.25.140.16'
Get-NetIPAddress -IPAddress $ip -ErrorAction SilentlyContinue | Remove-NetIPAddress -Confirm:$false
if (Get-NetIPAddress -IPAddress $ip -ErrorAction SilentlyContinue) { Write-Host "$ip is still assigned" } else { Write-Host "$ip removed" }
