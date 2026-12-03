# Violet cooler 1.2.0 for Windows x64

Violet Web displays the title of the current Blender animation above the status badge. The original aperture artwork sits behind the dashboard, with subdued card faces and smoother moving connections. All fourteen Violet performances retain their original frames and timing.

The local and MSI model cards distinguish loaded models, requests observed by a node and requests sent by the coordinator. An older compatible MSI node can expose residency while its request coverage remains unknown. During a short interruption, the card can show when a model was last seen.

## Files

| Package member | Installed kit destination |
| --- | --- |
| `INTERLINKED.Master.Worker.exe` | `INTERLINKED-Desktop/INTERLINKED.Master.Worker.exe` |
| `INTERLINKED.Master.Worker.exe.config` | `INTERLINKED-Desktop/INTERLINKED.Master.Worker.exe.config` |
| `INTERLINKED-App/interlinked_ai.py` | `INTERLINKED-App/interlinked_ai.py` |
| `INTERLINKED-App/interlinked_ai_node.py` | `INTERLINKED-App/interlinked_ai_node.py` |

Check the external ZIP SHA-256 before extracting, then verify the listed payloads against `SHA256SUMS.txt`. The two Python files target the workstation kit. The existing MSI installation can continue supplying its supported inventory data.

## Deployment

Use the compatible kit’s reviewed publication procedure for the desktop worker, both workstation modules and their matching desktop and GUI seals. Rebind the existing protected startup enrollment to the new worker digest, then reopen the host through its usual launcher. Release builds require .NET Framework 4.8. The published 1.1.0 startup add-on is specific to the original worker digest.

The source tag includes deterministic build steps, the editable Blender scene generator, the matching PNG, native tests and workstation detection fixtures. [Tagged source and rebuild guide](https://github.com/bug220r-lab/interlinked/tree/violet-cooler-worker-v1.2.0/repository/desktop/releases/violet-cooler)
