[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$ReleaseDirectory,
    [Parameter(Mandatory=$true)][string]$OutputDirectory
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if ($PSVersionTable.PSEdition -ne 'Desktop' -or -not [Environment]::Is64BitProcess) {
    throw 'Run the build in 64-bit Windows PowerShell 5.1.'
}
$name = 'INTERLINKED.Master.Worker.exe'
$inputDir = (Resolve-Path -LiteralPath $ReleaseDirectory).Path
$output = [IO.Path]::GetFullPath($OutputDirectory)
$source = Join-Path $PSScriptRoot 'MasterWorker.cs'
$compiler = Join-Path $env:SystemRoot 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (Test-Path -LiteralPath $output) { throw 'Choose a new output directory.' }
if (-not (Test-Path -LiteralPath $compiler -PathType Leaf)) { throw 'The .NET Framework 4.x C# compiler is required.' }

function Digest([byte[]]$bytes) {
    $algorithm = [Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($algorithm.ComputeHash($bytes)).Replace('-','').ToLowerInvariant() }
    finally { $algorithm.Dispose() }
}

$original = [IO.File]::ReadAllBytes((Join-Path $inputDir $name))
$config = [IO.File]::ReadAllBytes((Join-Path $inputDir ($name + '.config')))
if ((Digest $original) -cne 'dbbb3f2fa3c6379f9e2d7dbba4c54302bfd8098d400ce59552fc5718f7612ae5') { throw 'Unexpected Quiet Orbit release executable.' }
if ((Digest $config) -cne 'b6ff826d857bb05bbba0ed874a733429c0f78f41ac696cfed128fcbd33c5cd7b') { throw 'Unexpected release configuration.' }
if ((Get-FileHash -LiteralPath $source).Hash -ine 'd0a57600838e5ba41f10b3291577db3b972a95cce140119dafb407e7a1f40fe0') { throw 'Unexpected release source file.' }
$resources = [ordered]@{
    'Interlinked.VioletAnimations.v1' = '9c968a6b405006b9c7756fe8563bb8f3091966dd903163bcfc62be18de33b2e5'
    'Interlinked.VioletBlender.v1.png' = 'dd52ba47baa6def248a7b14c0d69ec471fd3eb77f76de61a890e40d3cb78e4a7'
}
$assembly = [Reflection.Assembly]::ReflectionOnlyLoad($original)
$names = @($assembly.GetManifestResourceNames())
if ($names.Count -ne $resources.Count) { throw 'Unexpected release resource set.' }
$resourceBytes = @{}
foreach ($key in $resources.Keys) {
    if ($names -cnotcontains $key) { throw "Missing resource $key" }
    $stream = $assembly.GetManifestResourceStream($key)
    $memory = New-Object IO.MemoryStream
    try { $stream.CopyTo($memory); $bytes = $memory.ToArray() }
    finally { $stream.Dispose(); $memory.Dispose() }
    if ((Digest $bytes) -cne $resources[$key]) { throw "Unexpected resource hash for $key" }
    $resourceBytes[$key] = $bytes
}
[void][IO.Directory]::CreateDirectory($output)
$assets = [IO.Directory]::CreateDirectory((Join-Path $output 'build-inputs')).FullName
$exe = Join-Path $output $name
$arguments = @('/nologo','/target:exe','/platform:x64','/optimize+','/warn:4',('/out:' + $exe),'/reference:System.Drawing.dll','/reference:System.Web.Extensions.dll',$source)
foreach ($key in $resources.Keys) {
    $path = Join-Path $assets $key
    [IO.File]::WriteAllBytes($path, $resourceBytes[$key])
    $arguments += '/resource:' + $path + ',' + $key
}
& $compiler @arguments
if ($LASTEXITCODE -ne 0) { throw 'C# compilation failed.' }
[IO.File]::WriteAllBytes(($exe + '.config'), $config)
Write-Output $exe
