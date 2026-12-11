# Native model sessions

**Source candidate. Windows installation and live V5/VIOLET acceptance are separate.**

The **AI workspace → Native sessions** panel wraps an existing, reviewed native
launcher. Choose a registered model profile and project/MCP workspace, optionally
open the monitor, and select **Launch session**. The service checks credentials
before loading a model, verifies the registered sources, starts the existing
resource-admission wrapper, waits for its own instance's READY registry, and
requires a matching native protocol PASS before opening the local Codex client.

V5 and VIOLET retain their own runtime/resource checks and Codex approvals. A
passing synthetic protocol receipt does not establish real tool use, automatic
review availability, benchmark quality or production qualification. The UI calls
an open client process **Client open**, not accepted or qualified inference.

## Scope and source baseline

This change extends the published INTERLINKED `main` baseline
`c8c5de5baa6fae26502be4e9894847cfc7f6a07c`. It does not contain unpublished local
distributed-worker changes. Integrate the source in an isolated branch alongside
those changes and run the relevant regression suites before packaging.

No update to the installed kit is performed by cloning or pulling this branch.
Do not overlay a dirty workstation checkout or replace a running installation.
Existing source, installed-kit and managed-cache locations remain separate.

Native benchmark campaigns and remote worker registration retain their existing
owners. This panel does not start AutoBench, qualify VIOLET, alter the model
configuration, dispatch MSI tasks, or enroll machines. Register a separate
reviewed campaign integration after its own runner contract is delivered.

## Session lifecycle

1. **Credentials and registration:** resolve the selected immutable local
   profile, check ordinary local paths and SHA-256 source pins, and require any
   GitHub credential before creating a model process.
2. **Exclusive use:** refuse an occupied endpoint and reserve INTERLINKED's
   existing local AI slot. History embedding, ordinary local AI requests and the
   native session share that slot; remote slots remain separate. The registered
   native wrapper still owns hardware admission and its workload watchdog.
3. **Verify and serve:** run the exact registered commands without a shell and
   without changing the frozen candidate. An owned helper imports the original
   entrypoint as `__main__`, preserving its arguments, working directory and
   ordinary cleanup path.
4. **Readiness:** require the active registry to identify the owned launcher PID,
   package ID, candidate build receipt, numeric loopback endpoint, instance ID and
   successful image smoke checks. A previous instance cannot satisfy a new start,
   even if Windows recycles its numeric PID. A log message or listening port is insufficient.
5. **Protocol:** use the original check. An existing matching PASS is reused;
   an existing failure is preserved and blocks the client. The original client
   then repeats its own live identity and protocol checks.
6. **Monitor and client:** open their registered commands in separate consoles.
   Server and monitor do not receive the launcher GitHub credential. Client
   approval/preflight failures remain visible and do not trigger a fallback.
7. **Finish:** exit Codex normally. The service requests interruption of its own
   monitor/server wrappers, allowing the original `finally` blocks to run. There
   is no invented `stop` command, process-name kill, `taskkill /F`, or takeover of
   another session. **Stop session** is available during startup; it refuses to
   interrupt an interactive Codex client that may be writing files.
8. **Confirmation:** retain the local reservation until matching terminal worker
   receipts, process exits and endpoint release confirm cleanup. A forced console
   close, missing receipt or uncertain PID leaves **Recovery required**.

An externally launched V5 session is never adopted or restarted. Finish that
session through its own controls before using this launcher. Only one native
session may run through this installation. Model switching is an explicit
finish → confirmed cleanup → new launch sequence.

## Credentials

The credential resolver tries, in order:

- A token entered for the current INTERLINKED process.
- `GITHUB_PAT_TOKEN` in the existing process environment.
- The current Windows user's `Environment` registry value, which covers an app
  opened before the shell acquired that value.
- This launcher's separate, Windows user-DPAPI protected credential file.

If it is missing, the panel accepts the existing token in a masked field. The
field is cleared immediately after submission and on failure. **Remember on this
Windows account** is optional and off by default. Otherwise the token lives only
in the interface process and the selected client child environment. It is never
put into command arguments, profile JSON, status responses, journals or logs.
It does not update global/user environment variables or node-pairing credentials.

Workspaces `all-read`, `development`, `documentation` and `all` require GitHub in
the inspected V5 client. `mapping` and `blender` do not. This is workspace-specific
credential admission, not a check of token permissions or provider connectivity.
The original client remains responsible for those checks and normal approvals.

## Register reviewed local profiles once

The browser cannot supply executable paths, argument arrays, arbitrary commands,
or registrations. Prepare a private profile from the **actual installed candidate
and approved outer wrapper**, then close INTERLINKED normally and register it
locally. Registration and the running interface hold the same private metadata
lease, so they cannot overwrite each other's state. Profile IDs are immutable;
changed sources receive a new reviewed ID.

Registration validates source identity but does not execute a command or assert
native qualification. Do not infer the candidate settings from its folder name or
the historical client option `vision-96k`.

Private profile schema (`interlinked-native-profile-v1`):

| Field | Meaning |
| --- | --- |
| `id`, `label`, `description` | Stable local selector and user-facing labels |
| `kind` | `v5` or `violet` |
| `qualification` | `exploratory` or `qualified-candidate`; registration never promotes production |
| `python` | Absolute pinned interpreter path |
| `endpoint` | Exact `http://127.0.0.1:<port>` from the candidate |
| `registryPath` | Its private `active-server.json` absolute path |
| `packageId` | Exact generated package identity |
| `candidateReceiptSha256` | Exact candidate build receipt digest used by native readiness/protocol |
| `pins` | Bounded list of `{path, sha256}` for Python, every command entrypoint and reviewed wrapper dependencies |
| `commands` | Required `verify`, `server`, `protocol`, `client`; optional `monitor` |
| `workspaces` | `{id, label, project, workspace}` registrations; project is an ordinary absolute local directory |
| `timeouts` | Integer seconds for `verify`, `ready`, `protocol`, `stop`; startup stages at most 3,600 seconds, stop at most 120 |

Each command has exactly `{script, args, cwd}`. `script` is a pinned absolute `.py`
path, `args` is a literal array, and `cwd` is an absolute local directory. Only the
client supports exact `{project}` and `{workspace}` placeholders, immediately
following `--project` and `--workspace`. Shell strings and argument interpolation
are not supported. Profile/source pins supplement the upstream full-package and
model verification; they do not replace it or imply a new approval.

For the inspected V5 release the command contracts are:

```text
verify:   <candidate>/server/launch.py verify
server:   <approved V5 admission entrypoint and exact recorded arguments>
protocol: <candidate>/server/launch.py protocol-check
client:   <candidate>/client/launch.py codex --project {project} --workspace {workspace} --capture-preflight-failure
monitor:  <V5 package>/v5.py monitor --endpoint <endpoint> --state-root <install-root> --output-dir <private monitor directory>
```

The original V5 candidate `server/launch.py serve` is source-inspected, but a newer
installation may require a reviewed admission wrapper. Use the actual accepted
entrypoint and preserve all its arguments and source pins. **VIOLET requires its
approved outer `violet.py`/campaign wrapper**, which owns additional exclusion and
context gates. Do not register VIOLET's generated server directly to avoid those
checks. The current RC2 wrapper and successful candidate must be recovered locally;
this public source has no authority to invent that path or its options.

The following commands operate on an explicitly reviewed local profile. Replace
the example paths with the local package/state paths from the installed receipt;
they are not an automatic deployment recipe:

```powershell
python -B .\repository\app\interlinked_native_launcher.py validate-profile --profile C:\Private\native-v5-profile.json

python -B .\repository\app\interlinked_native_launcher.py register --profile C:\Private\native-v5-profile.json --state-root C:\InstalledKit\INTERLINKED-GUI-State --kit C:\InstalledKit
```

Do not register tokens, raw prompts, model weights or private captures in Git.
The app stores profiles, preferences, encrypted credentials and receipts under
the existing owned `INTERLINKED-GUI-State/native-launcher` directory, outside
managed project files and source control.

## Recovery and publication

The durable session journal names owned worker PIDs and runtime identity. On
restart an unfinished record becomes **Recovery required** before AI background
work can acquire the local inference slot. No historical PID is signalled.

Close the original consoles normally, then use **Recheck recovery**. It requires
retained process absence, exact terminal worker evidence and a free endpoint.
Missing cleanup evidence remains blocked for local diagnosis; the launcher does
not treat a free port as proof that an orphaned loading model has stopped. Terminal
records can be dismissed into a private completed-session archive.

GUI exit is refused while an owned session or unresolved cleanup remains active.
Unexpected process termination leaves the journal intact. Both full desktop and
cooler publication reject an unfinished or malformed native session journal.

The production app now requires the exact **30-member v12 GUI seal**, adding
`interlinked_native_launcher.py` and `native_launcher_worker.py`. Full publication
uses the existing guarded publisher and retains historical baseline support.
StarNet accepts exact v11 or v12 component sets. Never edit seals to admit an
unreviewed installed file or use an older deployment helper to skip new members.

## Verification and remaining acceptance

Portable tests use temporary files, synthetic processes and loopback HTTP only:

```text
python -B repository/app/test_native_launcher_worker.py
python -B repository/app/test_native_launcher.py
python -B repository/app/test_native_launcher_http.py
python -B repository/app/test_native_launcher_integration.py
node repository/app/test_native_launcher_ui.js
python -B repository/verify_source_snapshot.py
```

The process helper is launched with isolated Python startup and calls the original
entrypoint after pin checks. Its synthetic real-process tests cover normal return,
owned interruption, upstream cleanup, changed pins, import/argument behavior and
invalid stop requests. These do not qualify Windows console/DPAPI/NTFS behavior or
any actual V5/VIOLET run.

December 11, 2026 source-candidate validation on Linux:

| Check | Observed result |
| --- | --- |
| Native service lifecycle and recovery | 30 Python tests passed |
| Owned process helper | 13 Python tests passed |
| Authenticated launcher HTTP boundary | 6 Python tests passed |
| Complete inert-process launch and cleanup | 1 Python test passed |
| Native sessions interface | 34 synthetic DOM/API checks passed |
| Existing AI HTTP and coordinator | 14 passed; 3 Windows path-attribute tests skipped |
| Existing AI, Jobs and settings interfaces | 106 synthetic checks passed |
| StarNet exact component loading | 8 Python tests passed |

The inert-process test exercises the real helper through every stage using a
temporary fake launcher, synthetic readiness/protocol receipts and injected
endpoint/process probes. It checks credential separation and cleanup; it is not
native model or Windows acceptance. Browser rendering was not exercised because
this environment has no usable browser binary. The DOM checks remain synthetic.

Before installation, run the native Windows publication fixtures, test the helper
with the registered interpreter, exercise source/profile/credential preflight,
confirm existing V5 is refused without disruption, and observe one admitted
start → READY → protocol → client → normal exit → released runtime sequence.
Recheck the exact installed bytes and local source branch, preserving newer local
work. VIOLET benchmarking, hardware stability and production acceptance retain
their independent gates. Automatic review still requires whichever provider the
existing Codex client is configured to use; this feature does not bypass a usage
limit or permission boundary.
