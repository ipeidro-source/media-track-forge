# Windows desktop interface - PR-06 and PR-08

**Local Blocks A and B.** Execution retains bounded details and explicit copy.
[AVI Review](execution-recovery-and-icon.md) runs on the existing worker. Cancel
inspection or Escape discards the generation and any pending authorization. Review
identifies the affected file and video index, option, timing risk and validation
requirement. Accept warnings & execute binds acknowledgement and confirmation to
the displayed revision. Back permits editing without authorizing the operation.

After a matching safely cleaned failure, Return to Review retains selections,
order, metadata, chapters, SRT and output even if the original sample was
inconclusive or inapplicable. Fresh qualification exposes Generate missing
timestamps. Selecting it creates a fresh review and clears confirmation.
Insufficient evidence blocks recovery. Neither action runs FFmpeg.
Technical details distinguish inapplicable operations, unsupported profiles,
inconclusive inspection, a bounded sample without a qualifying defect,
required recovery and explicit selection. A clean prefix cannot rule out later errors.
When the sample exposes missing PTS but recovery is unavailable, the summary
states the risk, why reconstruction cannot be verified and that preserve may fail.

**Historical state (November 15, 2026):** PR-06 is merged on main at `9298fd46`; CI 43630367616 passed. D19–D24 are implemented with real SMB input verification and owner Windows 10/11 usability acceptance pending. PR-08 refines the GUI on a topic branch after passing backend CI 43740079375; packaging and safe remote outputs are future separately gated work. No G4/full MVP acceptance or Release is inferred from smoke tests.

## Setup and launch

Use Python 3.11+ x64 with native Tk installed (the standard Windows Python installer
includes Tcl/Tk). Install the exact development snapshot and the project:

```powershell
python -m pip install -r requirements-dev.txt
python -m pip install --no-build-isolation --no-deps -e .
python -m pip check
python -m mediatrack_forge.ui.desktop
# Alternatively, the installed Windows GUI entry point:
mediatrack-forge-desktop
```

FFmpeg/ffprobe remain external trusted native programs on PATH. The existing
`mediatrack-forge inspect` CLI and inspection/planning/execution/extraction contracts
retain their safety boundaries; PR-08 remux metadata uses plan v2. Backend and presentation-model imports do not initialize a display
or import CustomTkinter; the desktop launcher loads the window lazily.

The selected runtime dependency is `customtkinter==6.0.0`, verified against
[published PyPI metadata](https://pypi.org/project/customtkinter/6.0.0/) on
November 14, 2026 (Python >=3.7; project requires >=3.11). Its darkdetect dependency
is pinned to 0.8.0 in the complete development snapshot; existing packaging 26.3
also satisfies its requirements. No unrelated dependencies were upgraded. Runtime
installation now includes these GUI dependencies even for CLI users, but backend
use needs no display. Tk is supplied by Python/OS, not installed by pip. Review
CustomTkinter's published CC0 and darkdetect's license alongside the MIT application license before portable distribution. No binaries are bundled here.

## One window, five sequential steps

The Windows title bar and taskbar use the approved anvil. The shared header
keeps the identity at upper right through navigation, execution and Start over.
For example, `v0.1.0 · Development · abcdef12 · dirty` identifies local edits.
Packaged identifies a frozen application. Clean or dirty refers to its source
at construction. Missing evidence displays “source unknown”. An unfrozen wheel
without a checkout also displays Development with unknown source. Restart a
development session after editing to refresh the snapshot. See the
[distribution contract](windows-portable-distribution.md).

The owner-approved PR-08 follow-up replaces the three-tab interaction with one
window and five steps: **Media → Metadata → Operation → Review → Execution**.
`ui/wizard.py` owns navigation only; the same display-independent DesktopController,
immutable EditingIntent, backend services and generation-safe worker remain authoritative.
The step indicator is informational: it cannot bypass inspection, planning or authorization.
Back/Next preserve valid pending work. Busy work disables navigation and edits.
Execution has no Back path, including after completion; use safe Start over instead.

Start near 1100 × 800 logical pixels, bounded by the primary Windows work area and
CustomTkinter window scaling. Read-only SPI_GETWORKAREA excludes the taskbar; a
screen-size fallback is used off Windows or if that query fails. Normal resizing
is supported. Opening/replacing media, navigation and Start over never reset geometry.
All five content areas scroll. Tables have horizontal scrolling, fields expand,
labels wrap and focus scrolls controls into view. Native widget scaling coverage is
separate from actual Windows DPI and multiple-monitor acceptance.

### Media

Open Media (Ctrl+O) is available in Media only. Show filename and full source path,
container, HH:MM:SS duration, IEC file size, resolution and stream counts. Detailed
track editing belongs to Metadata and Operation. Next requires successful inspection.
A valid replacement resets editing/review intent; failed replacement preserves source,
selection and edits while invalidating review. Each user-initiated inspection failure
shows one modal **Unable to open media** dialog with controlled explanatory text,
including preservation of the previous workspace when applicable. Raw vendor logs or
unexpected exception text never appear. The existing bounded controlled category
remains in status; a second failure modal is not generated by polling.

### Metadata

The metadata list shows effective values and original indices. Select a track to edit
Language, Title, Default and Forced. Language selection, Default and Forced apply
immediately to pending output intent and refresh both track lists. They do not apply
pending Title text. The Apply button beside Title applies only Title; track switching
and Back/Next retain their existing valid-pending-title save behavior. Metadata shows
no extra source filename/path, copy-path button or help block. Text and bold change
markers do not rely on color. No metadata edit is required.

The Set as default action replaces the Default Yes/No selector. It always sets Yes,
including when clicked again on the current default; a separate status displays the
effective flag. Inspection never chooses a default for a source group that has none.
Default remains an at-most-one rule, not a mandatory default in every kind.
Set as default atomically clears effective defaults on all other session tracks
of the same kind (video, audio or subtitle), including excluded tracks and imported SRT.
Other kinds, inclusion, order, titles and Forced values stay intact. An excluded track
stays excluded even when designated default; no replacement is silently included.
Forced keeps a Yes/No selector: Yes clears same-kind peer Forced flags atomically,
while No clears the selected flag without assigning a replacement. Zero Forced is valid.
The planner rejects multiple effective Forced flags among included tracks of the same
video/audio/subtitle kind with CONFLICTING_FORCED_FLAGS. Source conflicts are not
normalized during inspection; they stay visible until explicitly resolved. Backend validation
still independently rejects conflicts. Reset track restores all selected-track metadata,
including pending title text; restoring an original Yes Default or Forced flag also
displaces same-kind peer flags. Reset all metadata changes requires a default-No confirmation and restores
all source metadata exactly, including external SRT metadata, without altering inclusion
or order. Cancelling leaves pending edits intact. Pre-existing conflicting source flags
can therefore reappear after Reset all; they remain visible and block the backend plan
until explicitly resolved. Resets invalidate review authority and never write media.

Select language opens a small native Tk search dialog. Search by name or code;
Down, arrows, Enter and Escape support keyboard use. A local catalog of more than
70 ISO 639-2 terminology codes is used without a runtime network dependency. It is
an intentionally bounded selection aid, not a complete registry or a replacement
for backend validation. Code/name provenance: [Library of Congress ISO 639-2](https://www.loc.gov/standards/iso639-2/php/code_list.php).
New selections store three-letter codes (for example fra/deu, not fr/de). Existing
unknown or bibliographic codes remain exact, available as **Preserve original code**.
**Unspecified** stores an explicit empty language intent, distinct from retaining an
unknown source value. Title clearing, false flag intent and source immutability remain.

### Shared track tables

Metadata, Remux and Extract reuse ui/track_table.py: identical grouped Video, Audio,
Subtitles, Attachments, Data and Other rows, headers, fixed column widths, changed-value
markers, selection styling, row height and horizontal/vertical scrollbars. Row data is
rendered once from immutable controller references and reused in both table views;
there is no duplicate compatibility, selection or stream-order policy. View scroll and
group expansion survive metadata refreshes. Table viewports resize with the window;
columns keep consistent widths and overflow uses the horizontal scrollbar.
Operation places the mode selector above a single fixed-height table; all mode-specific
controls sit below it. Switching Remux/Extract leaves table position/size/columns intact.

### Operation

This step owns grouped tracks, exact immutable source references and original indices,
within-kind ordering, include/exclude, multi-SRT import/deduplication and contextual
session-only removal. All initial source tracks remain included; unsupported tracks
are never silently omitted. Sorting is presentation-only. No extraction track is
chosen automatically. Metadata has its own list/editor; the Operation table shows
current effective metadata without duplicating that editor. **Edit imported metadata**
opens the same Metadata step for a selected imported SRT; Next returns to Operation.
Removing an imported source never deletes its file.

A visible Remux/Extract segmented control selects the Operation working mode.
Remux shows inclusion, within-kind movement, SRT import and contextual imported metadata
access. Extract hides import, inclusion, ordering and chapter controls, while keeping
the same informational table columns. Included/Order still describe remux intent and
do not determine which explicitly selected track is extracted. Keyboard inclusion/movement and SRT import actions are
also inactive in Extract; switching modes does not change inclusion or order.
Only the matching Remux or Extract action is visible at the bottom; it enters the same
automatically generated Review, without a generic Continue action.

Configure the current mode's output format and destination before review. Backend discovery
supplies extraction formats; there is no second compatibility matrix or hidden target
selector. The selected Operation row is the exact extraction target, including original
index; changing a selected extraction target clears its destination proposal without
changing other tracks' inclusion. Imported SRT is already independent, so Extract is
disabled for it. No selection or unsupported selection also disables Extract.

In Remux mode, the bottom **Remux** button is available with inspected media and no conflicting work;
it reviews all intended included tracks. In Extract mode, **Extract** reviews the supported
selected internal track. Both enter Review and automatically start planning. Intrinsically
invalid remux intent can reach Review for actionable errors, but cannot execute.
Choose MKV/MP4 for remux or the backend-supported extension for extraction, choose or
edit a new local destination, optionally suggest a free filename, and set chapter
preservation for remux. External import remains SRT-only; no external audio/video
import capability is exposed. Extraction remains limited to backend-discovered,
real-media-tested pairs, including the existing specific H.264/HEVC video cases;
this is not general video extraction support. Changes invalidate stale review; incompatible format/target
proposals are discarded. File checks/suggestions run on the existing worker. Native
Save never offers overwrite; execution rechecks paths and publishes exclusively.

### Review and the explicit execution decision

There is no Review plan button: entering Review starts planning against captured
immutable intent. While preparing, show working status and disable execution.
Present Source → Changes → Destination, exact files, included/excluded tracks/order,
copy/conversion, metadata changes, format, errors and material warnings. States are
**Ready to execute**, **Warnings require acceptance** and **Cannot execute**. All
warning occurrences remain visible in a scrollable summary, grouped by code with
source/index and suggestions; complete technical plan details remain expandable.
There are no per-warning checkboxes or Acknowledge selected action.

The single final action is **Accept warnings & execute** when pending warnings exist,
or **Execute operation** otherwise. No redundant confirmation popup follows it.
Displaying Review never authorizes anything. That explicit click captures generation,
immutable intent, reviewed plan/revision and exactly its pending warning codes. With
warnings, DesktopController first calls the existing revision-bound acknowledgement
rebuild. It then requires unchanged intent, current reviewed plan/revision, complete
issue occurrences, intrinsic validity, no pending warnings and precisely the expected
effective acknowledged codes. Only that matching acknowledgement reply can continue
the captured decision into the separate revision-confirmed ExecutionRequest.

Changed/rejected/failed/stale acknowledgement aborts continuation and remains in
Review for renewed user action; unrelated worker replies cannot launch execution.
Edits and cancellation revoke continuation, duplicate clicks are blocked, and closing
during acknowledgement revokes launch before waiting for a safe reply. No-warning
execution still requires the explicit click and exact revision confirmation. Backend
source reinspection/regeneration, validation and publication checks are unchanged.
ADRs 036 and 044 record the replacement of the previous two-click interaction.

### Execution, Start over and Close

Keep operation identity, phase, reliable percentage or activity, HH:MM:SS media position
and separate elapsed time, cancellation, validation, output path, cleanup and optional
technical diagnostics. No optimistic completion or fabricated percentage is introduced.
Critical recovery details remain visible when technical details are collapsed.
**Cancel operation** uses the backend control and waits for actual safe completion.

For `FFMPEG_FAILED`, show a likely cause, guidance, stage, publication and temporary
cleanup status. **Show technical result details** adds the stable code, category,
return code, FFmpeg version, reported stream index, truncation status and safe
excerpt. Expanded results also show the header identity and the short source
fingerprint. Unavailable fields read “unknown”. **Copy diagnostics** copies this
same expanded report even when collapsed. The report excludes destination and
source names, metadata and command lines. Only an explicit action writes to the
clipboard on the Tk thread. Clipboard failures leave the report visible with
inline guidance. Start over clears the report. Other jobs and running operations
hide the copy action. Failure preserves editing intent until an explicit reset.

After safely completed, cancelled or failed results, show **Start over** and **Close**.
Start over invalidates generations and clears sources/external intent, selection,
metadata fields, destinations, review/acknowledgement/confirmation, progress and results.
It cancels obsolete destination callbacks and retains geometry/preferences, sources
and published files. Reset is rejected while work, termination or cleanup is unverified.
Recovery instructions stay visible and unsafe restart/close stay blocked; no force-close
shortcut is provided. Close follows the existing safe controller lifecycle.

## Background work and lifecycle

ui/presentation_model.py owns immutable EditingIntent, display-independent
DesktopController and a small DesktopBackend composition of existing services.
ui/worker.py owns one non-daemon task thread, one result/error slot and one latest
progress value protected by a short lock. No unbounded queue, event bus, scheduler
or database exists. Inspection, SRT validation, filesystem-based planning, execution,
extraction and validation run on that worker. Workers never call Tk APIs.

The main Tk thread polls through after(), applies generation-matching replies and
renders widgets. Conflicting editing actions are disabled while busy. Progress
callbacks only replace a bounded value and return promptly. Frequent updates
coalesce; slow rendering cannot grow an event queue. Backend percentages/phases
are used without optimistic completion, and 100% is reserved for backend completion.
Observer phase preparing covers blocking inspection/planning as well as execution.

Cancel calls the current per-job backend token. It reports cancellation requested
and waits for the actual terminal result; it does not kill processes independently.
Existing Windows Job Object/Ubuntu process group termination, timeout and atomic
publication commitment semantics remain unchanged. A token request that arrives
after publication cannot remove a final output or convert success into cancellation.

Closing during work asks whether to keep the window open or request cancellation
and close only after a safe terminal reply. Tk is not destroyed while a worker is
active. Non-execution probes finish within their existing timeout; pending close
waits. Incomplete/unverified cleanup keeps recovery information visible and blocks
further operations/automatic close. An unexpected execution exception is likewise
treated as unverified cleanup. Recovery requires inspecting retained staging and
process status privately; no force-kill or automatic unsafe deletion shortcut is
provided. Published outputs remain untouched. After destruction, polling and late
worker replies cannot update widgets.

## Theme, sizing and keyboard

CustomTkinter follows system appearance, with a matching ttk Treeview palette
derived from the toolkit theme and refreshed on appearance changes. Errors are
identified by text/severity, not color alone. The window resizes; table/review and
results scroll. CustomTkinter's native Windows DPI support is retained, without
changing another process's DPI configuration. Automated widget scaling checks use
1.0/1.25/1.5; these do not certify actual OS DPI changes or every laptop resolution.
Window size can be adjusted for the desktop. Higher scaling and actual 100/125/150%
Windows settings remain in the manual acceptance checklist.

Ctrl+O opens media in Media, Ctrl+R enters Review from Operation, Ctrl+Enter makes
the explicit execution decision in Review, and Escape requests cancellation.
Alt+Left/Right use guarded Back/Next; they do not jump forward through review.
Each step gives focus to its primary control after layout.
The table supports arrows, Space inclusion and Alt+Up/Down within-kind movement.
Tab traversal reaches metadata/actions; adapted
CustomTkinter button/option/checkbox canvases expose focus with a visible outline.
Return/Space activate controls; Left/Right cycles option values. Native dialogs
provide their standard keyboard behavior. The adapter uses a small tested toolkit
canvas boundary; dependency upgrades must rerun native interaction tests.

CustomTkinter/Tk accessibility and screen-reader integration are limited; these
tests do not certify Windows UI Automation, Narrator, high contrast, WCAG, or formal
accessibility conformance. A manual Windows 10/11 keyboard/screen-reader check is
required before final product acceptance.

## Repeatable validation and native smoke

```powershell
python -m ruff check .
python -m ruff format --check .
python -m mypy
python -m pytest
python -m pytest tests/gui -v -s
python scripts/check_yaml.py
actionlint
python -m pip check
python -m build --no-isolation
```

Default pytest discovery runs offline unit and real-media integration directories;
it never needs a Linux display. Native GUI tests are explicitly invoked separately
on Windows Python 3.12 in the existing mandatory job. Each scenario runs in a fresh
process with one Tk root, matching the application lifecycle. Repeated roots in one
local interpreter produced Tcl initialization failures; process isolation avoids
cross-root state. Tests wait for actual layout/terminal conditions with bounded
deadlines, rather than assuming immediate rendering. Missing Tk/display/media tools
fail the invoked smoke suite; no hidden skip or fake passing desktop is used.

Smoke scenarios cover title/areas, track population/sorting/identity, explicit
metadata clearing, sequential review/authorization, progress/cancellation, safe close,
published cleanup-failure presentation, light/dark/widget scaling and teardown.
Controlled backend cases validate GUI interaction only. A separately identified
real GUI-to-backend synthetic H.264/AAC-to-video-only MP4 case validates actual
processing, source hash preservation, output inspection and staging cleanup.
Display-independent real orchestration also covers AC-01..12 and extraction using
actual services; low-level PR-01..05 tests remain unchanged except the now-authorized
runtime-dependency expectation. Final counts and hosted tool/build/log evidence
belong in the PR description, not assumed from this document.

Hosted Windows Server 2025 Tk widget tests are not a logged-in Windows 10/11 user
acceptance session. Screen capture was unavailable in the local execution desktop;
no screenshot is fabricated or presented as evidence. Native tests exercise real
widgets and event loops with dialogs controlled for determinism. They do not prove
human screen visibility, keyboard ergonomics or screen-reader behavior.

Manual Windows 10/11 checklist before final acceptance:

1. Launch from a clean development environment; resize at 100/125/150% OS DPI.
2. Inspect synthetic media; sort/select tracks and verify original indices.
3. Edit/apply/clear/reset metadata and flags, revert highlighted values, reorder peers,
   import duplicate/multiple SRTs and contextually remove one without deleting its file.
4. Review remux and extraction; verify automatic planning, exact target/order and actionable blockers.
5. Verify no execution before the final click, all warning occurrences visible, then
   choose Accept warnings & execute or go Back. There is no second confirmation popup.
6. Observe progress, cancel, then close during work; verify safe backend completion.
7. Inspect published/failed/cancelled and cleanup evidence; originals remain intact.
   Start over after each safe terminal state; verify empty Media and unchanged geometry.
   Confirm incomplete cleanup blocks restart/close and retains recovery information.
8. Check light/dark, full keyboard traversal, native pickers and screen-reader limits.

No recent-files/history persistence, telemetry, protocol media URLs, GUI process runner,
video/audio transcoding, batch, PyInstaller, portable ZIP, installer or release is
introduced. A separate future packaging PR must address dependency notices/license, executable
smoke and owner-authorized release gates separately.

## D24 trusted Windows network media sources

The owner-approved input extension accepts mapped paths such as `Z:\Media\movie.mkv`
and direct `\\server\share\movie.mkv`, including mapped inputs that strictly resolve
to UNC. Open Media and Add SRT use these filesystem inputs without mounting/copying
them or storing credentials. The extended UNC file form (`\\?\UNC\server\share\file`)
is also accepted so resolved long UNC identities can be reinspected. Other Windows
device-namespace paths remain unsupported.
Trust the selected server/share and content. HTTP/FTP/SMB URLs and other media
protocol inputs remain blocked; the tools retain `-protocol_whitelist file`.
The underlying Windows file provider performs network access, not a new FFmpeg
network protocol. This remains a trusted-file policy, not an OS sandbox.

Canonical source identity is resolved path, size and mtime. Original stream indices,
fresh complete inspection, plan revisions and warning/final-confirmation binding
are unchanged. The reviewed UNC is used again, so changing a drive mapping does not
redirect a confirmed input; a new inspection sees the new mapping. Selected network
media/SRT is opened read-only and never deleted. Existing codec policies still apply.

Output remains local-only. Canonical UNC and Windows volume classification reject
remote/unknown destinations, including mapped drives that retain their letter.
GetVolumePathNameW/GetDriveTypeW checks are repeated at staging and publication;
local persistent-ACL/hard-link validation and all ownership/collision/commitment/
cleanup protections remain. Network input does not authorize network output.
Native volume API references: [GetDriveTypeW](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-getdrivetypew)
and [GetVolumePathNameW](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-getvolumepathnamew).

GUI inspection errors now include the specific controlled backend message and exit
category, bounded to 1000 message characters. Missing sources, permission denial,
unavailable connections and source changes remain distinguishable; unexpected
exceptions and raw tool logs are not exposed. Drive mappings/share credentials
must already be available to the same user/session running the app. Elevated or
different sessions may not see the same mappings; the app does not bridge them.

Remaining network limitations: SMB disconnects/permissions/server changes can fail
at any reinspection boundary. Redirector/OS resolution/stat/open/read calls may
block beyond the ffprobe/FFmpeg process timeout, and cancellation/shutdown waits
for the worker to reach safe boundaries. SMB caching/coarse timestamps and edits
that preserve metadata are not fully detectable; no cryptographic input identity,
server transaction snapshot, alias deduplication or arbitrary provider guarantee
is claimed. Existing trusted-namespace/process containment limits remain. No
network publication, atomicity, ACL, durability or cleanup guarantee is claimed.

### Evidence and repeatable real-share check

Offline tests simulate mapped-to-UNC normalization and direct UNC, including SRT,
source identity/change/failure, original indices/file-only arguments, remux/extraction
to actual local private staging with controlled process/validator fakes, mapped/UNC
output rejection and native volume classification. They are not real SMB evidence.
Existing real local media and native GUI suites remain mandatory in all their
required CI environments. Do not rename these simulations as network integration.

The owner reports successful original UNC MKV extraction at cc592045 with 1,006
source/output packets and subtitle cues validated, successful local publication and
complete cleanup (the [UX validation record](ux-validation.md)). No mapped SMB drive was available to the agent;
network fault/recovery tests were not executed here. No SMB connection/dialect,
arbitrary remote-server compatibility or complete network acceptance is certified. Do not create
shares/mappings or use private media/credentials merely to fabricate passing evidence.

When the owner provides genuine trusted shares containing tiny synthetic fixtures,
run on native Windows with the same session/mapping used by the application:

```powershell
Get-SmbConnection | Select-Object ServerName, ShareName, Dialect
python scripts/check_network_sources.py `
  --unc-media "\\server\fixtures\tiny-h264-aac.mp4" `
  --mapped-media "Z:\fixtures\tiny-h264-aac.mp4" `
  --unc-srt "\\server\fixtures\captions.srt" `
  --local-directory "C:\MediaTrackEvidence"
```

The existing local evidence directory must support publication. Supply equivalent
mapped/UNC media (H.264/AAC MP4 for the enabled extraction path) and UTF-8 SRT, each
at most 16 MiB for this bounded evidence utility (SRT retains its tighter parser
limit). It uses actual Windows path resolution/native remote-drive classification,
real inspection, SRT import, remux and extraction to a unique local directory,
validates outputs and compares source hashes. Test-harness warnings are explicitly
acknowledged; the product GUI still requires user review/confirmation. Outputs are
retained locally for independent review; no share is written or automatically
cleaned. Failure returns nonzero, with no silent skip. Record the actual connection/
dialect, tool versions, platform, command result and retained output evidence before
claiming real SMB coverage. A Windows UNC file operation alone is not proof of the
underlying SMB dialect; correlate Get-SmbConnection with the actual input share.

Also manually inspect a genuine mapped/UNC MKV in the GUI, then disconnect the test
share or change a synthetic source after review and verify failure without final
publication. Choose a network destination and verify it is blocked. These tests
need an owner-controlled network environment and remain unavailable evidence here.

## External SRT encoding decisions

Operation -> Remux keeps Add SRT files. UTF-8/BOM-based files import automatically.
Ambiguous legacy input opens Select subtitle encoding with a worker-backed bounded
preview, supported choices, controlled validation feedback, Import and Cancel. Choices
are per-file, and preview content hashes are verified at import. Cancel preserves
existing media, subtitle tracks and edits. The Subtitle encoding action on an imported
row revises its intent and invalidates review and execution authority. Language metadata
is independent. No unrelated wizard redesign is introduced. The [codec and SRT compatibility contract](codec-and-srt-compatibility.md) owns details.
Consumer Windows layout/DPI/keyboard/manual acceptance remains outstanding.
