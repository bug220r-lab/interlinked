# Violet cooler worker

This Windows x64 renderer composites Violet into the existing 480 × 480 INTERLINKED dashboard. It plays fourteen Blender animations at 30 fps. The desktop host supplies the activity state and telemetry and owns the cooler connection.

In the Violet Web layout, a centered caption shows the title of the animation currently playing. For example, a listening cue displays **Listening** and a completed task can display **Finished**. The caption clears when the renderer shows a Live Mini capture or falls back to older artwork.

| Behavior | State IDs |
| --- | --- |
| Loops | `legacy_neutral`, `legacy_working`, `legacy_waiting`, `legacy_failure`, `new_thinking`, `new_reviewing`, `new_listening`, `new_speaking`, `new_reconnecting`, `new_resting`, `new_concerned` |
| Plays once and holds the final pose | `new_success`, `new_finished`, `new_greeting` |

The release executable contains 678 display frames. Each state has a hash-pinned stream of losslessly compressed frame differences. Two earlier artwork resources provide fallback behavior. The worker keeps at most two new animation sheets decoded at once.

## Build

Extract the published 1.1.0 Windows worker ZIP into a new folder. The build script verifies its executable, configuration and all sixteen embedded artwork resources, then compiles the caption renderer with that artwork. Use 64-bit Windows PowerShell 5.1 with .NET Framework 4.8 and its x64 C# compiler installed. [Download the 1.1.0 build input](https://github.com/bug220r-lab/interlinked/releases/tag/violet-cooler-worker-v1.1.0)

From this source directory, choose a new build directory and run the following command.

```powershell
.\Build-VioletCooler.ps1 -ReleaseDirectory C:\Temp\violet-release -OutputDirectory C:\Temp\violet-build
```

| Published 1.1.0 input | SHA-256 |
| --- | --- |
| `INTERLINKED.Master.Worker.exe` | `1c58b54eef7facb98784a9a43e5ef4364318d50caf83ba61d934d750ee1a2efd` |
| `INTERLINKED.Master.Worker.exe.config` | `b6ff826d857bb05bbba0ed874a733429c0f78f41ac696cfed128fcbd33c5cd7b` |

## Test

The offline tests compare all 678 portrait frames with the published worker and check loop and hold behavior. They also check the fourteen titles, read the expected “Neutral” glyphs from a rendered Web panel, and compare the surrounding pixels, the other layouts, Live Mini and fallback artwork with the 1.1.0 renderer. The native self-test writes a dashboard preview and packet fixture into the chosen test directory.

```powershell
.\Test-VioletCooler.ps1 -ReleaseDirectory C:\Temp\violet-release -BuildDirectory C:\Temp\violet-build -OutputDirectory C:\Temp\violet-test
```

The test reports PE equivalence after excluding the compiler-generated COFF timestamp and module-version ID. The caption implementation changes the executable, so the result for this build is `False`. To reproduce the published binary with `-RequireEquivalentImage`, use the original source and tests from the release tag. [Tagged 1.1.0 source](https://github.com/bug220r-lab/interlinked/tree/violet-cooler-worker-v1.1.0/repository/desktop/releases/violet-cooler)

## Deployment

This worker belongs to a compatible INTERLINKED installation. Production deployment uses the existing guarded publisher, desktop checksum manifest, and protected startup binding.

## Automatic startup at sign-in

The published startup 1.1.0 add-on binds the original 1.1.0 worker digest listed above. A deployment of the caption build requires a separately reviewed publication and startup binding for the exact new executable. The add-on guide covers the original worker’s first-time enrollment, Quiet Orbit upgrade and verification. [1.1.0 setup guide](startup/README.md) · [Published add-on for 1.1.0](https://github.com/bug220r-lab/interlinked/releases/download/violet-cooler-worker-v1.1.0/violet-cooler-startup-1.1.0-windows-x64.zip)
