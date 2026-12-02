[CmdletBinding()]
param(
    [string]$CorePath,
    [string]$UpgradePath,
    [Parameter(Mandatory=$true)][string]$OutputDirectory
)
$ErrorActionPreference='Stop'
if (-not $CorePath) { $CorePath = Join-Path $PSScriptRoot 'StartupBinding.cs' }
if (-not $UpgradePath) { $UpgradePath = Join-Path $PSScriptRoot 'VioletStartupUpgrade.cs' }
if ($PSVersionTable.PSEdition -ne 'Desktop' -or -not [Environment]::Is64BitProcess) { throw 'Use 64-bit Windows PowerShell 5.1.' }
$principal=[Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Run the fixture as a normal user.' }
$out=[IO.Path]::GetFullPath($OutputDirectory)
if (Test-Path -LiteralPath $out) { throw 'Select a new output directory.' }
$core=(Resolve-Path -LiteralPath $CorePath).Path
$upgrade=(Resolve-Path -LiteralPath $UpgradePath).Path
[void][IO.Directory]::CreateDirectory($out)
$exe=Join-Path $out 'StartupSetupFixture.exe'
$compiler=Join-Path $env:SystemRoot 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $compiler /nologo /target:exe /platform:x64 /main:StartupSetupFixture ('/out:'+$exe) /reference:System.Core.dll /reference:System.Web.Extensions.dll /reference:System.Management.dll $core $upgrade (Join-Path $PSScriptRoot 'StartupSetupFixture.cs')
if ($LASTEXITCODE -ne 0) { throw 'Startup fixture compilation failed.' }
$results=& $exe (Join-Path $out 'data')
if ($LASTEXITCODE -ne 0) { throw 'Startup fixture failed.' }
$json=$results -join [Environment]::NewLine
if (($json|ConvertFrom-Json).status -cne 'PASS') { throw 'Invalid fixture result.' }
[IO.File]::WriteAllText((Join-Path $out 'checks.json'),$json,[Text.UTF8Encoding]::new($false))
$json
