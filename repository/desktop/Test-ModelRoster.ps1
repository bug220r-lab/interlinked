# Isolated native rendering only; never runs the worker service or touches USB.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$OutputDirectory,[string]$VioletAtlas,[string]$AnimationResource)
$ErrorActionPreference='Stop'
$output=[IO.Path]::GetFullPath($OutputDirectory)
if(Test-Path -LiteralPath $output){throw 'Use an absent isolated test directory.'}
if($output.StartsWith('C:\Users\Jude\Documents\MSI-Project-Library',[StringComparison]::OrdinalIgnoreCase)-or$output.StartsWith((Join-Path $env:LOCALAPPDATA 'ProjectLibrary'),[StringComparison]::OrdinalIgnoreCase)){throw 'Keep fixtures outside the production kit/cache.'}
[IO.Directory]::CreateDirectory($output)|Out-Null
$arguments=@('/nologo','/target:exe','/platform:x64','/main:InterlinkedMaster.ModelRosterTests',('/out:'+(Join-Path $output 'ModelRosterTests.exe')),'/reference:System.Drawing.dll','/reference:System.Web.Extensions.dll')
if($AnimationResource){$resource=(Resolve-Path -LiteralPath $AnimationResource).Path;$arguments+=('/resource:'+$resource+',Interlinked.VioletAnimations.v1')}
$arguments+=@((Join-Path $PSScriptRoot 'MasterWorker.cs'),(Join-Path $PSScriptRoot 'ModelRosterTests.cs'))
& "$env:SystemRoot\Microsoft.NET\Framework64\v4.0.30319\csc.exe" @arguments
if($LASTEXITCODE-ne0){throw 'Model roster fixture compilation failed.'}
$fixtureArguments=@((Join-Path $output 'checks'));if($VioletAtlas){$fixtureArguments+=(Resolve-Path -LiteralPath $VioletAtlas).Path}
& (Join-Path $output 'ModelRosterTests.exe') @fixtureArguments
if($LASTEXITCODE-ne0){throw 'Model roster checks failed.'}
