# Quiet Orbit cooler worker 1.0.0

Quiet Orbit is a six-second Violet animation for the INTERLINKED cooler display. The worker plays 180 Blender frames at 30 fps for neutral, working and resting states. Eleven other reactions use the existing artwork. The renderer composites the character into the native 480 × 480 dashboard.

The Windows x64 ZIP contains the verified worker, its .NET Framework 4.8 configuration, this guide and SHA-256 checksums. It is a **renderer component** for a compatible INTERLINKED installation. The desktop host supplies the display state and owns the connection to the cooler. Production updates use the kit’s guarded publisher, desktop seal and startup binding. Copying the executable over a running kit would invalidate those bindings.

## Check the download

Download the ZIP and its companion SHA-256 file from the [release page](https://github.com/bug220r-lab/interlinked/releases/tag/quiet-orbit-worker-v1.0.0). Compare the ZIP digest with the companion file using `Get-FileHash -Algorithm SHA256`. Extract to a new folder, then compare the two worker files and this guide with the included `SHA256SUMS.txt`.

| File | SHA-256 |
| --- | --- |
| `INTERLINKED.Master.Worker.exe` | `dbbb3f2fa3c6379f9e2d7dbba4c54302bfd8098d400ce59552fc5718f7612ae5` |
| `INTERLINKED.Master.Worker.exe.config` | `b6ff826d857bb05bbba0ed874a733429c0f78f41ac696cfed128fcbd33c5cd7b` |

## Build from source

The [tagged source directory](https://github.com/bug220r-lab/interlinked/tree/quiet-orbit-worker-v1.0.0/repository/desktop/releases/quiet-orbit) contains the exact C# source and build script. In 64-bit Windows PowerShell 5.1 on a machine with .NET Framework 4.8, set the two paths below and run the script from that source directory. The build reads both embedded art resources from the verified release executable, checks their hashes, and uses the Windows C# compiler to embed the same resources in the rebuilt worker. The output includes a `build-inputs` folder with the extracted artwork. Compiler-generated metadata can change the rebuilt executable’s SHA-256.

```powershell
.\Build-QuietOrbit.ps1 -ReleaseDirectory C:\Temp\quiet-orbit-download -OutputDirectory C:\Temp\quiet-orbit-build
```

For an offline native smoke test, pass a new fixture directory to the rebuilt executable. The test generates a synthetic preview, a packet fixture and a JSON result. It needs no running desktop session or cooler connection.

```powershell
& C:\Temp\quiet-orbit-build\INTERLINKED.Master.Worker.exe --self-test C:\Temp\quiet-orbit-check
```
