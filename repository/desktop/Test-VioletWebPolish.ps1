# Native synthetic rendering only; never starts the service, USB or sensors.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$OutputDirectory,
    [string]$VioletAtlas,
    [string]$AnimationResource,
    [ValidateSet('all','timing')][string]$Scope='all'
)
$ErrorActionPreference='Stop'
$output=[IO.Path]::GetFullPath($OutputDirectory)
$kit=[IO.Path]::GetFullPath((Join-Path $env:USERPROFILE 'Documents\MSI-Project-Library')).TrimEnd('\')
$cache=[IO.Path]::GetFullPath((Join-Path $env:LOCALAPPDATA 'ProjectLibrary\Cache')).TrimEnd('\')
foreach($forbidden in @($kit,$cache)){
    if($output.Equals($forbidden,[StringComparison]::OrdinalIgnoreCase)-or$output.StartsWith($forbidden+'\',[StringComparison]::OrdinalIgnoreCase)){throw 'Keep synthetic fixtures outside the production kit/cache.'}
}
if(Test-Path -LiteralPath $output){throw 'Use an absent isolated test directory.'}
[IO.Directory]::CreateDirectory($output)|Out-Null
$arguments=@('/nologo','/target:exe','/platform:x64','/optimize+','/main:InterlinkedMaster.VioletWebPolishTests',('/out:'+(Join-Path $output 'VioletWebPolishTests.exe')),'/reference:System.Drawing.dll','/reference:System.Web.Extensions.dll')
if($AnimationResource){$resource=(Resolve-Path -LiteralPath $AnimationResource).Path;$arguments+=('/resource:'+$resource+',Interlinked.VioletAnimations.v1')}
$arguments+=@((Join-Path $PSScriptRoot 'MasterWorker.cs'),(Join-Path $PSScriptRoot 'VioletWebPolishTests.cs'))
& "$env:SystemRoot\Microsoft.NET\Framework64\v4.0.30319\csc.exe" @arguments
if($LASTEXITCODE-ne0){throw 'Violet Web fixture compilation failed.'}
$fixtureArguments=@((Join-Path $output 'checks'));if($VioletAtlas){$fixtureArguments+=(Resolve-Path -LiteralPath $VioletAtlas).Path}
if($Scope-eq'timing'){if(-not $VioletAtlas){throw 'The bounded timing scope requires the approved atlas.'};$fixtureArguments+='timing'}
& (Join-Path $output 'VioletWebPolishTests.exe') @fixtureArguments
if($LASTEXITCODE-ne0){throw 'Violet Web checks failed; isolated evidence is preserved.'}
