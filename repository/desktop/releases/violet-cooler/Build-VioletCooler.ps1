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
if ((Digest $original) -cne '1c58b54eef7facb98784a9a43e5ef4364318d50caf83ba61d934d750ee1a2efd') { throw 'Unexpected Violet Cooler release executable.' }
if ((Digest $config) -cne 'b6ff826d857bb05bbba0ed874a733429c0f78f41ac696cfed128fcbd33c5cd7b') { throw 'Unexpected release configuration.' }
if ((Get-FileHash -LiteralPath $source).Hash -ine '8cf512de3bfd9da8df52a6098d81e6d45a7b2a31610dffe2ecbaae5babea71a0') { throw 'Unexpected release source file.' }
$resources = [ordered]@{
    'Interlinked.VioletBlender.v2.new_thinking.bgra.deflate' = '3f11d820f73bb6d52fddccca2837a2efbfb973e5127c8acd89ca3f863f28bb72'
    'Interlinked.VioletBlender.v2.new_reviewing.bgra.deflate' = 'ed12c6ee9bcd4b5e34979b6ad283f6a373b27e1e64f2bc55bef450c363615790'
    'Interlinked.VioletBlender.v2.new_success.bgra.deflate' = 'f20517371e49b9b9053a1a1b67bca472cb4daae9e474dd72ca9b9690b4d68f1a'
    'Interlinked.VioletBlender.v2.new_finished.bgra.deflate' = '1bcbd477d406be4ab5760d15f879a17c6601d19cd510d872ae68d759eaee4647'
    'Interlinked.VioletBlender.v2.new_listening.bgra.deflate' = '9be0fbb539efcdf0a395ca6a5f54f6113495284807e0d2b431121087cceb5525'
    'Interlinked.VioletBlender.v2.new_speaking.bgra.deflate' = 'd71c78c0122e2d563d727446f2d307ffe90bfad0381469f1bcbe0cf875d9514a'
    'Interlinked.VioletBlender.v2.new_reconnecting.bgra.deflate' = '29093bfea1845231b9dce55ce4c9cf9134d7d674dc56574806e61f0c766bc55b'
    'Interlinked.VioletBlender.v2.new_resting.bgra.deflate' = 'eee9417fe571e22e631ca491771c7965d7bb94970bf5003caeb580efe3e35637'
    'Interlinked.VioletBlender.v2.new_greeting.bgra.deflate' = '1d0d909d40daafb7058521c8784b7cba6c9308ad0e3054b309f7fffb30024f22'
    'Interlinked.VioletBlender.v2.new_concerned.bgra.deflate' = 'e88a95953a7136a70bd69447fef9706e12ebb0b73374d3eb603258b0b9bfa58c'
    'Interlinked.VioletBlender.v2.legacy_neutral.bgra.deflate' = 'f126ac1c7ee19f2d81778f2aa8f378ffbcd28ccf5b4bbdaa19b8bc9f6975e8ed'
    'Interlinked.VioletBlender.v2.legacy_failure.bgra.deflate' = '7a0f2bd10d33ce40255be68e310ecfc5caa36cc5c1b39c04c6ea9e3579b80b16'
    'Interlinked.VioletBlender.v2.legacy_waiting.bgra.deflate' = '8e5fd960d33ed424593b28fa250a09254f94a2289d680ff7b39781a0fadb7429'
    'Interlinked.VioletBlender.v2.legacy_working.bgra.deflate' = '32fda96226beefd5ce4ca3690aa83ad745411e8918e0ca779be09e194ec43f35'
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
