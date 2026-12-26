# Risks, Technical Debt, and Open Questions

**Local #27 assumptions.** ADR-052 specifies values and scope, leaving field names
and qualification thresholds open. The [operation plan contract](operation-plan-contract.md)
defines the local names. Use [measured clock relationships](execution-recovery-and-icon.md)
and verify each selected stream independently.
The initial window and a later seek can miss defects. A whole-input Review scan
would impose unbounded latency on remote inputs. Full validation instead runs
before publication, so long or slow inputs can exceed scan limits and fail safely.
Original missing PTS cannot be recovered as historical facts. The proof checks
the unique constant-cadence timeline supported by decoded display order and
available anchors. Packed pictures, variable clocks, other frame rates and
unproven offsets need their own evidence. Keep #25 and #26 independent.

An AVI header count can include empty time slots. Trusting that difference
alone could hide loss. Counting decoded frames alone could collapse a real
pause. Require corroboration from a classic AVI index, the physical gap and
surrounding media, original anchors and the output clock. Unsupported index
forms fail closed if a gap needs proof. Remote reads can outlast cancellation
until the OS returns control. The original owner file is unavailable for another
run after the generalization. Keep its earlier acceptance separate.

The measured byte-clock prefix contains only zeros and yields no decoded frame.
Its authoring intent and player treatment are unknown. Retain the packet and
its measured timing exactly within MKV clock resolution. Dropping it, generating
silence or moving the first decoded frame would change the observed timeline.
Other prefix lengths, content or decode behavior remain unqualified. A successful
structural review cannot guarantee the complete scan or playback will succeed.

**2026-12-19 · Planning update.** Publication policy is resolved by ADR-050. Outstanding risks include benign missing PTS, late defects outside the sample, privacy leakage, mux clock ambiguity (#26) and late subtitles (#25). Keep NAS writing separate. See the [implementation brief](execution-recovery-and-icon.md).

## Interpreting process errors (ADR-051)

For [#28](https://github.com/ipeidro-source/media-track-forge/issues/28), English
FFmpeg signatures indicate a likely cause. Builds can change wording and report
multiple faults. Equally strong conflicting categories produce an unknown result.
Prefer a controlled fallback over copying unrecognized vendor text. A reported
stream number alone cannot distinguish source and output mappings after reordering.
Use neutral packet wording and omit conflicting indices. No classification
authorizes recovery or changes a reviewed plan.

## Risk register

| ID | Risk | Mitigation |
| --- | --- | --- |
| R01 | Output container incompatible with one or more input codecs | Probe each stream and validate the plan; block rather than implicitly transcode; suggest MKV |
| R02 | Text and bitmap subtitles require different operations | Type subtitle streams explicitly; only permit supported text→`mov_text` transformations |
| R03 | Chapters, tags and attachments may disappear during remux | Plan metadata mapping explicitly, test preservation and report omissions |
| R04 | FFmpeg versions/builds have different capabilities | Detect installed executables and verify tested behavior |
| R05 | Corrupt input or failed operations can produce bad output | Staged output, post-run validation, no overwrite of source/destination |
| R06 | File locks, long Windows paths and Unicode issues | Real Windows integration tests; argument arrays; safe path handling |
| R07 | Cancellation can leave orphaned processes | Explicit Windows process-tree management |
| R08 | FFmpeg redistribution and codec patent/license constraints | Keep executables external initially; legal review before bundling |
| R09 | Promised file-size savings may be inaccurate | Separate stream removal from transcoding and disclose estimation uncertainty |
| R10 | Overly broad MVP | Enforce approval gates and small PRs |
| R11 | Mature free competitors limit general converter differentiation | Focus on predictable track operations and later library automation |

## Historical risk checkpoint (November 15, 2026)

- Original MKV retest at `59408c0` failed inside the old combined packet-scan stage.
  That code alone could not identify the operation. The owner's direct read-only
  result confirms a source-count timeout at 30.078 seconds on a 1,660,724,038-byte
  UNC file. Complete scans had incorrectly shared the 30-second metadata budget.
  The correction separates an explicit default 300-second packet-scan limit, observes
  cancellation, and keeps every completeness check ([extraction contract](external-tracks-extraction-and-cancellation.md)). A source timeout
  does not prove an SMB fault or guarantee success within 300 seconds. No sampling,
  retries or larger capture bounds are introduced; owner-reported original-file success is recorded in the [UX validation record](ux-validation.md).
- The long synthetic HEVC/E-AC-3/SubRip fixture also exposes a separate nonzero
  clock-origin/rebasing mismatch after both counts pass. Timing rejection remains
  intact; this does not explain a failure still inside packet scanning. Any timestamp
  correction must preserve independently verified cue timing rather than widen tolerance.

- PR-08: synthetic MP4 gaps reproduce clear-sample packet mismatch. The owner's MKV
  source-count timeout is a distinct failure, confirmed by direct read-only diagnosis
  rather than attributed to MP4 clear samples. Original-file extraction after correction
  is now owner-reported successful; complete SMB transport/failure acceptance remains pending.
- PR-08 proposes plan version 2 for metadata preservation (ADR-042), requiring fresh
  review for v1 callers. Compatible known tags are explicitly mapped and validated;
  arbitrary tags, casing and FFmpeg-generated tags cannot be guaranteed byte-identical.
  Unsupported names require acknowledgement. Alternative implicit metadata copying
  was rejected as unverifiable. Owner approval of the migration is pending review.
- Subtitle packet evidence uses the existing 8 MiB probe cap and 100,000 cue limit;
  large dumps, unavailable durations or unsupported text layouts block safely.
- Multi-primary media composition remains future product scope, not PR-08 functionality.
- PR-08 language selection uses a local searchable ISO 639-2 catalog; the backend
  retains validation authority. It does not rewrite original unknown codes or claim
  a complete language registry.
  Native scaling tests do not certify OS DPI, screen readers, multiple monitors or
  consumer Windows ergonomics. Final owner review of the revised workflow is pending.

- NAS/SMB output is an owner-approved **new requirement**, not implemented; choose validated secure staging, exclusive no-overwrite publication and recovery under disconnect/ACL/race conditions. Real share tests required.
- D24 mapped/UNC read support is implemented, but genuine SMB transport acceptance is still pending.
- Windows 10/11 manual UI, accessibility, OS DPI and portable executable acceptance are pending.
- MIT is approved for own code; third-party notices, FFmpeg external dependency checks, winget/update UX and distribution compliance remain outstanding.

## Historical open questions (preserved for traceability)

- Confirm product name, repository slug, trademark availability and final external branding.
- **Resolved direction:** MIT for application code; third-party notices and codec/license checks remain necessary.
- Confirm exact MVP support for external audio and any subtitle formats beyond SRT; test rather than promise broad compatibility.
- Specify behavior for multiple video streams, MKV attachments and chapters, forced/default subtitle flags, and metadata loss when changing containers.
- Determine codec-specific file extensions and bitstream-filter requirements for track extraction.
- Confirm final English UI wording and accessibility expectations.
- **Resolved direction:** standalone `onefile` `.exe` plus portable `onedir` ZIP without installer; external FFmpeg/ffprobe mandatory. Startup and winget guidance are planned.
- Define end-user positioning: general local tool versus library optimization specialist.
- ADR-050 governs pre-release publication. Stable promotion requires owner approval.
- Re-estimate effort after PR-02 and PR-03.

These questions do not prevent initial scaffolding, but the relevant ones must be closed before the MVP is declared complete.

## PR-01 assumptions and contradictions - November 14, 2026

- The request approves Python 3.11+, the tooling stack and PyInstaller portable artifact targets; older proposed/deferred ADR wording is updated. CustomTkinter and the application license remain undecided.
- Initial package version is `0.1.0`; it identifies the scaffold and does not represent a published product. Exact `v<version>` tags are the future policy.
- The older architecture lists specialized modules, while PR-01 requests layers. Use four empty layer namespaces and add specialized modules only when their behavior is implemented. Alternative: a flat package of adapters; rejected because it obscures dependency direction.
- The reference project's floating Windows runners are not reused. Both selected Actions were independently checked for Node 24, release existence and major-version changes. See the [development guide](development.md) for sources.
- Exact development pins are a reproducible resolution baseline, not a hash lock. Cross-platform compatibility requires all CI matrix jobs. Dependabot proposals may require coordinated transitive pin updates.
- Stable Action tags are mutable. SHA pinning is a possible later hardening change; do not claim supply-chain immutability.
- The final application license and dependency notices remain release blockers. Do not invent a LICENSE or bundle FFmpeg/PyInstaller executables now.
- Release infrastructure means a tested version/tag validator plus documented future gates in PR-01. Alternative: runnable placeholder packaging workflow; rejected because executable-specific acceptance cannot yet be meaningful. No release workflow exists.
- Windows Server CI is not evidence of Windows 10/11 GUI compatibility. Native desktop and executable smoke checks remain deferred.

## PR-02 scope and limitations - November 14, 2026

- Owner approved D1-D3: public version 1 JSON, external configurable local-only
  ffprobe and mandatory real synthetic-media integration on both CI platforms.
- Source identity uses path/size/mtime before/after inspection. It is not a hash
  identity or a guarantee against concurrent replacement with unchanged metadata.
- File-only ffprobe protocols and input URL/UNC rejection block direct and nested
  network protocols. They are not an OS sandbox; local demuxer references can read
  local files, and mounted network storage/mapped drives may look like local files.
- Timeout kills/reaps the ffprobe process; trusted overrides that spawn other
  programs are not process-tree sandboxed. Future processing cancellation remains
  separate work. Decode CPU/memory limits require OS-level isolation if later needed.
- Captured output is bounded (8 MiB stdout, 64 KiB stderr); very large metadata is
  rejected with exit 6. Raw diagnostics are suppressed; nonzero exit 4 cannot always
  distinguish corrupt, unsupported or inaccessible media from ffprobe alone.
- Optional invalid scalar metadata becomes null; malformed structural collections
  fail. Empty stream arrays are accepted. Missing chapter arrays are empty.
- Language/title extraction uses exact lowercase ffprobe tag names while preserving
  every string tag verbatim. Unknown case variants remain available in tags.
- CI uses maintained apt/Chocolatey packages rather than pinned binary URLs. Tool
  versions can change; record observed versions and fail missing fixture capabilities.
- Existing architecture prose describes future operations, not PR-02 behavior.
  JSON contract v1 and the inspection implementation take precedence for inspection.
- GUI, licensing, packaging, output compatibility, subtitle import, extraction,
  remuxing and publication questions remain unresolved and outside this PR.

## PR-03 limitations and resolved policy choices

- D4-D8 are owner approved. This PR enables a narrow tested allowlist rather than
  all candidates. DTS, AC-3/E-AC-3, ASS/SSA, image subtitles, FFV1/PCM output and
  unknown combinations stay blocked; they need separate real cross-platform evidence.
- Text/plain null-codec attachments with filename/MIME metadata are the only
  enabled attachments. Other attachment types and all MP4 attachments are blocked.
- MP4 chapter copying remains blocked: it can introduce additional data streams
  and needs a separate expected-output policy. Primary chapter times/titles into
  MKV are tested. Other tags/secondary chapters require explicit loss acknowledgement.
- Real testing found Matroska may omit explicit und language tags; warn without
  silently normalizing requested intent. MP4 metadata semantics are uncertain.
  Stream/global tags outside the supported policy and nonzero other dispositions
  are disclosed losses. Exact metadata or chapter-ID round-tripping is not promised.
- Hosted FFmpeg 6.1.1 shifted chapter bounds by roughly 21 ms in the mixed H.264/AAC
  fixture. Chapter timing is explicitly uncertain and requires acknowledgement;
  the integration test checks a 50 ms fixture tolerance, not a general product
  duration-validation guarantee. FFmpeg 9/local builds did not show the same shift.
- More than one effective default per stream kind blocks. Alternative silent
  default selection was rejected. Missing flags stay absent in domain snapshots;
  command generation disables auto-default but muxers may emit zero-valued flags.
- Warning acknowledgement is bound to the exact immutable plan/diagnostic revision
  and submitted codes, not a persisted authorization. Caller-supplied inspection/external-validation provenance is trusted;
  the planner is not a sandbox for forged in-memory domain objects.
- Source/destination checks are read-only and subject to races, mounted-network
  limitations and noncryptographic size/mtime identities. Missing output parents
  are not created. Future execution must revalidate, stage, validate and publish;
  proposed direct output arguments do not implement that safety workflow.
- Compatibility tests establish tiny representative mux cases on observed builds,
  not every codec profile/player or runtime build. FFmpeg is external. No binary
  bundling, importing, GUI, execution, publication or release policy is changed.

## PR-04 safety assumptions and residual limits

- Staging is same-filesystem, owner-private and exclusive. Filesystem hard-link
  semantics are mandatory, with no unsafe fallback. Unix mode 0600/private Windows
  DACL remains on the final inode. No user output directories are auto-created.
- Trusted local destination namespaces exclude adversarial same-principal/admin
  reparse/inode replacement. Source reinspection and ownership checks detect
  ordinary changes but cannot eliminate all filesystem races or same-metadata
  encoded-content attacks. Final-name collisions are protected by the atomic link.
- Atomic visibility is not transactional crash durability: file data is fsynced,
  directory entries are not universally crash-committed. Network/FAT-like/mapped
  storage is not promised. Unsupported primitives fail rather than copy/rename.
- Windows job assignment has a brief launch interval; malicious overrides escaping
  before assignment and deliberate POSIX new-session children are not sandboxed.
  Ordinary descendants are terminated and quiescence checked. Unverified stop
  retains staging, closes our descriptor and reports cleanup incomplete.
- Timing bounds derive from source/output ticks and frame/packet metadata. Missing
  stream timing or coarse/variable frame clocks reduce guarantees explicitly.
  Metadata inspection does not prove every packet decodes or that indistinguishable
  same-codec streams have byte-identical content; selected tests compare packets.
- ExternalTrack records remain blocked by execution: full SRT importing is deferred.
  Internal approved subtitle conversion is allowed. No codec allowlist expansion,
  signing, bundling, GUI, extraction, cancellation UI or release change is implied.
- Failed cleanup after successful publication reports published=true with failed
  state; it never rolls back by deleting a valid final file. Recovery should inspect
  only the reported destination parent's .mediatrack-* artifacts privately and
  confirm no process writes before manual deletion. Never delete unknown contents.

## PR-05 bounded choices and residual risks

D14-D18 resolve SRT encoding/structure, initial extraction and backend cancellation/
progress within the [external tracks, extraction and cancellation contract](external-tracks-extraction-and-cancellation.md). Older importer/extraction deferrals are historical.
Strict UTF-8/BOM avoids guessing encodings; unsupported legacy files need conversion
outside the product. Cue timing supports 0..999 hours, 8 MiB and 100,000 cues.
PR-05 initially enabled six exact source/codec/format combinations; PR-08 adds
Matroska MP3 extraction. AC-3, MKV video/AAC extraction and other profiles stay blocked. Positive equal full packet counts
provide elementary truncation evidence when timing is absent, not full decoding or
content identity. MP4 AAC edit-list priming/padding is not representable in ADTS.
PR-05 rejected mov_text empty/clear samples when packet counts changed; PR-08
replaces that subtitle-only assumption with independent text/timing cue evidence.
Trusted synchronous listeners must return promptly or they can delay cancellation/
timeout observation; the backend owns no unbounded event queue. GUI integration must
use bounded latest-value delivery. Source snapshot/noncryptographic identity, trusted
filesystem namespace, process containment gaps, private final permissions and lack
of power-loss durability remain unchanged. Release/license/desktop risks remain open.
No G3 acceptance is implied until independent review and owner acceptance.

## PR-06 desktop risks and choices

D19-D23 resolve the GUI toolkit/workflow/threading scope (ADRs 034-038). Initial
all-included intent avoids silent omissions but may require explicit correction
for incompatible streams/default conflicts. No recent-files/history is persisted.
CustomTkinter 6.0.0 and its pinned development dependencies install for CLI users
without initializing a display. Toolkit keyboard focus uses a small canvas adapter
that must be retested on upgrades. Screen-reader/UI Automation/high-contrast support
is limited; actual Windows 10/11 OS-DPI/manual acceptance remains open. Repeated local
Tk roots caused Tcl initialization errors, so native test scenarios run in isolated
processes. Local screen capture was unavailable; screenshots are not fabricated.
Hosted Server 2025 widget tests are not interactive consumer desktop certification.
Unverified termination/cleanup blocks further work and keeps recovery details visible;
the GUI provides no unsafe force-close/kill/delete shortcut. Existing filesystem,
process containment and source identity limits remain. PR-07 license/notices,
packaging, executable validation and owner release approval remain separate work.

## D24 Windows read-only network source limits

ADR-039 supersedes the former UNC input rejection for trusted Windows media/SRT.
Canonical snapshots/reinspection/revisions remain; source input and local-only
output policies are separate. Native Windows remote/unknown volume rejection also
covers mapped destinations retaining drive letters. SMB access depends on session/
permissions/connectivity; OS filesystem I/O can outwait subprocess limits and metadata
may be cached/coarse. Canonical path/size/mtime is not a transaction/content hash.
Aliases not canonicalized by Windows are not universally deduplicated. File-only
FFmpeg protocols do not sandbox Windows filesystem providers. Genuine SMB evidence
is unavailable in this environment (no mapping; enumeration unavailable); offline
simulation and actual local tests must not be presented as proof of remote access.
The explicit real-share utility/manual procedure is in the [Windows desktop UI contract](windows-desktop-ui.md). Network output
requires a separate capability/safety decision. No credentials or shares are created.

## Owner-approved wizard assumptions and residual risks

The five-step design supersedes the compact tab workflow. One explicit final click
represents both the user's warning decision and execution confirmation, but internal
acknowledgement regeneration and exact revision confirmation remain separate. An
unmatched/failed acknowledgement never continues automatically; backend checks remain.
A local catalog of more than 70 terminology codes avoids a network/framework dependency;
it is not the complete ISO registry. Existing unknown/bibliographic codes remain exact,
including when another field is edited; explicitly choosing Unspecified clears them.
Imported tracks reuse the same Metadata step through a contextual action. These are
reversible presentation choices; alternatives and rationale are in ADR-044.
Primary work-area startup sizing does not prove multi-monitor or real OS-DPI ergonomics.
The owner must review the new workflow, keyboard/screen-reader limitations, small-screen
layouts and safe recovery presentation. A successful original UNC extraction does not
certify SMB dialect, disconnection recovery, ACL failures or network output safety.

## December 13 Metadata/Operation refinement assumptions

Default uniqueness uses the backend's track-kind grouping across the current session,
including excluded and imported tracks. Choosing Yes clears peers in one immutable
intent update; no originals are changed. Reset track may displace a peer to restore an
original default. Reset all instead means exact source restoration: pre-existing source
conflicts stay visible and must be resolved before execution. Silently normalizing them
on global reset was rejected because it would contradict that action's scope. Title-only
Apply coexists with the existing save-on-track-switch/Back/Next behavior; discrete
changes do not commit pending Title text. These are reversible presentation choices.
Mode-specific controls do not broaden supported imports or extraction. Actual OS-DPI,
compact-layout readability and keyboard ergonomics still require owner checks.

## Table and Default/Forced continuation

Default means at most one effective default per kind, not exactly one. The explicit
Set as default action transfers designation without toggling the selected default off.
No automatic assignment on inspection, mandatory subtitle defaults or implicit inclusion
is authorized. Exactly-one-per-kind remains a separate owner decision with consequences
for absent flags, excluded tracks and subtitles. Forced exclusivity is owner-approved:
zero is valid; Yes transfers and No clears. The planner now rejects included same-kind
Forced conflicts instead of silently accepting them. Both kinds of original conflict can
reappear after exact reset-all and require explicit resolution. Metadata Title remains
pending across discrete edits. Actual OS-DPI/keyboard/table ergonomics remain manual checks.

## Current deferred findings

For [#34](https://github.com/ipeidro-source/media-track-forge/issues/34),
the local design uses a short working-source digest. A commit alone conflates
different edits. Hashing the whole checkout would include unrelated files.
The [selected inputs](windows-portable-distribution.md) exclude dependencies,
build environment and most documentation. The digest can collide. Concurrent
edits can produce a mixed snapshot, and slow filesystem reads can delay startup
despite the Git deadlines. Use a stable checkout for verification and the
artifact checksums for byte identity. A wheel without frozen metadata or a
checkout cannot establish its revision.

GitHub Issues are authoritative for deferred work; the current open list is in the [current status](status.md#open-backlog). Issues #17–#20 are closed and remain historical acceptance records. This document does not maintain an actionable backlog.

## December 20, 2026 open risks

- **Release verification race (#39):** the v0.1.1 publication created its draft but could not confirm it immediately; recovery required a manual re-run of the failed job.
- **Launch-environment tool discovery:** FFmpeg was not found when v0.1.1 was launched directly from a browser, while Explorer launches succeeded. The inherited `PATH` is the likely but unconfirmed cause; relevant to #40.
- **Unpinned FFmpeg:** CI installs the current Chocolatey/distribution FFmpeg and users install the current winget package, while no minimum supported version is defined. Version-dependent behavior (for example the FFmpeg 6.1.1 timing offset) can drift without detection.
- **Documentation drift:** status was previously duplicated across several documents; ADR-056 makes the [current status](status.md) the single live status.

## Codec and external SRT contract extension

Legacy encodings remain explicit because bytes cannot reliably distinguish Windows-1252 from ISO-8859-1. Resource caps, controlled errors, source hashes and owned staging bound normalization risk. VC-1, further PCM variants and unvalidated MP4 combinations remain outside the enabled matrix. Issues #17-#20 remain the authoritative acceptance records; the [codec and SRT compatibility contract](codec-and-srt-compatibility.md) records constraints rather than a duplicate actionable backlog.
