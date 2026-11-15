# Make this PC own 209.25.140.16 until the next reboot, so the game client in BlueStacks reaches
# rz_local_server.py instead of the internet (that address no longer runs the sim server; docs/findings.md "API").
# Run in an Administrator PowerShell. Undo: redirect_off.ps1, or reboot (ActiveStore is not persistent).
$ip = '209.25.140.16'
$ErrorActionPreference = 'Stop'
if (Get-NetIPAddress -IPAddress $ip -ErrorAction SilentlyContinue) { Write-Host "$ip is already local"; exit 0 }
try {
    # first choice: the loopback interface (nothing on the network sees it)
    New-NetIPAddress -InterfaceAlias 'Loopback Pseudo-Interface 1' -IPAddress $ip -PrefixLength 32 -PolicyStore ActiveStore -SkipAsSource $true | Out-Null
    Write-Host "added $ip to the loopback interface"
} catch {
    Write-Host "loopback refused ($($_.Exception.Message)); using the active Ethernet adapter instead"
    $if = Get-NetIPInterface -AddressFamily IPv4 -ConnectionState Connected | Where-Object { $_.InterfaceAlias -notlike 'Loopback*' } | Sort-Object InterfaceMetric | Select-Object -First 1
    New-NetIPAddress -InterfaceIndex $if.ifIndex -IPAddress $ip -PrefixLength 32 -PolicyStore ActiveStore -SkipAsSource $true | Out-Null
    Write-Host "added $ip to $($if.InterfaceAlias) (until reboot)"
}
Get-NetIPAddress -IPAddress $ip | Format-Table InterfaceAlias, IPAddress, PrefixLength, SkipAsSource, Store -AutoSize
