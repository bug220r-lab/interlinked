# Context profiles

Context profiles belong to one host, exact model tag and digest, Ollama runtime
version, reviewed inference-policy hash, and consumer purpose. Aliases and the
two machines do not share memory evidence automatically. The registry is the
owned, revision-checked `ai/context-profiles.json` beside existing AI settings.
An absent registry preserves the existing budgets and calibration identities.

The Models/Settings context editor stages **configured candidates**. A candidate
is neither a tested memory ceiling nor authorization to allocate it. Normal
requests retain their legacy budget until reviewed resource acceptance imports
validated evidence. The public settings endpoint cannot create or alter that
evidence, and capability calibration cannot dispatch an unvalidated candidate.
The endpoint can remove a profile or save configured candidates with an exact
captured registry revision. Preserve a backup before importing accepted results.

The pure schema and resolution rules are in `interlinked_ai_context.py`.
Validated evidence references retained raw observations, one cold and at least
three warm runs, a filled context including generated output, measured load
requirements, and residual RAM, commit and VRAM reserves. A small prompt, a
successful load, or model package size cannot establish a maximum. A separate
quality calibration must match the exact context and output budget before the
profile becomes eligible for its task. Existing quality evidence is reused only
when all seven qualification fields still match.

For a prepared request the coordinator chooses the smallest qualified profile
that fits all counted messages and tool material. The displayed validated
ceiling is separate from that selection. Workers and reviewers pin a qualified
profile for their complete assignment; Buddy tool continuations retain their
initial profile. Registry, digest, runtime or policy drift stops queued work.
Auto and manual model choice use the same context admission. The classifier has
its own fixed 512-token output profile and independent task evidence, with the
ordinary text capability profile captured and checked separately.

The coordinator sends the selected `num_ctx` and `num_predict` to native Ollama.
Explicit Load sends the selected context as well; a paired node must advertise
`contextLoadV1`. A differently sized resident allocation is held instead of
being silently unloaded or reconfigured by the Load command. Fresh pre-dispatch
inventory records actual runtime session and residency. Validated profiles
require that measured listener session and current memory reserves; a restart
requires resource revalidation. A passing historical measurement does not
guarantee arbitrary future workloads or concurrency will avoid overflow.

The existing admission guard counts UTF-8 bytes, including tool schemas and tool
arguments, and reserves output plus 512 for overhead. It is deliberately more
restrictive than an exact token budget. No supported preflight tokenizer was
established on the installed runtime. Roles, model template overhead, images
and audio are not claimed to be exactly token-counted. Consequently an allocated
64K context does not mean this client admits a full 64K-token text prompt. Raw
capacity probes and actual consumer acceptance must record native prompt counts
and check truncation separately. EmbeddingGemma remains a separate retrieval
model; compatible audio has no explicit native context control; vision requires
its own evidence. History v1 keeps its separately qualified 16384/4096 protocol.

Content-free state exposes the registry, exact identities, selected profiles,
loaded allocation observations, and `qualificationProfiles` containing only
the exact qualification fingerprint, capability flags and scores. Receipts
retain actual effective budgets and the profile binding. Source regression,
sealed package identity, installed bytes and real consumer acceptance are
separate evidence stages. The v11 GUI seal covers the new Python module and
`web/ai_context.js`; old installed v10 bytes remain a distinct release.

Source checks (synthetic nodes, no real inference):

```powershell
Set-Location repository/app
python -B -m unittest test_ai_context test_ai_context_integration test_ai_context_classifier test_ai_context_load
node test_ai_context_ui.js
node test_ai_ui.js
```

The private audit and bounded capacity adapter are retained under
`.handoff/context-profiles-20261103/`. Its HOLD and actual host-owner releases
govern live probes. No models, services or shared settings are changed by these
source tests.
