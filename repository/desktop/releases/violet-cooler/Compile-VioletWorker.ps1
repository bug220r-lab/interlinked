# Deterministic .NET Framework emitter used by Build-VioletCooler.ps1.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Source,
    [Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-f]{64}$')][string]$SourceSha256,
    [Parameter(Mandatory=$true)][string]$Output,
    [Parameter(Mandatory=$true)][string]$ResourceManifest
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if ($PSVersionTable.PSEdition -ne 'Core' -or -not $IsWindows -or -not [Environment]::Is64BitProcess) {
    throw 'The release compiler requires 64-bit PowerShell 7 on Windows.'
}
$compiler = [ordered]@{
    'Microsoft.CodeAnalysis.dll' = 'e7a25cbdec95390e9672659872189da368032625d784c25569617617932c145f'
    'Microsoft.CodeAnalysis.CSharp.dll' = '5e9323e98d99f669acd10705c40d985dbabeaf0984285ed32922f91df223124b'
}
$references = @(Get-ChildItem -LiteralPath (Join-Path $PSHOME 'ref') -Filter '*.dll' -File | ForEach-Object FullName)
foreach ($entry in $compiler.GetEnumerator()) {
    $file = Join-Path $PSHOME $entry.Key
    if ((Get-FileHash -LiteralPath $file).Hash -ine $entry.Value) {
        throw ('The deterministic release compiler differs: ' + $entry.Key)
    }
    $references += $file
}
Add-Type -ReferencedAssemblies $references -CompilerOptions '/nowarn:1701' -TypeDefinition @'
using System;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;

public static class VioletReleaseCompiler
{
    public static void Build(string source, string sourceDigest, string output, string[] referencePaths,
                             string[] resourceNames, string[] resourcePaths, string[] resourceDigests)
    {
        if (resourceNames.Length < 16 || resourceNames.Length != resourcePaths.Length ||
            resourceNames.Length != resourceDigests.Length || resourceNames.Distinct(StringComparer.Ordinal).Count() != resourceNames.Length)
            throw new InvalidDataException("Invalid resource inventory.");
        var resources = resourceNames.Select((name, index) => {
            byte[] bytes = File.ReadAllBytes(resourcePaths[index]);
            string digest = Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant();
            if (digest != resourceDigests[index]) throw new InvalidDataException("Resource digest differs: " + name);
            return new ResourceDescription(name, () => new MemoryStream(bytes, false), true);
        }).ToArray();
        byte[] sourceBytes = File.ReadAllBytes(source);
        if (Convert.ToHexString(SHA256.HashData(sourceBytes)).ToLowerInvariant() != sourceDigest)
            throw new InvalidDataException("Renderer source digest differs.");
        string text;
        using (var reader = new StreamReader(new MemoryStream(sourceBytes, false), new UTF8Encoding(false,true)))
            text = reader.ReadToEnd();
        var syntax = CSharpSyntaxTree.ParseText(text,
            new CSharpParseOptions(LanguageVersion.CSharp5), "MasterWorker.cs", Encoding.UTF8);
        var options = new CSharpCompilationOptions(OutputKind.ConsoleApplication,
            optimizationLevel: OptimizationLevel.Release, platform: Platform.X64, deterministic: true);
        var assembly = CSharpCompilation.Create("INTERLINKED.Master.Worker", new[] {syntax},
            referencePaths.Select(p => MetadataReference.CreateFromFile(p)), options);
        using (var stream = new FileStream(output, FileMode.CreateNew, FileAccess.Write)) {
            var result = assembly.Emit(stream, manifestResources: resources);
            if (!result.Success) throw new InvalidOperationException(String.Join(Environment.NewLine, result.Diagnostics));
        }
    }
}
'@
$framework = Join-Path ([Environment]::GetFolderPath([Environment+SpecialFolder]::Windows)) 'Microsoft.NET/Framework64/v4.0.30319'
$target = @('mscorlib.dll','System.dll','System.Core.dll','System.Drawing.dll' | ForEach-Object { Join-Path $framework $_ })
$target += Join-Path ([Environment]::GetFolderPath([Environment+SpecialFolder]::Windows)) 'Microsoft.NET/assembly/GAC_MSIL/System.Web.Extensions/v4.0_4.0.0.0__31bf3856ad364e35/System.Web.Extensions.dll'
$rows = @(Get-Content -Raw -LiteralPath $ResourceManifest | ConvertFrom-Json)
[VioletReleaseCompiler]::Build($Source,$SourceSha256,$Output,[string[]]$target,[string[]]$rows.name,[string[]]$rows.path,[string[]]$rows.sha256)
