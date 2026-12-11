# INTERLINKED interface and local service

## Native sessions candidate

The AI workspace now includes registered native V5/VIOLET session controls. This
source candidate requires an exact thirty-member v12 GUI seal, including
`interlinked_native_launcher.py` and `native_launcher_worker.py`. The v11 and
earlier descriptions below record historical baselines. Read [native session
setup, ownership and acceptance](NATIVE-SESSIONS.md) before integration. No
installed kit, model profile or active runtime is changed by this source update.


The previous source baseline required the exact twenty-eight-member v11 GUI seal, including
the AI workspace, restricted local AI plugin transport, five history modules,
and the context-profile Python and web companions.
The v7 seal described below is historical baseline evidence. See
[AI workspace operations and acceptance](AI-WORKSPACE.md) and
[history operations](HISTORY.md), and [model context profiles](AI-CONTEXT.md).
Source verification and a GitHub push do not
install this version or migrate existing private state.

This standard-library Python service wraps the unchanged reviewed MAGIX CLI. It binds only to `127.0.0.1`. The [WebView2 desktop host](../desktop/README.md) starts it with `--desktop`, receives its private startup URL through a captured pipe, and displays the existing interface in its own window. `INTERLINKED.cmd` launches the desktop host. `INTERLINKED-Browser.cmd` preserves the previous browser/service-window entry point for explicit fallback use; keep that service window open during work.

Production layout is additive:

```text
kit/INTERLINKED.cmd
kit/INTERLINKED-Browser.cmd
kit/INTERLINKED-Desktop/INTERLINKED.exe # separately sealed desktop host and SDK DLLs
kit/INTERLINKED-App/interlinked_gui.py
kit/INTERLINKED-App/GUI-CHECKSUMS.json
kit/INTERLINKED-App/web/{index.html,app.js,style.css}
kit/MAGIX-Media-Audit.json
kit/magix_projects.py                  # unchanged, pinned dependency
kit/magix_workspace.py                 # unchanged, pinned dependency
kit/MAGIX-All-Projects-Index.json       # private, pinned snapshot
kit/Project-Library-Client/Runtime/python.exe
```

The historical v7 GUI seal used `format: interlinked-gui-checksums-v7`, an exact fifteen-member `files` object covering the Python companions (including Stats and `interlinked_configuration.py`) and three web assets, and `auditSha256` for the unchanged private sidecar. Before importing companions, the production service checks this seal and the complete original 52-file client/runtime seal. The production kit and full sealed client must already exist. Source-only previews do not install or change system settings.

Use Prepare/Open, save and close MAGIX, then choose **I saved and closed MAGIX**. That response does not save to MSI. Use **Save to MSI + verify** afterward; Free local space requires the exact selected project ID. In background mode, closing the desktop window hides it in the tray. Explicit Exit interface retains the existing operation/session shutdown guards; with background mode disabled, closing requests that guarded exit. In browser mode, closing a tab does not close stdin, terminate the child, save, or release files. Forced service/process termination cannot preserve a process-held lock: close MAGIX and use the reviewed console Recover workflow before continuing.

The picker includes reviewed entries and safely enumerated local Save As `.MVP`, `.MV_`, and `.MVD` files under the six supported physical cache roots. Enumeration reads metadata only, rejects links/cloud placeholders, caps traversal at25,000 items and128 directory levels, and revalidates selected local entries before dispatch. READY deletions are never restored automatically. Legacy console option L remains available for intentionally supported local paths outside this GUI discovery scope.

Media audit rows are historical reference strings, not proof of active missing clips or playback compatibility. Candidate paths and manual proposals are displayed without applying substitutions, converting media, modifying project bytes, or opening arbitrary filesystem paths. Reports and private catalog/index data are supplied separately and must not be committed to the source repository.

Logs, startup evidence and operation receipts are stored under the kit's owned `INTERLINKED-GUI-State`, outside project Files. The startup receipt records verified application/audit hashes without the capability token. HTTP APIs require the per-run token and exact origin/host checks; static HTML/CSS/JS are public local assets. One native instance lock prevents duplicate GUI servers for the same kit. The existing global workflow and cache locks remain authoritative against the console launcher.

Prepare/Open displays pending work, recent per-file fetch/verification output, and confirmed terminal errors directly below its button. A held workspace lock explains how to finish the older console session; it never bypasses the lock or retries automatically. Activity details remain available through an explicit link. Error/progress presentation has 18 synthetic DOM/model checks and 15 independent checks. Run its isolated tests with `node repository/app/test_open_feedback.js`.

For a synthetic visual preview, using an installed Python3.12:

```powershell
python -B repository/app/interlinked_gui.py --demo
```

The demo never invokes the real launcher or reads personal projects. Fake actions are labelled DEMO. Tests create their own tiny files, use fake subprocesses and a loopback HTTP listener:

```powershell
python -B repository/app/test_gui.py --output C:\your-private-test-folder
```

A network-restricted sandbox may block even loopback fixture connections. Do not substitute production operations for these tests. Test receipts contain fixture paths and belong outside tracked source.

`test_desktop_startup.py --output <fixture-folder>` checks the real-process demo handshake, browser suppression, capability/origin guards, duplicate instance refusal, busy shutdown refusal, explicit Done and graceful exit. The desktop host also has a real WebView2 smoke test; see its README. None of these synthetic tests certify MAGIX playback or real save-back.

## MASTER command deck

Cooler preferences add an independent `layout` choice: `command_deck` (the
default for both new and existing settings) or `violet_web`. The Violet image
source remains `dashboard` or the separately calibrated `live_mini`. Both layouts
use the same native 480 × 480 frames for the desktop preview and physical output.
The deck retains project stations and adds bounded local/MSI model activity.
Violet Web uses active-only project clusters without project paging: named chat
branches in sparse views, compact chat rows for three through six projects, and
project summaries with a central chat roster for seven through twelve. Explicit
counts disclose overflow when every chat title cannot fit at once. Host-labelled
model cards distinguish Loaded, Queued, Working and Reviewing from the same
cached observations; residency alone never animates a request. Fixed machine
cards use aligned GPU-load/VRAM bars and numeric percentages. Display rendering
does not change model, job, sensor or project ownership.

AI observations are metadata only. Model request/response pulses, assigned worker
and reviewer stages, result readiness and first bridge-result retrieval have
separate meanings. A result read is not project acceptance or a passing check.
Only confirmed Codex parent/child relationships receive graph edges; Codex hooks
do not establish which model an agent uses or that Violet controls that agent.
Missing or stale evidence stops animation. Reading MASTER never starts inference,
refreshes model inventory, loads models or calibrates capabilities.

Display commands carry attempt identities. Pending connection and recovery keep
Disconnect available and reject duplicate Connect requests. Initial failures
offer manual Retry. After acknowledged delivery, transient drops allow at most
three recovery attempts (2, 5 and 10 second backoffs) within 75 seconds. Explicit
Disconnect cancels recovery; conflicts and invalid dependencies do not retry.
The 12-second native handshake has a 20-second service watchdog and bounded
cleanup. Preview production and helper-consumed delivery rates are shown
separately; neither measures optical panel refresh.

MASTER adds the project command deck and the exact 480 × 480 cooler-frame preview. Its passive collector never starts a project job or acquires a project/workflow lease. The separate native worker renders and encodes frames independently of window visibility. It retains one latest frame, drops obsolete snapshots, and starts without LCD ownership. **Connect display** requests the cooler. A separately installed, hash-bound automatic-startup opt-in can also make bounded connection attempts after verified local startup; capture remains disabled. The separate optional setup described in the desktop notes explicitly manages only its reviewed competing TRCC startup task; ordinary MASTER settings never change that task. Production worker executable/configuration and vendor dependencies must match their reviewed private seals. HTTP settings cannot provide executable paths, disable pins or launch project actions.

`GET /api/master/state`, `GET /api/master/frame`, `GET /api/master/settings`, `POST /api/master/settings` and `POST /api/master/display` reuse the per-run token, exact Host and origin checks. A frame response carries a private JPEG, a sequence ETag, its observation time and `no-store`. A matching conditional request returns 304. An unavailable preview returns 503. A corrupt MASTER configuration produces an explicit unavailable MASTER service while the library APIs remain usable. Display failures cannot finish, save or release projects.

Settings/project registrations live in owned `INTERLINKED-GUI-State/master`, outside managed caches and Git. The default Git roots derive from the Windows profile: `OneDrive/Documents/ED-IT Buddy`, `Documents/Codex/MW5-MOD/Source` and `Documents/Codex/INTERLINKED`. MW5 activity also matches its parent project folder. Additional ordinary local project roots can be registered in MASTER. Private helper pins stay in server-only `master/device.json`.

The desktop reports native render FPS, acknowledged USB delivery FPS and distinct WebView paints per second. The visible preview requests the latest JPEG on browser animation ticks at the saved frame rate, up to 30 FPS. It skips missed slots, keeps at most one decode in progress and pauses when hidden. A stalled request times out after two seconds. The worker receives fresh snapshots independently of the on-disk bridge export.

The display preference is a target rate: 5, 10, 15 or 30 FPS. New settings default to 30; an existing saved lower rate is preserved. The native worker uses maximum GDI+ JPEG quality and independent frame-ready USB delivery. Requested FPS is not an optical refresh claim. Diagnostic 20/45/60 values are not accepted by normal application settings. A source change does not update the installed package or existing preferences.

The bounded metadata feed is `%LOCALAPPDATA%/INTERLINKED/MASTER-status`; demo feeds are isolated beneath the requested fixture state. Lifecycle hooks retain session/project identity, event type and observation time, discarding prompts, transcripts, tool arguments and results. Unregistered roots are dropped before spooling. Duplicate/out-of-order events cannot reverse a terminal event; quiet/stale sources become unknown. Git reads are local and disable optional locks. Turn completion never establishes a passing build/test: explicit receipts require the exact tested clean revision. The passive ED-IT Buddy feed reads its existing coordinator publisher without another connection or lease.

Optional `subagents` summaries on each project and the overall snapshot contain `workingCount`, `status` (`observed`, `partial`, `unavailable`), `observedAt` and `source`. They count confirmed child lifecycle identities, not the mixed main/child `activity.agents` list. Counts are computed before its 32-row display limit. Known waiting/stopped children are excluded; an unattributed parent permission request makes affected working children uncertain. Only attributable child updates restore confidence. Child evidence expires after 180 seconds; future observations, restart without new evidence, corrupt events and bounded-state eviction cannot establish zero. Partial values display the numerical count, with incomplete coverage explained in hover/source details; unavailable values display `—`, and fresh observed stops may establish zero. These are observed working counts, not a complete live inventory. Summaries use the existing collector/worker/API/MCP path; no new polling or agent-control capability is added.

Run `python -B repository/app/test_master_subagents.py` for isolated lifecycle/count checks in addition to the MASTER service, HTTP, UI and native rendering suites below. Tests never read Codex transcripts or modify hooks/trust. Actual child waiting/resume delivery and physical LCD readability require separate live acceptance after guarded publication.

The child tracker also matches generic child-session events to an already confirmed, unique parent/child relationship. This allows child tool activity, waiting and completion to refresh that child without inferring relationships from paths or names. Old confirmed stopped children do not make a later fresh working count incomplete; stale unresolved workers still do. These corrections improve event tracking but do not turn it into a complete inventory. A separately launched Codex app server can report existing desktop chats as `notLoaded`; that is not proof that they are idle. Removing all uncertainty requires a live metadata producer in the runtime that actually owns those chats, or a verified connection to that runtime.

Violet's local bridge exposes only `get_master_status`, `publish_violet_status`, `get_master_attention` and `acknowledge_master_attention`. Its reduced snapshot omits project paths, capture-window titles, tokens and raw operation output. Published activity is labelled **Dot-reported**, expires after two minutes, and remains separate from measured build/test evidence. See the [bridge and hook setup](../master-plugin/README.md). Actual Dot access requires a real tool call; fixture tests cannot establish account connectivity. Command hooks are supported only in applicable local workflows; unsupported cloud workflows stay visibly unconnected.

Live-mini mode requires selecting and calibrating the actual visible mini window on a black capture area. Capture is disabled on reopen. Hidden, covered, moved or unavailable sources invalidate the mode. Temperatures require fresh verified publisher readings; missing/stale readings display `—`. Optional sensor setup uses the explicit authenticated `POST /api/master/display {"action":"enable_sensors"}` only after production LCD connection; synthetic demos cannot request elevated setup. It does not change the privileges of the main application.

Run isolated checks in fresh private folders:

```powershell
python -B repository/app/test_master.py --output .handoff/master-check --worker C:\private\INTERLINKED.Master.Worker.exe
python -B repository/app/test_master_http.py --output .handoff/master-http-check --worker C:\private\INTERLINKED.Master.Worker.exe
node repository/app/test_master_ui.js
```

These checks cover metadata privacy, hook merging, MCP under isolated Python, explicit health baselines, timestamps, worker restart isolation, native preview and all authenticated MASTER routes. They never request USB ownership or elevated setup. Physical changing-video cadence, sensor independence, actual Dot access, real mini capture, a continuous-use soak and installed-byte verification are distinct acceptance evidence. Use Windows extended paths or a short absolute test root for existing long-path fixtures.

## ED-IT Buddy project reports

Buddy's native AI facade reuses the running AI coordinator through
`/api/buddy/ai/{models,refresh,submit,job,cancel}`. Its separate native capability
requires an exact local Host and rejects browser origins. Only supplied text and
validated `buddy_read` tool history reach inference; the facade cannot search
project files, execute workers or apply model tool requests. Receipts retain model
digest and submission-time settings; repeated IDs cannot repeat inference. A
damaged receipt disables this optional facade without preventing core startup.
Model metadata reports the exact current input byte budget so Buddy can bound
context without weakening the coordinator's admission checks. Run
`python -B repository/app/test_buddy_ai.py` for isolated source coverage.

The selected project's Buddy report distinguishes media stored on MSI, searchable media, prepared outputs and delivery into the project. A completed local import is counted as stored rather than prepared; indexing failures remain attention items even after storage succeeds. Report refresh reads the existing authenticated local endpoint and never starts MSI work. Failed refreshes retain the previous observation with a historical label, and task messages and output references render as bounded text.

The Media inbox, transfer recovery, opt-in folder watches and indexing progress display belong to the separate ED-IT Buddy application. Storage and indexing do not deliver media into an INTERLINKED project. Project delivery uses the existing explicit companion action and managed-session checks; saving a project version to MSI remains explicit.

## Unified library

`interlinked_hub.py` reads the unchanged client's `list` output in a bounded read-only subprocess. Refresh is asynchronous; offline failures retain an owned private catalog snapshot with its refresh time and stale status. The canonical shares remain `\\MSI\ProjectLibrary` and `\\MSI\ProjectReturns`. Exact general-catalog IDs already present in the reviewed MAGIX index route exclusively through MAGIX; other library IDs have opaque UI keys and retain their original ID for engine commands and release confirmation. Name/basename similarities never merge projects.

Favorites, recent projects and catalog snapshots live under owned `INTERLINKED-GUI-State/hub`, outside all managed `Files` directories. Status and storage observations do not verify current content. Last saved and verification events identify their scope/baseline; opening or editing afterward can invalidate content evidence. Generic Fetch, Save + Verify, Verify and exact-confirmation Release invoke the original sealed client with fixed arguments. Opening a working folder retains workflow and project-cache locks until the user closes all writers and explicitly finishes the session. An interrupted folder session requires reconciliation on restart.

The authenticated local API adds `POST /api/hub/refresh {}`, `POST /api/preferences` with either `{favorite,enabled}` or `{recent}`, and capability/readiness fields on `/api/catalog` and `/api/state`. Preferences accept known project identities only. Unsupported application launchers remain unavailable. There is no HTTP endpoint for arbitrary executable paths, shell commands, or global environment changes.

## MW5 guided transfers

`interlinked_mw5.py` supports only `mw5-companion` and the `LanceObserverDiagnosticControl` and `LanceObserverProbe` plugin trees. It inventories actual ordinary files, including recovery/configuration files; it does not silently exclude generated-looking folders. The project must first be fetched into its canonically owned READY cache. Editor discovery reads Epic installation metadata and validates the executable, project and plugin directory. If Epic registration is unavailable, an explicitly reviewed server-side `INTERLINKED-GUI-State/MW5-Editor-Reviewed.json` may pin the confirmed local installation and executable hash. The UI cannot supply paths or change this receipt. An editor update that changes the pin requires a new review.

Check editor, preview staging, then explicitly apply the preview. Existing different editor files are backed up before replacement; editor-only files remain preserved. Start the editor only after staging. Close it before previewing collection. Collection compares both sides to the session baseline and refuses conflicting independent changes. Previewed deletions preserve exact old bytes in the transaction backup. Applying collection finishes the local session only after the adapter confirms completion; Save to MSI + verify is a separate action.

The session holds the original project-cache lock and shared workflow lock. Previews bind exact source/destination content and cannot be applied after either side changes. Transaction journals, incoming payloads and independent prior-file backups live under owned `INTERLINKED-GUI-State/mw5`. Interrupted applies resume only their exact reviewed preview. A recovered COLLECTED journal requires explicit Finish MW5 session; it never implies save-back. Process checks, file/ancestor guards, space checks, stable reads, content hashes and readback guard transfers; no proprietary bytes are patched.

MW5 endpoints are `GET /api/mw5?project=<UI-ID>` and `POST /api/mw5/{check,preview,apply,finish}`. Check/finish take `{project}`; preview takes `{project,direction}`; apply takes `{project,previewId,confirmation}` with `STAGE` or `COLLECT`. Work is asynchronous and reports through the existing operation state. Cached readiness never substitutes for apply-time checks. Permission failures preserve journals/backups; no administrator launch or permission change is automatic.

New isolated suites: `test_hub.py`, `test_hub_integration.py`, `test_mw5.py` (each `--output <absolute-private-fixture-folder>`), and `node repository/app/test_hub_ui.js`. They cover discovery/offline behavior, adapter identity, preferences, native locks, conflicts, interrupted collection, low space, process/file refusal and HTTP authentication. The desktop demo contains four MAGIX families plus synthetic MW5 and coding projects. Its UI flow uses a labelled simulated adapter; separate native-file fixtures exercise the real transfer implementation.

Historical version browsing, self-contained archives, historical restore, remote job submission and automatic background synchronization are outside this release. Synthetic tests, installed checksums and actual editor acceptance are distinct evidence; a real MAGIX or MW5 editing/save-back test must be recorded separately.

## Read-only MSI jobs

The **MSI Jobs** view displays the last observed runner receipt, separate Task Scheduler state, exit code and bounded stdout/stderr tails. Opening the panel and polling its local API never connects to MSI. **Refresh from MSI** explicitly opens a separate native console for the existing MSI Windows password prompt. Enter the password only there. SSH stdin and stderr remain native; only the fixed status-query stdout is collected. No password is stored, and no SSH configuration, host setting or installed MSI file is changed.

The observer preserves the reviewed direct-cable endpoint, canonical `MSI` host alias, trusted Ed25519 public-key pin and remote account SID. Its fixed query reads only ordinary job records and literal log filenames under the existing MSI `ServerJobs/Jobs` root. Caller-supplied commands, remote paths and hosts are unavailable. It does not replay SSH verification fixtures, start/cancel jobs, release caches or import outputs. MSI must be awake and reachable. Missing scheduler data, mismatched receipts and interrupted/stale runner observations require review; successful SSH observation does not establish that a future job can run.

Refresh is independent of local editing sessions. It retains up to 50 jobs and 32 KiB per log stream, with list/log truncation identified. A failed refresh preserves the previous observation and marks it stale. Job snapshots, bounded log tails, ownership markers and per-refresh known-host files live under owned `INTERLINKED-GUI-State/jobs`, outside project data and Git. Closing INTERLINKED does not terminate any MSI job. The query helper has a bounded lifetime; native password prompting and actual two-PC status/log retrieval need separate acceptance on the deployed release.

The authenticated API is `GET /api/msi/jobs`, `GET /api/msi/jobs/log?job=<32-lowercase-hex-ID>&stream=stdout|stderr`, and `POST /api/msi/jobs/refresh {}`. GET reads only the local snapshot. Refresh accepts no parameters. There are no submission, cancellation, deletion or result-import endpoints.

Isolated checks, using a private fixture folder outside the installed kit/cache:

```powershell
python -B repository/app/test_jobs.py --output .handoff/jobs-tests
python -B repository/app/test_jobs_http.py --output .handoff/jobs-http-tests
node repository/app/test_jobs_ui.js
```

These cover synthetic remote receipts/logs, ownership/path/schema guards, stale/offline behavior, HTTP capabilities and origins, display escaping, and observation during a synthetic editor session. They do not authenticate to MSI or execute a real job.

### User-reported missing media

The compact **Reported missing media** panel accepts a filename/path and an optional multiline note during a MAGIX session. It never reads that path, watches dialogs, changes media, or retries a fetch. Audit-row flags derive their text from the selected project's reviewed reference. Reported missing, user-marked unavailable, and user-marked resolved are observations, not verified repairs.

Reports are stored outside all project caches in the owned `INTERLINKED-GUI-State/missing-media.events.jsonl`, with a separate ownership marker and lock. Each append is hash-chained, flushed, fsynced, and read back. Missing, torn, corrupt, or hardlinked ledger data fails closed and remains preserved. Exact case-normalized paths dedupe within one project; a filename-only report stays separate from a full path. JSON exports include original text and full project event history; CSV prefixes display cells with `Text: ` for spreadsheet use.

For a reviewed one-time observation import, load `MissingMediaLedger(state_path, exact_gui_owner_object, indexed_project_ids)` from `interlinked_gui.py` and call `.report(project_id, literal_path, request_id=<stable UUID>, source='user_dialog', note=<evidence/uncertainty>)`. This independent ledger lock does not acquire the GUI-instance, project or MAGIX workflow locks. Import only actual observations; do not propagate one popup to other projects, similar Unicode spellings, or sidecars.

`test_missing_media.py --output <fixture-folder>` uses synthetic local files only, including corrupt/torn history, hardlink rejection, UUID retries, active-session and shutdown ordering checks. `test_missing_panel.js <receipt.json>` uses a synthetic DOM. Existing `test_gui.py` covers authenticated report/export routes with fake children and a loopback fixture.

## Configuration revisions and recovery

MASTER settings and library favorites/recent selections use separate owned local stores. Existing v1 files remain untouched until an actual change; successful writes use a versioned envelope and an opaque revision. `GET /api/master/state` and `GET /api/master/settings` expose `settingsRevision`, `settingsValid` and `lifecyclePreferencesKnown`. Flat settings POST patches require `expectedRevision`. A stale or missing revision returns HTTP 409 with `code: CONFIGURATION_CONFLICT` and current values. The UI retains dirty drafts and their base revision during polling; reload and resubmission are deliberate. Library preference requests remain atomic server-side deltas.

Each scope retains three preceding validated configurations outside project caches and Git. No-op saves do not rotate history. Snapshots retain revision, UTC observation, reason, owner and payload hash; prior state is captured before replacement and pruning follows successful readback. Read `GET /api/configuration/history?scope=master|library`, preview with `POST /api/configuration/preview {scope,snapshotId}`, then explicitly apply `POST /api/configuration/restore {scope,previewId}`. Server-issued previews expire after ten minutes and bind the exact current file, including corrupt bytes. Caller-supplied paths are refused. Corrupt records remain preserved; unsafe paths and ownership mismatches never authorize recovery.

MASTER restore retains trusted current startup/background choices, clears capture calibration/activation and never connects hardware or requests sensor permission. Unknown lifecycle preferences leave the tray unchanged until an explicit preference save. Restoring unavailable MASTER requires an application restart. Library restoration preserves original recent timestamps and dormant IDs, without selecting, opening, fetching or verifying a project. Corrupt preferences show unavailable and block normal preference writes while catalog/workflow access remains usable.

## MASTER review inbox

The historical attention inbox is inside MASTER. It defaults to unreviewed items, with failures before input requests and newest observations first. Project/type/review filters and selections survive polling. Opening or filtering never acknowledges an observation. Mark reviewed applies only to selected retained IDs; expired selections require refresh. Review does not resolve a project failure or change health/activity.

`GET /api/master/attention` and `POST /api/master/attention/acknowledge {ids}` use the existing capability, exact Host/origin and body limits. HTTP and the four unchanged MCP tools share the same bounded metadata lock and queue functions. The queue retains 100 observations, validates acknowledgment batches before writes and preserves the first review timestamp. Corruption or lock contention is unavailable, not a healthy empty inbox. No model polling, notification service or project action is added.

Run configuration, MASTER/HTTP, web-interface and tray fixtures in fresh private folders. Synthetic checks do not certify installed bytes, actual Violet access, real LCD operation or editor workflows. Tray fixtures inject a simulated startup writer and never open the production registry.

## Violet data reports

### Private Violet Web display metadata

The native worker receives a separate allowlisted `coolerDisplay` enrichment.
It is absent from MASTER state, persisted lifecycle snapshots and plugin exports.
In Violet Web, **PARTIAL** describes activity coverage. It appears when any
registered project has gone three minutes without an observed Codex session,
when a feed reports incomplete activity, or when lifecycle records were lost
or omitted. A quiet project can keep the badge visible while active cards
continue to update. Hardware readings expire independently.

Violet looks up the visible Codex name (`threads.name`) for each observed,
active chat in a registered project. An unnamed subagent uses the last task
name in its Codex agent path, such as **Check sensors** for
`/root/check_sensors`, or its assigned nickname. When the lookup yields no
name, the card shows **Chat** or **Agent** with six characters from its display
ID. The same card keeps that ID across refreshes.

The read-only lookup uses exact thread IDs and caches up to 64 names of 160
cleaned characters for ten seconds. A Codex rename can appear on the next
refresh after the cache expires. Message text, previews, rollouts and the
legacy prompt-bearing `title` field are excluded. Only lifecycle events
determine whether the chat is active.

The same private enrichment carries cached per-field hardware readings for
THIS-MACHINE and MSI. The sampler is separate from model inventory and cooler
polling never requests inference, loading or calibration. Missing or older-than-
five-second fields remain unavailable. MSI's separately reviewed fixed sensor
publisher supplies its CPU-package reading; NVIDIA telemetry identifies one GPU
for temperature, load and VRAM. Installation and real sensor availability are
separate acceptance checks; see the desktop MSI sensor notes.

After transient MSI connection failures the coordinator delays retries by 2, 4, 8 and at most 16 seconds. It retains each verified value only through its original five-second expiry. A successful poll restores the normal two-second cadence.

Remote telemetry projects each source timestamp onto the receiver's clock using
the authenticated HTTP Date upper bound and the local request start. This
conservatively includes rounding and the full request duration; it preserves the
five-second expiry without changing either machine's clock. Missing or invalid
Date headers leave telemetry unavailable. This client correction is compatible
with the separately reviewed MSI server package and requires no server restart.

MASTER distinguishes self-reported Dot activity, delegated local-task observations, demos and unverified legacy reports. Reporter labels are not account authentication; an actual Violet roundtrip remains a separate acceptance gate. Reports expire after two minutes. The independently rendered avatar prioritizes evidenced failures, input requests and working activity, otherwise displaying a neutral unknown state with the source visible. MASTER queues up to 100 historical attention items for the next requested Violet check; reading does not acknowledge them, and acknowledgment never changes project health. No automatic Dot wake-up or continuous model polling is configured. See the MASTER plugin README for the four restricted tools and migration behavior.

## The Stats independent workspace

The exact `stats-active` library entry has a separate Stats panel. Its reviewed
connection is owned metadata under `INTERLINKED-GUI-State/stats/connection.json`;
HTTP clients cannot supply paths or executable commands. The connection pins the
project interpreter, managed launcher and dependency lock. The source checkout
and `.venv` stay outside managed `Files`; the catalog hint resolves the explicit
local `STATS_DATA_DIR`. Missing data or a changed runtime blocks launch.

`GET /api/stats?project=<UI-ID>` returns readiness, session state and its revision.
`POST /api/stats/action` accepts `{project,action,expectedRevision,confirmation?}`.
Actions are `fetch`, `start`, `open-browser`, `stop`, `save`, `verify`, `release`
and `acknowledge`. Release and recovery require the exact `stats-active` text.
The original token, Host, Origin and body limits apply. Synthetic demo mode
refuses native Stats operations.

A Windows Job Object atomically contains the launcher and every ordinary child.
A hidden console enables graceful CTRL_BREAK shutdown; the private stdin pipe
carries only the stop message. Only a verified launcher readiness event opens the
loopback browser. Closing the tab leaves the session running. Its original cache
lease remains held until the entire process tree exits; uncertain exits retain a
recovery journal and require an explicit integrity-checked acknowledgement.

Stats can run beside the existing MAGIX/MW5 session without taking its workflow
lease. Actual library transfers share the controller reservation; same-project
writers still contend on the unchanged client's cache lock. Stats state does not
overwrite the main operation or Done controls, but an active or interrupted Stats
session blocks explicit service exit. Tray hiding remains available.

MSI save uses the original client's save followed by verify and covers managed
files only. Git commit/push protects the separate source checkout. Neither stop
nor recovery automatically saves or releases data. MASTER's `the-stats` project
registration observes its Git root and the supervisor's workspace state, keeping
activity separate from tested-revision evidence.

Run `test_stats.py --output <absolute-private-fixture-folder>` for lifecycle,
registry and native process-tree checks. The extended `test_hub_integration.py`
and `test_hub_ui.js` cover authenticated routes, independent sessions, quit guards,
readiness and save-scope guidance. These fixtures do not establish live MSI saves
or actual dashboard acceptance.
