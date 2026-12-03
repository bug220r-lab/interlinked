[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$OutputDirectory,
    [string]$ArtworkDirectory
)

$ErrorActionPreference = 'Stop'
$compiler = Join-Path $env:SystemRoot 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path -LiteralPath $compiler -PathType Leaf)) { throw 'The .NET Framework x64 compiler is required.' }
$output = [IO.Path]::GetFullPath($OutputDirectory)
$exe = Join-Path $output 'Violet Monitor.exe'
if (Test-Path -LiteralPath $exe) { throw 'Choose an output folder without an existing Violet Monitor.exe.' }
[void][IO.Directory]::CreateDirectory($output)
$arguments = @('/nologo', '/target:winexe', '/platform:x64', '/optimize+', '/warn:4', '/codepage:65001',
    "/out:$exe", '/reference:System.Drawing.dll', '/reference:System.Web.Extensions.dll', '/reference:System.Windows.Forms.dll')
if ($ArtworkDirectory) {
    # These are the original reviewed v1.2.0 cooler resources. The bundle is optional.
    $pins = [ordered]@{
        'Violet.AperturePlate.png' = '5f9cb0c1adfb8e840ca83ff01ba0e406d5dfe340aba366f6015a679de72887a7'
        'Interlinked.VioletBlender.v2.new_resting.bgra.deflate' = 'eee9417fe571e22e631ca491771c7965d7bb94970bf5003caeb580efe3e35637'
        'Interlinked.VioletBlender.v2.legacy_neutral.bgra.deflate' = 'f126ac1c7ee19f2d81778f2aa8f378ffbcd28ccf5b4bbdaa19b8bc9f6975e8ed'
        'Interlinked.VioletBlender.v2.new_concerned.bgra.deflate' = 'e88a95953a7136a70bd69447fef9706e12ebb0b73374d3eb603258b0b9bfa58c'
        'Interlinked.VioletBlender.v2.legacy_working.bgra.deflate' = '32fda96226beefd5ce4ca3690aa83ad745411e8918e0ca779be09e194ec43f35'
        'Interlinked.VioletBlender.v2.legacy_waiting.bgra.deflate' = '8e5fd960d33ed424593b28fa250a09254f94a2289d680ff7b39781a0fadb7429'
        'Interlinked.VioletBlender.v2.legacy_failure.bgra.deflate' = '7a0f2bd10d33ce40255be68e310ecfc5caa36cc5c1b39c04c6ea9e3579b80b16'
    }
    foreach ($name in $pins.Keys) {
        $asset = Join-Path ([IO.Path]::GetFullPath($ArtworkDirectory)) $name
        if ((Get-FileHash -LiteralPath $asset -Algorithm SHA256).Hash -ne $pins[$name]) {
            throw "The supplied Violet artwork differs from the reviewed resource: $name"
        }
        $arguments += "/resource:$asset,$name"
    }
}
foreach ($source in 'VioletMonitor.cs','VioletMonitorData.cs','VioletMonitorArtwork.cs','VioletMonitorScene.cs') {
    $arguments += Join-Path $PSScriptRoot $source
}
& $compiler @arguments
if ($LASTEXITCODE -ne 0) { throw 'Violet Monitor compilation failed.' }
Get-Item -LiteralPath $exe
