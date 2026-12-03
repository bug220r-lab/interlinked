# History storage across Windows launch contexts

The installed THIS-MACHINE History controller and Python/Git dependency loaders use one installation-owned locator at:

`C:\Users\Jude\Documents\MSI-Project-Library\INTERLINKED-GUI-State\history-storage.json`

It selects the explicitly reviewed base `C:\Users\Jude\INTERLINKED-Private`, outside AppData/package caches, OneDrive, the Git checkout and managed project caches. There is no HTTP/RPC path option, environment override, automatic legacy fallback, or global Windows setting change. MSI retains its existing `%LOCALAPPDATA%\INTERLINKED` layout. Source fixtures and explicit demo roots remain synthetic.

The locator is plain JSON with exactly these fields:

```json
{
  "format": "interlinked-history-storage-locator-v1",
  "computer": "THIS-MACHINE",
  "sid": "<current Windows owner SID>",
  "kit": "C:\\Users\\Jude\\Documents\\MSI-Project-Library",
  "base": "C:\\Users\\Jude\\INTERLINKED-Private",
  "migrationReceiptSha256": "<SHA-256 of the completed private migration receipt>"
}
```

The selected base has a separate `OWNER.json` with the same computer, SID, kit and migration receipt hash, format `interlinked-history-storage-owner-v1`, and `root` instead of `base`. The locator, base, base owner marker, `History` and `HistoryRuntime` require the existing owner-only protected IPC DACL. Existing GUI state and its owner marker retain their current DACL but must belong to the same Windows SID and exact installed kit; their original `interlinked-gui-state-v1` marker is not changed.

Selection verifies ordinary ancestors and opened final physical paths, rejecting links, cloud/offline paths, unexpected redirection, Git ancestry and managed-cache placement. The initialized `History/replica` must have its exact root/role owner, valid ACTIVE generation/snapshot identities, complete semantic generation metadata, controls database and index/vector files. Python and Git dependency manifests must exist; their existing full manifest/inventory/size/hash checks still run before use. This prevents a missing locator or incomplete migration from silently creating a new empty replica. The selector itself does not open SQLite, restore data, initialize a store, create directories, start a gateway or contact MSI.

`storage_paths()` supplies History and HistoryRuntime to the controller and loaders, including separately launched passive PDF workers. `history_root()` is the controller entry point. A locator byte change after selection is an error requiring normal owner-controlled restart; changing environment variables cannot switch a running store. `HistoryAcceptance` is returned only as a possible future QA location. It is not required for production initialization, and historical acceptance artifacts remain unchanged at their original location.

The workspace boundary refuses the fixed private base, the historical logical and known physical package History/HistoryRuntime/HistoryAcceptance roots, descendants and registered ancestors. Existing arbitrary-path history/intake ownership-marker and transcript protections remain. Root selection does not make private archive state available to cloud-facing project context.

Deployment is a separate operation. Obtain the existing owner's normal shutdown and fresh quiescence; retain originals; create protected destination ownership before private bytes; verify a consistent backup of local controls/outbox and the immutable snapshot through the existing restore path; verify dependency payloads and destination-only live owner/client-root rebinding; then publish the locator last. Do not copy a live SQLite database/WAL as ordinary files, bypass a held lock, rewrite historical provenance, or relabel an old QA run. Confirm the final physical roots and generation in one normal installed launch after the lifecycle owner releases the app. After new destination writes, rollback requires reconciliation, not restoration of stale exclusions.

`interlinked_history_migrate.py` owns this transaction. Run `prepare` while the
legacy package-context replica is readable to produce a hash-bound plan. After
normal guarded Exit and fresh quiescence, run `apply` with that plan, a durable
journal path and receipt path. Apply revalidates all prepared identities, takes
the four History writer leases, uses SQLite's backup API for `controls.sqlite3`,
copies and verifies immutable replica/dependency inventories, protects the new
tree, records observed phases, and publishes `history-storage.json` last.
`reconcile` distinguishes an unpublished attempt from a published or used
destination; the latter is forward-recovery only. Never delete a non-empty
destination or restore prepared controls over destination writes.

Source tests are synthetic and do not establish deployment, normal-app visibility, retrieval quality or model qualification. `test_history_storage.py` checks selector ownership/identity, physical paths, missing/incomplete roots, locator drift, environment independence, retained MSI/source behavior, and private boundaries. Existing Git/bootstrap/service/workspace/privacy checks remain relevant.
