# Domain Model

**Local Blocks A and B.** Execution failures can carry immutable technical details. Remux v4 carries one immutable TimestampPolicy per primary input. See the [implementation brief](execution-recovery-and-icon.md).

## Implemented PR-02 inspection entities

`domain/media.py` uses frozen dataclasses. Nested stream/chapter collections,
tags and dispositions are tuples; no mutable raw ffprobe dictionaries are exposed.

| Entity | Implemented fields |
| --- | --- |
| MediaSource | resolved Path, size_bytes, modified_time_ns |
| MediaFormat | name, long_name, duration_seconds, bit_rate_bps, tags |
| MediaAsset | source, format, ordered streams tuple, ordered chapters tuple |
| Stream | original index, normalized kind, codec, language, title, disposition, duration_seconds, properties, tags |
| StreamProperties | width/height, channels, sample_rate_hz, channel_layout, pixel_format, bit_rate_bps, codec_long_name, profile, time_base, average_frame_rate |
| Chapter | original id, start_seconds, end_seconds, title, tags |

The [public contract](inspection-contract.md) defines types and units.
Indices are unique, source-local and unmodified; order is preserved independently
of index order. Attachment/data/unknown streams survive normalization. Zero audio,
zero subtitles and multiple video streams are valid inspection snapshots. Missing
scalar metadata stays None; unknown language codes and Unicode remain unchanged.
Inspection does not require video: future main-video output invariants below apply
to planning, not probing. Source size/mtime is rechecked after successful probing.

## Original operation model proposal (historical)

The following original proposal is retained for traceability, **not** as the current domain API. PR-03–PR-05 implemented planning/execution/validation domain and application values documented below and in the plan, execution and extraction contracts.

| Entity / value object | Responsibility | Representative fields |
| --- | --- | --- |
| `MediaSource` | Immutable reference to a local input file | path, size, modifiedAt, probeVersion |
| `MediaAsset` | ffprobe inspection snapshot | formatName, duration, streams[], metadata, chapters |
| `Stream` | Identified input stream | sourceId, inputIndex, kind(video/audio/subtitle/attachment/data), codec, language?, title?, disposition, properties |
| `ExternalTrack` | Track from another local file | path, streamIndex, kind, format, metadata |
| `TrackSelection` | Inclusion, ordering and metadata intent | sourceStreamId, included, outputOrder, language?, title?, default?, codecAction |
| `OutputProfile` | Requested file format and destination | container(mkv/mp4), targetPath, overwritePolicy=reject |
| `CompatibilityIssue` | Warning or blocker | severity, streamId?, code, message, suggestedAction |
| `OperationPlan` | Reviewable intended operation | sources, selections[], profile, issues[], expectedStreams, planVersion |
| `ExecutionJob` | Concrete operation execution | jobId, status, progress?, startedAt, finishedAt, logRef?, temporaryPath |
| `ValidationReport` | Output verification evidence | expected/observed, checks[], passed, warnings[] |

## ExecutionJob state machine

`planned → running → validating → completed`

Cancellation: `running → cancelling → cancelled`.

Failures: `running` or `validating → failed`. A failed job may retain temporary output under a documented recovery policy. Never declare completion before validation and safe publication.

## Invariants

- Source files are never modified or deleted.
- A main video output requires at least one video stream in the MVP; **zero audio and zero subtitle streams are valid**. Audio-only output is a separate future decision.
- Every output stream has an explicit source or documented transformation.
- MVP video/audio operations are stream-copy or blocked. Supported text subtitle conversions are explicit.
- Blocking compatibility issues prevent execution. Any source/track/container change invalidates and rebuilds the plan.
- Existing final destinations are not overwritten unless a future approved policy explicitly changes this.
- Language tags should be normalized as appropriate for the output container while preserving unknown (`und`) languages and known metadata limitations.

## Persistence and interfaces

Optional local persistence for GUI preferences only; no relational database and no cloud service in the MVP. Operation plans and validation reports may be serialized to versioned JSON. CI logs must not contain personal media, private URLs, or user paths.

## Future domain extensions

Phase 1 adds `TranscodePlan` and codec/quality settings. Phase 2 adds `BatchJob`, reusable rules, and runtime capabilities. New entities must not make the MVP core depend on a GUI.

## Implemented PR-03 planning entities

PR-08 proposes plan version 2 with immutable `output_format_tags`, included in the
revision and serialized explicitly. MetadataIntent keep/change/clear semantics and
source snapshots are unchanged; the [operation plan contract](operation-plan-contract.md) defines the migration from version 1.

| Entity | Actual responsibility |
| --- | --- |
| StreamReference | Full immutable PR-02 source identity plus original stream index |
| MetadataIntent | Optional language/title/default/forced changes; null preserves |
| TrackSelection | Reference, inclusion/exclusion and metadata; request order is explicit |
| ExternalTrack | Source, intended kind, optional inspected index/codec/format, metadata and validation claim |
| OutputProfile | Requested container and destination path |
| CompatibilityIssue | Stable code, severity, reference, message and suggestion |
| PreservationDecision | Category and preserve/modify/exclude/unsupported/uncertain status |
| PlannedStream | Original source stream, input/output indices, action, expected codec/tags/dispositions |
| ExcludedStream | Reference/source stream, explicit versus implicit exclusion, exclude action |
| OperationPlan | Sources, all intent, included/excluded streams, chapters, diagnostics, acknowledgements and proposed arguments |

PlannedStream carries the expected-output responsibilities; a second duplicate
ExpectedOutputStream model is unnecessary. Frozen tuples/frozensets keep snapshots
immutable. The original mutable ExecutionJob proposal was not adopted; the implemented execution/validation equivalents are explained below. Complete
fields, semantics and versioning are defined in [plan contract v1](operation-plan-contract.md).

## Implemented PR-04 execution values

ExecutionRequest carries plan, reviewed_revision, confirmed_revision (None by
default) and ProcessConfiguration. ExecutionResult has immutable state/history,
bounded structured diagnostics, optional ValidationReport, published destination,
published flag and cleanup_complete. ValidationReport contains expected stream
summary, observed inspection snapshot and structured ValidationChecks; checks
distinguish passed/warning/error and record optional timing evidence in seconds.
These values provide the ExecutionJob/ValidationReport responsibilities without
introducing a mutable job scheduler. Completed requires validation, publication
and normal cleanup. Failed and timed_out were implemented by PR-04; PR-05 subsequently implemented cancellation. Existing inspection and operation-plan field semantics are unchanged.

## FFmpeg failure evidence (ADR-051)

`ProcessOutcome` and `ExecutionResult` append an optional `ffmpeg_diagnostic`
field, defaulting to `None`. The frozen `FFmpegDiagnostic` records the running
stage, a stable `FFmpegCategory`, the actual return code when available, optional
version and stream index, reconstructed excerpt and truncation flag. An index is
the number FFmpeg reported. It does not identify a source track or media kind.
The primary `ExecutionDiagnostic` remains `FFMPEG_FAILED`. Cleanup evidence is
independent. Raw captures, arguments and execution diagnostics never enter a plan
revision. Block A left inspection, remux v3 and extraction schemas unchanged.

## Implemented PR-05 values

SubtitleCue carries immutable structural timing/text evidence without changing
inspection entities. ExtractionPlan specializes the immutable operation primitives
with extraction_version and bitstream_filters, serialized separately from remux v1.
ProgressEvent is immutable phase/determinate/percent/processed-time/terminal evidence.
Execution states additionally include preparing, cancelling and cancelled; successful
result histories retain the prior sequence while observers receive preparation.
CancellationToken/ExecutionControl are per-job application coordination objects,
not mutable media intent or global scheduler state. The exclusive publication link
is the commitment boundary; cancellation never removes a published result.
Audio-only/subtitle-only extraction is valid within its matrix, while main remux
still requires selected primary video. See the [external tracks, extraction and cancellation contract](external-tracks-extraction-and-cancellation.md) for fields and API semantics.

## PR-06 presentation state

EditingIntent belongs to ui, not the domain: it holds immutable inspected sources,
ordered explicit selections, external records, mode/container/destination/chapter
intent and one extraction reference. DesktopController tracks request generation,
reviewed/confirmed revision, current plan, progress/result and safe-close state.
StreamReference retains its full backend identity through table sorting/navigation.
No domain/media snapshot or public schema changes. Presentation lifecycle values do
not replace backend execution states or publication authority. The [Windows desktop UI contract](windows-desktop-ui.md) defines
the GUI behavior and bounded worker ownership.

## Codec and external SRT contract extension

The v4 policy binds the original MediaSource, selected video index, preserve or
generate_missing_pts, decision reason, sampling outcome, observed missing PTS,
declared video slots and canonical evidence digest. VideoClock stores a rational
rate and source tick. A slot can elapse without a picture only when independent
AVI evidence accounts for it. Private timing evidence leaves inspection v1 intact.
A late selection is an immutable StreamReference in editing intent. Only the matching
session failure and renewed source evidence can activate it. The [v4 contract](operation-plan-contract.md)
defines the serialized fields. Extraction has no policy and retains its prior fingerprint.

Remux plan v3 adds ExternalTrack encoding, original SHA-256 and normalized SHA-256. Original MediaSource and genuine stream index remain authoritative. Inspection and extraction schemas are unchanged. ADR-048 and the [codec and SRT compatibility contract](codec-and-srt-compatibility.md) define canonical revision and normalization semantics.
