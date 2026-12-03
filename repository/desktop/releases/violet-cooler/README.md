# Violet cooler worker 1.2.0

Violet Web names the animation currently on screen and draws its live model cards, captions and connections over an original 480 × 480 Blender aperture plate. The worker retains the fourteen 30 fps performances from 1.1.0. Greeting, Success and Finished play once and hold their final poses. The other eleven loop.

The workstation coordinator and node report model residency separately from observed requests. Command Deck, Violet Focus and Violet Web present separate local and MSI model readouts. A reachable older node can report that an Ollama model is loaded while its request activity remains unknown. A brief sampling gap can show a dated prior observation. Host failure, expiration and a future timestamp all clear unsupported claims.

## Package

The Windows x64 package contains the worker, its configuration, both workstation Python modules and a checksum list. This is a component for the compatible installed INTERLINKED kit. Its protected startup enrollment, GUI seal and desktop seal must match the exact deployment. The 1.1.0 startup add-on admits its original worker digest. [Package contents and deployment](COMPONENT.md)

## Rebuild

Use 64-bit Windows PowerShell 5.1, .NET Framework 4.8 and 64-bit PowerShell 7 with the pinned Roslyn 5.0 compiler libraries. The reference build used PowerShell 7.6.9. The build script checks the compiler libraries, renderer source, input worker, configuration and artwork. An optional `-PowerShell7` parameter accepts the path to the matching `pwsh.exe`.

Use the extracted 1.1.0 or 1.2.0 worker ZIP as the release input. The build retains the fourteen compact animation resources and both earlier artwork resources, then embeds the tagged aperture PNG. It requires the rebuilt executable to match the exact published 1.2.0 SHA-256. Build and test outputs each require a new directory.

```powershell
.\Build-VioletCooler.ps1 -ReleaseDirectory C:\Temp\violet-1.1.0 -OutputDirectory C:\Temp\violet-build
```

| File | SHA-256 |
| --- | --- |
| 1.1.0 artwork input executable | `1c58b54eef7facb98784a9a43e5ef4364318d50caf83ba61d934d750ee1a2efd` |
| 1.2.0 executable | `100bebb9cf991e5cd860b5a4324fe3a63a6852d564cd0a822e7f528dbc3e9127` |
| Worker configuration | `b6ff826d857bb05bbba0ed874a733429c0f78f41ac696cfed128fcbd33c5cd7b` |
| Aperture PNG | `5f9cb0c1adfb8e840ca83ff01ba0e406d5dfe340aba366f6015a679de72887a7` |

## Test

The artwork regression suite uses the original 1.1.0 worker as its independent reference. It compares all 678 portrait frames, verifies the loop and hold boundaries, checks the caption and panel composition, and runs the native synthetic self-test. The model fixtures also exercise host identity, occupancy, stale data, request transitions and the three dashboard layouts. The Python tests use disposable state and a loopback HTTP fixture.

```powershell
.\Test-VioletCooler.ps1 -ReleaseDirectory C:\Temp\violet-1.1.0 -BuildDirectory C:\Temp\violet-build -OutputDirectory C:\Temp\violet-test -RequireEquivalentImage
python -B -m unittest discover -s tests -p 'test_*.py'
```

## Edit the Blender plate

The procedural Blender source builds an editable aperture housing using mesh geometry, materials, lights and a camera. From this source directory, use a new output folder with Blender 5.3. The CPU render produces `Violet-Aperture.blend` and `Violet-Aperture-Plate.png`. The latter reproduces the tagged `Violet.AperturePlate.png` on the reference workstation.

```powershell
$art = (New-Item -ItemType Directory -Path C:\Temp\violet-art).FullName
blender --background --factory-startup --python-exit-code 1 --python .\art\build_chamber.py -- $art
```
