# Violet cooler startup add-on 1.1.0

Use this add-on with the **installed INTERLINKED kit on its reviewed Windows x64 workstation**. The worker renders Violet and the live dashboard. The startup add-on lets the normal INTERLINKED desktop host reconnect the display when the enrolled user signs in. It also includes the source for first-time enrollment of the separately approved temperature publisher.

Download `violet-cooler-startup-1.1.0-windows-x64.zip` and its SHA-256 companion from the worker release. Verify the archive with `Get-FileHash -Algorithm SHA256`, extract it into a new local folder, and check the files against `SHA256SUMS.txt`. The worker and its matching configuration come from their own ZIP. [Worker release and downloads](https://github.com/bug220r-lab/interlinked/releases/tag/violet-cooler-worker-v1.1.0) · [Tagged startup source](https://github.com/bug220r-lab/interlinked/tree/violet-cooler-startup-v1.1.0/repository/desktop/releases/violet-cooler/startup)

## Choose the matching procedure

| Current installation | Procedure |
| --- | --- |
| The protected startup record already identifies the 1.1 worker | Verify the existing enrollment. |
| The 1.1 worker was published to an enrolled Quiet Orbit installation and startup still identifies its prior worker | Update the existing enrollment using the successful publication receipt. |
| The compatible kit and 1.1 worker are installed and the cooler has never been enrolled | Follow first-time enrollment below. |
| The startup folder or task exists but enrollment is disabled, incomplete or has different ownership or hashes | Preserve its state and use the kit's reviewed repair or recovery procedure. |

### What starts at sign-in

Enable **Start at login** in the installed INTERLINKED host. The host owns the current user's `INTERLINKED MASTER` Run entry. It starts at normal user privileges, reads the host's saved lifecycle preferences, verifies the protected opt-in and its application and worker hashes, then attempts to connect the cooler.

The separate logon task **INTERLINKED Cooler Temperatures** runs the approved fixed-function sensor publisher with elevated privileges. It uses the enrolled user's interactive token and the reviewed vendor HWINFO executable and DLL. It stores no password. A successful display connection and live temperature readings are separate observations.

## Verify or update an existing enrollment

Use a **fresh, unelevated 64-bit Windows PowerShell 5.1** window for the enrolled account. Work in the extracted ZIP root and follow your organization's script-signing policy. The package checks exact file hashes. If policy requires signatures this distribution does not provide, ask your administrator for an approved compatible distribution. Start by inspecting the current state.

```powershell
.\Update-VioletStartup.ps1 -Verify
```

`ALREADY_BOUND` means the protected enrollment matches the installed 1.1 worker. `PREVIOUS_BINDING` means the record still names the prior worker. Verification can run while the desktop host is open.

For an upgrade, first complete the kit's guarded worker publication. Keep its successful *apply* receipt, which verifies the installed targets. Save active work and close the desktop host and display writers normally before the pending-binding preflight and apply. The updater checks the 1.1 worker and configuration, desktop and GUI seals, the enrolled application and protected startup helpers. Supply the same receipt to preflight and apply.

```powershell
$receipt = Read-Host 'Full path to the successful cooler publication receipt'
.\Update-VioletStartup.ps1 -Preflight -PublicationReceipt $receipt
.\Update-VioletStartup.ps1 -Apply -PublicationReceipt $receipt
.\Update-VioletStartup.ps1 -Verify
```

Run the apply command after preflight succeeds. It requests Windows administrator approval for the protected record update. The update backs up the original record, changes the worker digest, and checks the resulting contents, file identity, and permissions. After verification returns `ALREADY_BOUND`, relaunch the normal desktop host. The existing sensor task and sign-in launcher keep their roles.

On an admission error, check the reported mismatch against the installed kit and its publication receipt. If verification after a write fails, the binding core attempts to restore and verify the original bytes. A rollback error directs you to the retained `startup.json.before-app-worker-binding-*` backup in the protected `INTERLINKED Cooler Startup` folder under Program Files. Reverting the worker itself requires the kit's paired reverse publication and matching startup binding.

## First-time enrollment

First-time setup requires the workstation and account supported by the tagged INTERLINKED desktop source, the installed kit and device configuration, the approved TRCC vendor runtime, Windows PowerShell 5.1, and the .NET Framework x64 C# compiler. The normal host must already support the cooler and its **Start at login** setting. The existing-enrollment updater admits the specific reviewed helper identities for the Quiet Orbit upgrade. For a fresh enrollment, use the local build record and installed task to verify the new helpers.

From the ZIP root select `first-time` as the source directory. If working from the tagged repository root, use `repository\desktop` instead. The builder reads the installed worker, the reviewed backend and the local vendor pins. The following checks identify the 1.1 worker and compatible deployed backend before generating any account-specific setup files. [Tagged first-time setup sources](https://github.com/bug220r-lab/interlinked/tree/violet-cooler-startup-v1.1.0/repository/desktop)

```powershell
$source = (Resolve-Path .\first-time).Path
$kit = Join-Path $env:USERPROFILE 'Documents\MSI-Project-Library'
$worker = Join-Path $kit 'INTERLINKED-Desktop\INTERLINKED.Master.Worker.exe'
$backend = Join-Path $kit 'INTERLINKED-App\interlinked_master.py'
if ((Get-FileHash -LiteralPath $worker).Hash -ine '1c58b54eef7facb98784a9a43e5ef4364318d50caf83ba61d934d750ee1a2efd') {
    throw 'The installed worker differs from the 1.1 release.'
}
if ((Get-FileHash -LiteralPath ($worker + '.config')).Hash -ine 'b6ff826d857bb05bbba0ed874a733429c0f78f41ac696cfed128fcbd33c5cd7b') {
    throw 'The installed worker configuration differs from the 1.1 release.'
}
if ((Get-FileHash -LiteralPath $backend).Hash -ine '40741fe5d27300de31c9a31cd73d1e31c91e9f47dab1b730267d5e5e89e53984') {
    throw 'The installed backend differs from the reviewed application.'
}
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$build = Join-Path $env:LOCALAPPDATA ('INTERLINKED-Startup-Build-' + [guid]::NewGuid().ToString('N'))
& (Join-Path $source 'Build-CoolerStartup.ps1') -OutputDirectory $build -UserSid $sid -ReviewedAppPath $backend
& (Join-Path $source 'Test-CoolerStartup.ps1') -BuildDirectory $build
```

Keep the resulting build directory private. It includes the local account and installation bindings. After the resource and refusal checks pass, run the generated setup and approve its UAC prompt.

```powershell
Start-Process -FilePath (Join-Path $build 'INTERLINKED.Cooler.Startup.Setup.exe') -Verb RunAs -Wait
```

Setup creates the protected Program Files folder, installs the sensor publisher, registers the owned interactive logon task, and records the opt-in after checking task state. If the reviewed vendor `TRCCAppStartup` task was enabled, setup records its prior definition and disables its automatic launch to avoid a competing display owner. Partial or existing installations require their own ownership checks.

After setup, compare the protected record's worker and app hashes to the installed files and its sensor hash to the locally built sensor.

```powershell
$startupDir = Join-Path $env:ProgramFiles 'INTERLINKED Cooler Startup'
$record = Get-Content -Raw -LiteralPath (Join-Path $startupDir 'startup.json') | ConvertFrom-Json
$buildRecord = Get-Content -Raw -LiteralPath (Join-Path $build 'build.json') | ConvertFrom-Json
if (-not $record.enabled -or $record.workerSha256 -ine (Get-FileHash -LiteralPath $worker).Hash -or
    $record.appSha256 -ine (Get-FileHash -LiteralPath $backend).Hash -or
    $record.sensorSha256 -ine $buildRecord.sensorSha256 -or
    $record.sensorSha256 -ine (Get-FileHash -LiteralPath (Join-Path $startupDir 'INTERLINKED.Sensor.Startup.exe')).Hash) {
    throw 'Installed startup bindings do not match the local build and kit.'
}
```

To disable the temperature task and protected opt-in, use the verified setup executable retained in the Program Files startup folder with its explicit `--disable` argument. The file name is recorded in `startup.json` as `setupFile`. It checks ownership, archives the opt-in and can restore the previously enabled vendor logon task after checking its identity. Change **Start at login** in the normal host if you also want to disable the desktop sign-in launcher.

## Check sign-in and the panel

For either enrollment path, these read-only checks compare the sign-in command and sensor task to the installed paths. Run them as the enrolled user. Both results should be `True`.

```powershell
$hostExe = Join-Path $env:USERPROFILE 'Documents\MSI-Project-Library\INTERLINKED-Desktop\INTERLINKED.exe'
$runKey = Get-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -ErrorAction Stop
$sensorDir = Join-Path $env:ProgramFiles 'INTERLINKED Cooler Startup'
$task = Get-ScheduledTask -TaskPath '\' -TaskName 'INTERLINKED Cooler Temperatures' -ErrorAction Stop
$action = @($task.Actions)
$trigger = @($task.Triggers)
[pscustomobject]@{
    ExactHostRunEntry = $runKey.'INTERLINKED MASTER' -ceq ('"' + $hostExe + '" --background')
    SensorTaskMatches = $task.Settings.Enabled -and $action.Count -eq 1 -and $trigger.Count -eq 1 -and
        $trigger[0].CimClass.CimClassName -eq 'MSFT_TaskLogonTrigger' -and $trigger[0].Enabled -and
        $action[0].Execute -eq (Join-Path $sensorDir 'INTERLINKED.Sensor.Startup.exe') -and
        $action[0].WorkingDirectory -eq $sensorDir -and [string]::IsNullOrEmpty($action[0].Arguments)
}
```

`ALREADY_BOUND` confirms the protected worker binding. To check a full Windows logon, save your work, sign out and back in, and confirm that the normal host starts in the tray, the physical cooler reconnects, Violet moves and live temperatures update.

## Verification evidence

The reviewed workstation already had startup enabled. Its protected binding was updated to the 1.1 worker. Both read-only sign-in checks above returned `True` on the installed workstation. The five first-time sources also built against that installed worker and backend and passed 79 native resource and refusal checks. Those checks ran without registering a task or starting hardware. First-time installation and a subsequent Windows sign-in remain separate acceptance checks.

To exercise the existing-enrollment binding core against disposable files, run the following command from the startup add-on directory in a normal Windows PowerShell 5.1 session. The output directory must be new.

```powershell
$fixture = Join-Path $env:TEMP ('Violet-Startup-Test-' + [guid]::NewGuid().ToString('N'))
.\Test-StartupSetup.ps1 -OutputDirectory $fixture
```
