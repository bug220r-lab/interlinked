[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$ReleaseDirectory,
    [Parameter(Mandatory=$true)][string]$BuildDirectory,
    [Parameter(Mandatory=$true)][string]$OutputDirectory,
    [switch]$RequireEquivalentImage
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if ($PSVersionTable.PSEdition -ne 'Desktop' -or -not [Environment]::Is64BitProcess) {
    throw 'Run this test in 64-bit Windows PowerShell 5.1.'
}
$name = 'INTERLINKED.Master.Worker.exe'
$released = (Resolve-Path -LiteralPath (Join-Path $ReleaseDirectory $name)).Path
$rebuilt = (Resolve-Path -LiteralPath (Join-Path $BuildDirectory $name)).Path
if ($released -ieq $rebuilt) { throw 'Supply separate release and build directories.' }
if ((Get-FileHash -LiteralPath $released).Hash -ine '1c58b54eef7facb98784a9a43e5ef4364318d50caf83ba61d934d750ee1a2efd') {
    throw 'Unexpected published worker identity.'
}
$out = [IO.Path]::GetFullPath($OutputDirectory)
if (Test-Path -LiteralPath $out) { throw 'Choose a new test output directory.' }
[void][IO.Directory]::CreateDirectory($out)
$compiler = Join-Path $env:SystemRoot 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$runner = Join-Path $out 'VioletCoolerTests.exe'
& $compiler /nologo /target:exe /platform:x64 /optimize+ /reference:System.Drawing.dll ('/out:' + $runner) (Join-Path $PSScriptRoot 'VioletCoolerTests.cs')
if ($LASTEXITCODE -ne 0) { throw 'The native artwork checks did not compile.' }
if ($RequireEquivalentImage -and (Get-FileHash -LiteralPath $rebuilt).Hash -ine '100bebb9cf991e5cd860b5a4324fe3a63a6852d564cd0a822e7f528dbc3e9127') {
    throw 'Rebuilt worker differs from the deterministic published 1.2.0 image.'
}
& $runner $released $rebuilt
if ($LASTEXITCODE -ne 0) { throw 'The native artwork checks failed.' }
& $rebuilt --self-test (Join-Path $out 'native-smoke')
if ($LASTEXITCODE -ne 0) { throw 'The rebuilt worker self-test failed.' }
$fixture = Join-Path $out 'ModelObservationRendererTests.exe'
& $compiler /nologo /target:exe /platform:x64 /optimize+ /main:InterlinkedMaster.ModelObservationRendererTests /reference:System.Drawing.dll /reference:System.Web.Extensions.dll ('/out:' + $fixture) (Join-Path $PSScriptRoot 'MasterWorker.cs') (Join-Path $PSScriptRoot 'tests/ModelObservationRendererTests.cs')
if ($LASTEXITCODE -ne 0) { throw 'Model observation fixtures did not compile.' }
& $fixture
if ($LASTEXITCODE -ne 0) { throw 'Model observation fixtures failed.' }
