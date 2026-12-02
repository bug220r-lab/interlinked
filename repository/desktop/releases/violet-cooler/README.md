# Violet cooler worker

This Windows x64 renderer composites Violet into the existing 480 × 480 INTERLINKED dashboard. It plays fourteen Blender animations at 30 fps. The desktop host supplies the activity state and telemetry and owns the cooler connection.

| Behavior | State IDs |
| --- | --- |
| Loops | `legacy_neutral`, `legacy_working`, `legacy_waiting`, `legacy_failure`, `new_thinking`, `new_reviewing`, `new_listening`, `new_speaking`, `new_reconnecting`, `new_resting`, `new_concerned` |
| Plays once and holds the final pose | `new_success`, `new_finished`, `new_greeting` |

The release executable contains 678 display frames. Each state has a hash-pinned stream of losslessly compressed frame differences. Two earlier artwork resources provide fallback behavior. The worker keeps at most two new animation sheets decoded at once.

## Build

Extract the Windows worker ZIP into a new folder. The build script verifies the executable and configuration, reads all sixteen artwork resources from that executable, checks their individual SHA-256 hashes, and compiles the release source against .NET Framework. Use 64-bit Windows PowerShell 5.1 with .NET Framework 4.8 and its x64 C# compiler installed.

From this source directory, choose a new build directory and run the following command.

```powershell
.\Build-VioletCooler.ps1 -ReleaseDirectory C:\Temp\violet-release -OutputDirectory C:\Temp\violet-build
```

| Published file | SHA-256 |
| --- | --- |
| `INTERLINKED.Master.Worker.exe` | `1c58b54eef7facb98784a9a43e5ef4364318d50caf83ba61d934d750ee1a2efd` |
| `INTERLINKED.Master.Worker.exe.config` | `b6ff826d857bb05bbba0ed874a733429c0f78f41ac696cfed128fcbd33c5cd7b` |

## Test

The test compares all 678 rendered frames with the published worker, checks loop and hold behavior, and runs the rebuilt executable’s native self-test using synthetic data. It writes a dashboard preview and packet fixture into the chosen test directory. These checks run offline.

```powershell
.\Test-VioletCooler.ps1 -ReleaseDirectory C:\Temp\violet-release -BuildDirectory C:\Temp\violet-build -OutputDirectory C:\Temp\violet-test
```

The test also reports whether the two executables have identical PE bytes after excluding the compiler-generated COFF timestamp and module-version ID. Add `-RequireEquivalentImage` to require that match when using the release toolchain.

## Deployment

This worker belongs to a compatible INTERLINKED installation. Production deployment uses the existing guarded publisher, desktop checksum manifest, and protected startup binding.

## Automatic startup at sign-in

Use the startup add-on to reconnect this worker and its live temperature display when the enrolled Windows user signs in. The guide covers first-time enrollment, upgrading an existing Quiet Orbit enrollment, and verifying an already-enabled installation. [Setup instructions](startup/README.md) · [Download the startup add-on](https://github.com/bug220r-lab/interlinked/releases/download/violet-cooler-worker-v1.1.0/violet-cooler-startup-1.1.0-windows-x64.zip)
