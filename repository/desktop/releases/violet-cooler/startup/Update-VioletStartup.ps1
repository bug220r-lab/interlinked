# Public entry point. Run from an ordinary 64-bit Windows PowerShell 5.1 session.
[CmdletBinding(DefaultParameterSetName='Verify')]
param(
    [Parameter(ParameterSetName='Verify')][switch]$Verify,
    [Parameter(Mandatory=$true,ParameterSetName='Preflight')][switch]$Preflight,
    [Parameter(Mandatory=$true,ParameterSetName='Apply')][switch]$Apply,
    [Parameter(Mandatory=$true,ParameterSetName='Preflight')]
    [Parameter(Mandatory=$true,ParameterSetName='Apply')][ValidateNotNullOrEmpty()][string]$PublicationReceipt
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = [Security.Principal.WindowsPrincipal]::new($identity)
if ($PSVersionTable.PSEdition -ne 'Desktop' -or -not [Environment]::Is64BitProcess -or
    $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Run Update-VioletStartup.ps1 in a normal 64-bit Windows PowerShell 5.1 session.'
}
$system = [Environment]::GetFolderPath([Environment+SpecialFolder]::System)
$powershell = Join-Path $system 'WindowsPowerShell\v1.0\powershell.exe'
$mode = $PSCmdlet.ParameterSetName
if ($mode -ne 'Verify') {
    $PublicationReceipt = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($PublicationReceipt)
}
if ('VioletStartupSourceReadLock' -as [type]) {
    # A fresh no-profile process also supports repeated invocations in one console.
    $replay = @('-NoProfile','-NonInteractive','-File',$PSCommandPath,('-'+$mode))
    if ($mode -ne 'Verify') { $replay += @('-PublicationReceipt',$PublicationReceipt) }
    & $powershell @replay
    if ($LASTEXITCODE -ne 0) { throw 'The startup check failed. See the reported error.' }
    return
}
# Read-only handles disallow writes and ancestor replacement throughout both
# processes. The administrator child compiles only the pinned in-memory units.
Add-Type -TypeDefinition @'
using System;
using System.IO;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;
public sealed class VioletStartupSourceReadLock:IDisposable {
 [StructLayout(LayoutKind.Sequential)] struct Info { public uint Attributes,CreationLow,CreationHigh,AccessLow,AccessHigh,WriteLow,WriteHigh,Volume,SizeHigh,SizeLow,Links,IndexHigh,IndexLow; }
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)] static extern SafeFileHandle CreateFile(string path,uint access,uint share,IntPtr security,uint disposition,uint flags,IntPtr template);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool GetFileInformationByHandle(SafeFileHandle handle,out Info value);
 readonly List<IDisposable> held=new List<IDisposable>();
 public byte[] Bytes {get;private set;}
 static void Need(bool value,string message){if(!value)throw new InvalidOperationException(message);}
 SafeFileHandle Open(string path,bool directory) {
  var h=CreateFile(path,directory?0x80u:0x80000000u,directory?3u:1u,IntPtr.Zero,3,directory?0x02200000u:0x00200000u,IntPtr.Zero);
  if(h.IsInvalid){int error=Marshal.GetLastWin32Error();h.Dispose();throw new System.ComponentModel.Win32Exception(error);}
  held.Add(h);Info info;Need(GetFileInformationByHandle(h,out info),"Cannot inspect reviewed source identity.");
  Need((info.Attributes&0x441400)==0 && (((info.Attributes&16)!=0)==directory) && (directory || info.Links==1),"Reviewed source must use ordinary unlinked paths.");return h;
 }
 public VioletStartupSourceReadLock(string path) {
  try {
   Need(Path.IsPathRooted(path) && !path.StartsWith(@"\\") && !path.Substring(Path.GetPathRoot(path).Length).Contains(":"),"Reviewed source requires an absolute local path.");
   Need(String.Equals(path,Path.GetFullPath(path),StringComparison.OrdinalIgnoreCase),"Reviewed source path must be canonical.");
   var chain=new List<string>();for(string p=Path.GetDirectoryName(path);p!=null;p=Path.GetDirectoryName(p))chain.Add(p);chain.Reverse();foreach(string p in chain)Open(p,true);
   var file=new FileStream(Open(path,false),FileAccess.Read);held.Add(file);Need(file.Length>0 && file.Length<=1048576,"Reviewed helper source size differs.");
   Bytes=new byte[(int)file.Length];int position=0;while(position<Bytes.Length){int count=file.Read(Bytes,position,Bytes.Length-position);Need(count>0,"Reviewed source truncated.");position+=count;}
  } catch {Dispose();throw;}
 }
 public void Dispose(){for(int i=held.Count-1;i>=0;i--)held[i].Dispose();held.Clear();}
}
'@
$pins = [ordered]@{
    'Invoke-VioletStartupBinding.ps1' = '042daf981f06e1bf5138e7adace8a1242eddcba82b7c3ac9d9e554792ec94cab'
    'StartupBinding.cs' = 'b80b1472b5c145dbea53831d46356f8763a2fd4eb61e4a00e78bfcfb9a6a0078'
    'VioletStartupUpgrade.cs' = '796691d34f75d095c27a52601c0f09869be8e55d0f7fdea35afe6a2c1fb5a49f'
}
$locks = [Collections.Generic.List[IDisposable]]::new()
$sha = [Security.Cryptography.SHA256]::Create()
try {
    foreach ($entry in $pins.GetEnumerator()) {
        $lock = [VioletStartupSourceReadLock]::new((Join-Path $PSScriptRoot $entry.Key))
        $locks.Add($lock)
        $digest = [BitConverter]::ToString($sha.ComputeHash($lock.Bytes)).Replace('-','').ToLowerInvariant()
        if ($digest -cne $entry.Value) { throw ('Release source digest differs: ' + $entry.Key) }
    }
    $runner = Join-Path $PSScriptRoot 'Invoke-VioletStartupBinding.ps1'
    $normalArguments = @('-NoProfile','-NonInteractive','-File',$runner,'-Operation')
    $evidence = @()
    if ($mode -ne 'Verify') {
        $lock = [VioletStartupSourceReadLock]::new($PublicationReceipt)
        $locks.Add($lock)
        $receiptHash = [BitConverter]::ToString($sha.ComputeHash($lock.Bytes)).Replace('-','').ToLowerInvariant()
        $evidence = @('-PublicationReceipt',$PublicationReceipt,'-ReceiptSha256',$receiptHash)
    }
    $initial = if ($mode -eq 'Verify') { 'Verify' } else { 'Preflight' }
    $arguments = $normalArguments + @($initial) + $evidence
    $readback = & $powershell @arguments
    if ($LASTEXITCODE -ne 0) { throw 'The normal-user inspection or publication preflight failed.' }
    $result = ($readback -join [Environment]::NewLine) | ConvertFrom-Json
    if ($mode -ne 'Apply' -or $result.Status -ceq 'ALREADY_BOUND') { $result; return }
    if ($result.Status -cne 'PREFLIGHT_PASS' -or
        $result.BeforeSha256 -cne '8017d6093506d045b7bb42c05ac0cf51ef6e048126c3a5a4e8d3058b7e462239' -or
        $result.AfterSha256 -cne 'cf67eb99f587da80d94845f073f032ba1caafc83001a83cc690abb8dc4428584') {
        throw 'The normal-user preflight did not establish the exact upgrade.'
    }
    # File names are canonical, ordinary locked local paths; quotes and trailing
    # slashes cannot occur in their names. No command text is passed to UAC.
    $elevated = @('-NoProfile','-NonInteractive','-File',('"'+$runner+'"'),
        '-Operation','Complete','-PublicationReceipt',('"'+$PublicationReceipt+'"'),'-ReceiptSha256',$receiptHash)
    $process = Start-Process -FilePath $powershell -Verb RunAs -WindowStyle Hidden -WorkingDirectory $system -ArgumentList $elevated -PassThru -Wait
    if ($process.ExitCode -eq 3) {
        throw 'Protected rollback requires review. The original backup is in the protected startup folder under startup.json.before-app-worker-binding-*.' 
    }
    if ($process.ExitCode -ne 0) { throw 'The protected update failed. Verify the enrollment and review the retained backup before retrying.' }
    $verifyArguments = $normalArguments + @('Verify')
    $readback = & $powershell @verifyArguments
    if ($LASTEXITCODE -ne 0) { throw 'The protected update finished, but its normal-user verification failed.' }
    $confirmed = ($readback -join [Environment]::NewLine) | ConvertFrom-Json
    if ($confirmed.Status -cne 'ALREADY_BOUND' -or $confirmed.AfterSha256 -cne $result.AfterSha256) {
        throw 'The installed startup binding differs after the protected update.'
    }
    $result.Status = 'APPLIED'
    $result
} finally {
    for ($i=$locks.Count-1; $i -ge 0; $i--) { $locks[$i].Dispose() }
    $sha.Dispose()
}
