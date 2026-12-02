# Internal entry point. Update-VioletStartup.ps1 holds this exact script, its
# sources and the local publication evidence across the normal/UAC boundary.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidateSet('Verify','Preflight','Complete')][string]$Operation,
    [string]$PublicationReceipt,
    [string]$ReceiptSha256
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if ($PSVersionTable.PSEdition -ne 'Desktop' -or -not [Environment]::Is64BitProcess) { throw 'Use Windows PowerShell 5.1 x64.' }
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$admin = ([Security.Principal.WindowsPrincipal]::new($identity)).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if ($admin -ne ($Operation -eq 'Complete')) { throw 'Only the protected completion runs with administrator approval.' }

function Read-Pinned([string]$Path, [string]$Digest) {
    if ($Digest -cnotmatch '^[a-f0-9]{64}$' -or -not [IO.Path]::IsPathRooted($Path) -or
        $Path -ne [IO.Path]::GetFullPath($Path) -or $Path.StartsWith('\\') -or $Path.Substring(3).Contains(':')) {
        throw 'Expected a pinned ordinary local input.'
    }
    $stream = [IO.File]::Open($Path, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)
    try {
        if ($stream.Length -le 0 -or $stream.Length -gt 1048576) { throw 'Input length exceeds the reviewed bound.' }
        $buffer = [IO.MemoryStream]::new()
        try { $stream.CopyTo($buffer); $bytes = $buffer.ToArray() } finally { $buffer.Dispose() }
        $sha = [Security.Cryptography.SHA256]::Create()
        try { $hash = [BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-','').ToLowerInvariant() } finally { $sha.Dispose() }
        if ($hash -cne $Digest) { throw 'The held input differs from its reviewed digest.' }
        return ,$bytes
    } finally { $stream.Dispose() }
}

$sourcePins = [ordered]@{
    'StartupBinding.cs' = 'b80b1472b5c145dbea53831d46356f8763a2fd4eb61e4a00e78bfcfb9a6a0078'
    'VioletStartupUpgrade.cs' = '796691d34f75d095c27a52601c0f09869be8e55d0f7fdea35afe6a2c1fb5a49f'
}
$utf8 = [Text.UTF8Encoding]::new($false,$true)
$units = foreach ($entry in $sourcePins.GetEnumerator()) {
    $utf8.GetString((Read-Pinned (Join-Path $PSScriptRoot $entry.Key) $entry.Value))
}
$publication = $null
if ($Operation -ne 'Verify') { $publication = Read-Pinned $PublicationReceipt $ReceiptSha256 }

# In the elevated process keep compiler input, output and response files in a
# new admin-only directory. The compiler receives local Framework references.
$work = $null
$provider = $null
$temporary = $null
try {
    if ($admin) {
        $tempRoot = Join-Path ([Environment]::GetFolderPath([Environment+SpecialFolder]::Windows)) 'Temp'
        $candidate = Join-Path $tempRoot ('INTERLINKED-Violet-' + [Guid]::NewGuid().ToString('N'))
        $acl = [Security.AccessControl.DirectorySecurity]::new()
        $acl.SetSecurityDescriptorSddlForm('O:BAG:BAD:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)')
        if ([IO.Directory]::Exists($candidate) -or [IO.File]::Exists($candidate)) { throw 'Select a fresh compiler directory.' }
        $created = [IO.Directory]::CreateDirectory($candidate, $acl)
        if (($created.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0 -or
            $created.GetAccessControl().GetSecurityDescriptorSddlForm([Security.AccessControl.AccessControlSections]'Owner,Group,Access') -cne
            'O:BAG:BAD:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)') { throw 'Cannot obtain a protected compiler directory.' }
        $work = $created.FullName
    } else {
        $work = [IO.Directory]::CreateDirectory((Join-Path ([IO.Path]::GetTempPath()) ('INTERLINKED-Violet-' + [Guid]::NewGuid().ToString('N')))).FullName
    }
    $temporary = [CodeDom.Compiler.TempFileCollection]::new($work, $false)
    $parameters = [CodeDom.Compiler.CompilerParameters]::new()
    $parameters.TempFiles = $temporary
    $parameters.OutputAssembly = Join-Path $work 'Binding.dll'
    $parameters.GenerateInMemory = $true
    $parameters.CompilerOptions = '/platform:x64 /optimize'
    $fx = [Runtime.InteropServices.RuntimeEnvironment]::GetRuntimeDirectory()
    foreach ($name in 'System.dll','System.Core.dll','System.Management.dll') {
        [void]$parameters.ReferencedAssemblies.Add((Join-Path $fx $name))
    }
    $web = [Reflection.Assembly]::Load('System.Web.Extensions, Version=4.0.0.0, Culture=neutral, PublicKeyToken=31bf3856ad364e35')
    [void]$parameters.ReferencedAssemblies.Add($web.Location)
    $provider = [Microsoft.CSharp.CSharpCodeProvider]::new()
    $compiled = $provider.CompileAssemblyFromSource($parameters, [string[]]$units)
    if ($compiled.Errors.HasErrors) { throw (($compiled.Errors | ForEach-Object { $_.ErrorText }) -join [Environment]::NewLine) }
    $binding = $compiled.CompiledAssembly.GetType('StartupBinding', $true)
    if ($Operation -eq 'Verify') { $result = $binding::VerifyEnrollment() }
    else { $result = $binding::UpgradeEnrollment(($Operation -eq 'Complete'), $publication) }
    [ordered]@{ Status=$result.Status; BeforeSha256=$result.BeforeSha256; AfterSha256=$result.AfterSha256;
                VerifiedGuiFiles=$result.VerifiedGuiFiles; VerifiedDesktopFiles=10 } | ConvertTo-Json -Compress
} catch {
    $exception = $_.Exception
    while ($null -ne $exception) {
        if ($exception.Message -like '*ROLLBACK REQUIRES REVIEW*') { [Console]::Error.WriteLine($exception.Message); exit 3 }
        $exception = $exception.InnerException
    }
    throw
} finally {
    if ($provider) { $provider.Dispose() }
    if ($temporary) { $temporary.Delete(); $temporary.Dispose() }
    if ($work) {
        [IO.File]::Delete((Join-Path $work 'Binding.dll'))
        [IO.Directory]::Delete($work, $false)
    }
}
