[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$ReleaseDirectory,
    [Parameter(Mandatory=$true)][string]$OutputDirectory,
    [string]$PowerShell7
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
if (-not $PowerShell7) { $PowerShell7 = (Get-Command pwsh.exe -CommandType Application -ErrorAction Stop).Source }
$PowerShell7 = (Resolve-Path -LiteralPath $PowerShell7).Path
$emitter = Join-Path $PSScriptRoot 'Compile-VioletWorker.ps1'
if (Test-Path -LiteralPath $output) { throw 'Choose a new output directory.' }

function Digest([byte[]]$bytes) {
    $algorithm = [Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($algorithm.ComputeHash($bytes)).Replace('-','').ToLowerInvariant() }
    finally { $algorithm.Dispose() }
}

$original = [IO.File]::ReadAllBytes((Join-Path $inputDir $name))
$config = [IO.File]::ReadAllBytes((Join-Path $inputDir ($name + '.config')))
$releaseHash = Digest $original
$legacy = $releaseHash -ceq '1c58b54eef7facb98784a9a43e5ef4364318d50caf83ba61d934d750ee1a2efd'
if (-not $legacy -and $releaseHash -cne '100bebb9cf991e5cd860b5a4324fe3a63a6852d564cd0a822e7f528dbc3e9127') { throw 'Use the verified Violet 1.1.0 or 1.2.0 release executable.' }
if ((Digest $config) -cne 'b6ff826d857bb05bbba0ed874a733429c0f78f41ac696cfed128fcbd33c5cd7b') { throw 'Unexpected release configuration.' }
$sourceHash = 'f522d0db6b302079e4fc9130044f8c01db429f087ab255d60f9b147f6dd6ccd2'
if ((Get-FileHash -LiteralPath $source).Hash -ine $sourceHash) { throw 'Unexpected release source file.' }
if ((Get-FileHash -LiteralPath $emitter).Hash -ine '7d8e3a9c5a12f7868f6aae5817fedc58e17d33d685e7b8b727e930e236b42a61') { throw 'The release compiler helper differs.' }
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
$plateName = 'Violet.AperturePlate.png'
$plateHash = '5f9cb0c1adfb8e840ca83ff01ba0e406d5dfe340aba366f6015a679de72887a7'
$plate = [IO.File]::ReadAllBytes((Join-Path $PSScriptRoot $plateName))
if ((Digest $plate) -cne $plateHash) { throw 'Unexpected aperture artwork.' }
if (-not $legacy) { $resources[$plateName] = $plateHash }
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
$resources[$plateName] = $plateHash
$resourceBytes[$plateName] = $plate
[void][IO.Directory]::CreateDirectory($output)
$assets = [IO.Directory]::CreateDirectory((Join-Path $output 'build-inputs')).FullName
$exe = Join-Path $output $name
$inputs = foreach ($key in $resources.Keys) {
    $path = Join-Path $assets $key
    [IO.File]::WriteAllBytes($path, $resourceBytes[$key])
    [ordered]@{name=$key; path=$path; sha256=$resources[$key]}
}
$manifest = Join-Path $assets 'resource-manifest.json'
[IO.File]::WriteAllText($manifest,($inputs | ConvertTo-Json -Depth 3),[Text.UTF8Encoding]::new($false))
& $PowerShell7 -NoProfile -NonInteractive -File $emitter -Source $source -SourceSha256 $sourceHash -Output $exe -ResourceManifest $manifest
if ($LASTEXITCODE -ne 0) { throw 'Deterministic C# compilation failed.' }
if ((Get-FileHash -LiteralPath $exe).Hash -ine '100bebb9cf991e5cd860b5a4324fe3a63a6852d564cd0a822e7f528dbc3e9127') { throw 'Rebuilt worker differs from the 1.2.0 release.' }
[IO.File]::WriteAllBytes(($exe + '.config'), $config)
Write-Output $exe
