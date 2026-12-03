[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$DependencyRoot,
    [Parameter(Mandatory=$true)][string]$OutputDirectory
)

# The mirror uses the desktop's sealed WebView2 dependencies and session handshake.
& (Join-Path $PSScriptRoot 'Build-Desktop.ps1') -MonitorOnly -DependencyRoot $DependencyRoot -OutputDirectory $OutputDirectory
