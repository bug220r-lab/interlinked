# INTERLINKED ↔ StarNet CLI connector

This optional connector exports an explicit task and approved text snapshot from INTERLINKED, then can run one explicitly selected existing StarNet agent against a separate working copy. Codex coordinates the task and reviews evidence; INTERLINKED owns source approval, snapshots and apply/save boundaries; StarNet owns its existing agents and model execution. The connector never applies changes or saves to MSI.

The concrete **INTERLINKED — Read library catalog** recipe is included. INTERLINKED runs the existing verified read-only catalog helper; StarNet summarizes its generated data. No model needs permission to invoke the library client, scan MSI, or read credentials.

## Install and boundaries

Development entrypoint is `repository/starnet/interlinked_starnet.py`. The optional installed location is `<kit>/INTERLINKED-StarNet/`, beside `INTERLINKED-App/`. The shared loader validates all six connector members against `STARNET-CHECKSUMS.json`, then the exact 28-member GUI v11 or 30-member GUI v12 peer app seal and its `auditSha256` against the kit's media audit before importing existing Workspaces/configuration helpers. Source-layout use is development evidence; package publication and live acceptance are separate checks. Entry points support the sealed embedded Python with `-I -B`, without adding directories to `sys.path`.

Use an ordinary owned packet store outside source/live state and outside any Git checkout, for example `%LOCALAPPDATA%/STARNET-INTERLINKED/TaskPackets`. The connector creates a store owner marker and refuses a nonempty unowned store. Each operation uses a fresh random 32-character lowercase hexadecimal ID. An existing ID is never overwritten or redispatched, even if its last state is incomplete.

The working copy is **not an OS sandbox**. A `trusted-project` StarNet agent retains its other existing approved project folders and capabilities. Review those grants. The connector requires `approvalMode=ask`, an explicit existing agent/provider/model, an exact-copy trust grant, reviewed provider endpoint host evidence and pinned CLI/station state. It does not grant trust, approve prompts, select a default agent, change models/providers, start a station, or handle credentials.

## Read status without starting anything

```powershell
python -B .\repository\starnet\interlinked_starnet.py status --cli-root "$env:LOCALAPPDATA\StarNet"
```

The adapter invokes bundled `node.exe` + `bin/starnet.js` directly with `--no-spawn --host 127.0.0.1 --json`. Offline status returns exit 3. No bare `starnet` call is made; a bare CLI may start a station. The selected existing desktop station must already be running for `run`.

## Export one approved project

Write a small UTF-8 task file stating scope and acceptance criteria, then:

```powershell
python -B .\repository\starnet\interlinked_starnet.py export --state "C:\Users\Jude\Documents\MSI-Project-Library\INTERLINKED-GUI-State" --project interlinked-ai-source --store "$env:LOCALAPPDATA\STARNET-INTERLINKED\TaskPackets" --id <32-hex-id> --task-file <absolute-task-file>
```

Approval must already exist in INTERLINKED for that exact registered root. The adapter reads owner-bound MASTER and Workspaces state without constructing the mutating Workspaces service. It reuses `_project`, `scan`, `relative`, `text_bytes` and ordinary-path checks. Supported UTF-8 text only; credential names/content, private history, `.handoff`, `.git`, runtime/build trees, links, hardlinks and offline placeholders are excluded/refused by those existing guards. Existing limits remain 2,000 files, 512 KiB per file, 16 MiB total.

Original bytes (including BOM/newlines) are copied into `baseline/` and `work/`. Two source scans and an approval-state recheck detect ordinary concurrent changes. `task.json` and `export-receipt.json` bind the task, source manifest, source hash and registry revision. An interrupted export has no completed receipt and cannot run. These guards detect changes; they are not an adversarial filesystem sandbox.

## Run one reviewed existing agent

1. In StarNet's native **Projects → Add**, select this packet's exact `work` directory. Inspect the granted root. StarNet's supported `POST /api/projects/bless {path}` UI route proposes the nearest Git root, so a packet below a checkout can grant the checkout instead. Never bypass this by editing `permissions.allow.json` or using API tokens.
2. Generate a read-only proposal:

```powershell
python -B .\repository\starnet\interlinked_starnet.py preflight --packet <absolute-packet> --cli-root "$env:LOCALAPPDATA\StarNet" --station-root "$env:APPDATA\ai.skynet.harness\workspaces" --agent reviewer
```

3. Review and save that JSON as a separate review file. Require `exactCopyTrusted:true`, the exact expected `resolvedProjectRoot`, existing `trusted-project` / `ask` agent and desired provider/model. Inspect the existing station grants. Set `reviewed:true`, `existingGrantsReviewed:true`, the exact existing `stationPort`, `endpoint:{"scheme":"http","host":"<verified-host>","port":11434}`, and a concrete `endpointEvidence` description of the source/observation. Provider name `ollama` alone does not prove locality. Obtain endpoint metadata from the existing UI/supported provider API; do not open credential stores to fill it.
4. Run explicitly:

```powershell
python -B .\repository\starnet\interlinked_starnet.py run --packet <absolute-packet> --cli-root "$env:LOCALAPPDATA\StarNet" --station-root "$env:APPDATA\ai.skynet.harness\workspaces" --review <absolute-reviewed-json> --timeout 300
```

The connector hashes bundled Node and the installed application/package code dependency trees. It joins projects metadata with standing `path:*` authority, refuses an ancestor in place of the exact copy, checks the live agent wire, and binds the explicit station port. Prompt text goes through stdin (`-p -`), not a shell. `--yes` is never supplied. StarNet's own timeout cancels its run; a further bounded process deadline protects against a hung CLI. A killed CLI cannot prove that the station run stopped, so the receipt remains uncertain.

Before dispatch and after the terminal result, the connector verifies the station's owner record, the OS-observed listener PID/port, exact Windows process creation time and bundled Node image. Fresh exact-port status must report the reviewed workspace and agent/provider/model, bracketed by the same process identity. Approximate process metadata, stale startup-log listener hints, process swaps or unavailable observations cannot establish completion.

`run-intent.json` is exclusively created before model dispatch. `run-stdout.txt`, `run-stderr.txt` and `run-receipt.json` retain bounded evidence. `MODEL_COMPLETED` requires terminal `proven:true`, `outcome:succeeded`, matching run identity/station and process exit 0. It means the model completed; `testsPassed` remains null and `sourceApplied` false. A proven failure exits 1; uncertainty exits 3. Inspect/reconcile retained `runId`/station history after interruption. Never create another ID just to retry an uncertain operation. There is no automatic replay or cleanup.

StarNet 0.15 can return an explicit `station.workspace:null` when a port is supplied. The connector accepts that specific schema only with the fresh workspace/status and unchanged station-process proof described above. A missing or conflicting workspace remains uncertain. Receipts retain the process identity and whether workspace evidence came from fresh status. This does not retroactively change earlier uncertain receipts; reconciliation remains separate evidence.

Review changes under `work/` against `baseline/` and independently execute the appropriate checks before deciding to apply anything using the owning project's normal workflow. This connector has no apply command or automatic ingestion into INTERLINKED workers.

## Read-library-catalog recipe

`catalog_packet.py` runs only the existing hash-pinned catalog helper and sealed Python/client runtime. See its `--help` for the reviewed config/hash arguments. It records a fresh actual catalog count, source observation timestamp, immutable output hashes and process evidence. Its output directory is bound to `packetRoot/<operation-id>`; failed or uncertain helper work cannot masquerade as a completed observation.

Convert a **COMPLETED** catalog observation into a task packet:

```powershell
python -B .\repository\starnet\interlinked_starnet.py catalog --catalog-dir <absolute-completed-catalog-packet> --store <owned-task-store> --id <new-task-id>
```

This validates the catalog receipt, operation ID/path, bytes/hash, count and observation time, copies only reduced catalog data and retains the source receipt. It never registers the library as ordinary project context. The resulting task packet uses the same reviewed single-agent run flow.

`interlinked-catalog.recipe.json` is a portable StarNet recipe import. It has one required **Verified catalog.json contents** parameter with no default, one-shot cadence, no fixed path and no remembered count. Importing it through the native recipe UI saves a new recipe; launching is a separate action. Paste the complete `catalog.json` only after its wrapper receipt has been verified. The recipe asks for exact `observedAt`, identity, count, first five rows and honest snapshot scope. It uses supplied text and requests no tools. Recipe gear is advisory in StarNet, not an enforcement boundary.

Validate without saving or launching anything, optionally preparing a concrete prompt for review:

```powershell
& "$env:LOCALAPPDATA\StarNet\node.exe" .\repository\starnet\validate_recipe.js "$env:LOCALAPPDATA\StarNet" .\repository\starnet\interlinked-catalog.recipe.json <catalog.json> <new-prompt.txt>
```

The validator calls installed 0.15 `Recipes.validateImport` and `fillTask`; it never calls `importRecipe`. Generated prompts still require a verified completed source receipt; the shape validator is not a catalog verifier.

## Workflow compatibility and validation

The saved SOFTWARE · BUILD & TEST line preserves the PM → Engineer → Tester design. The 0.15 `flow run` CLI sends text/line only; it does not bind per-job projectRoot, accept an external idempotency key or apply the single-agent timeout. This connector therefore does not dispatch whole workflows. Codex can explicitly coordinate reviewed individual agent tasks with distinct completed snapshots; it must not silently replay uncertain stages. No new agent or workflow is installed.

Synthetic tests use temporary registries, snapshots, fake CLI processes and a no-inference import validator:

```powershell
python -B -m unittest discover -s repository/starnet -p "test_*.py" -v
```

Tests cover owner/approval refusal, byte-preserving exports, exclusions, source-change detection, tampered/linked trees, exact standing trust versus remembered metadata, review drift, immutable dispatch intent, model completion semantics, Unicode stdin, output limits and a child that never reads stdin. A Windows sandbox may deny creating the hardlink fixture; run that fixture normally to distinguish fixture setup restrictions from guard behavior. Installed package checks, actual model behavior, saved native recipe and user acceptance must be recorded separately.
