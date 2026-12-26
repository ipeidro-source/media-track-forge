# External tracks, extraction, cancellation and progress

## External SRT

```python
inspector = InspectionService(FFprobeAdapter())
subtitle, external = ExternalSubtitleService(inspector).import_srt(
    "captions.srt", MetadataIntent(language="eng", title="English", default=True)
)
# Add subtitle to sources and external to external_tracks, and select its real index:
selection = TrackSelection(
    StreamReference(subtitle.source, external.stream_index), metadata=external.metadata
)
```

Pass `encoding="windows-1252"` or `encoding="iso-8859-1"` when the import asks for it. The import checks the structure and also requires ffprobe to find exactly one SubRip stream. Encodings, limits and codes are in the [compatibility contract](codec-and-srt-compatibility.md#external-srt-text).

Language, title, Default and Forced are independent of the encoding and must match the selection. The file, its encoding and its hashes are part of the plan revision. The primary source must still provide a selected video. External audio or video and other subtitle formats are not supported.

## Extraction

Extraction copies one stream of one source to its own file. Only these combinations are enabled, each tested with real media on Windows and Ubuntu:

| Source | Codec | Extension | Muxer | Action |
| --- | --- | --- | --- | --- |
| MP4, except MOV | H.264 | .h264 | h264 | Copy, `h264_mp4toannexb` |
| MP4, except MOV | HEVC | .h265 | hevc | Copy, `hevc_mp4toannexb` |
| MP4, except MOV | AAC LC | .aac | adts | Copy |
| AVI, Matroska | MP3 | .mp3 | mp3 | Copy |
| Matroska | SubRip | .srt | srt | Copy |
| MP4, except MOV | `mov_text` | .srt | srt | Subtitle conversion |

The filters only change the packaging of the stream; they do not encode. Extraction drops container metadata, chapters and dispositions, and a `mov_text` conversion can lose style: both need acknowledgement.

```python
plan = ExtractionPlanningService().plan(asset, original_stream_reference, "output.h264")
# Show the plan and obtain the acknowledgement before calling again:
plan = ExtractionPlanningService().plan(
    asset,
    original_stream_reference,
    "output.h264",
    acknowledged_revision=plan.revision,
    acknowledged_warnings=frozenset(plan.pending_warnings),
)
# Only after a separate final confirmation:
result = ExtractionExecutionService().execute(
    ExecutionRequest(plan, plan.revision, plan.revision), control=control
)
```

`supported_extensions` returns the valid extensions of a stream, so no client keeps its own matrix.

`extraction_document` and `serialize_extraction` produce the JSON with `extraction_version` 1: revision, sources, selection, output, included stream, `bitstream_filters`, issues, acknowledgements, validity and arguments. Its fields use the types of the [operation plan](operation-plan-contract.md), with the real muxer in `output.container`. New fields can be added; any other change needs a new version.

### Validation

Extraction uses the [same execution](execution-and-validation-contract.md) as remux, with its own validator:

- exact format, one stream of the expected kind and codec, the same technical properties and no chapters;
- for audio and video, a complete packet count of source and output, positive and equal;
- for subtitles, every cue with text must match in text and time, within one millisecond. Only empty `mov_text` samples, which clear the screen, are ignored, and the packets of the output must match its cues;
- if both durations are known, the normal tolerance, plus two blocks of 1024 samples for AAC, because ADTS cannot store the MP4 edit list.

Elementary formats can lack a duration. The complete packet count is then the proof against truncation, and the result says so with `EXTRACTION_TIMING_PACKET_VERIFIED`. It is not a full decode.

### Packet scan failures

`EXTRACTION_SOURCE_PACKET_SCAN` and `EXTRACTION_OUTPUT_PACKET_SCAN` say which file failed, with one of these reasons: `TIMEOUT`, `STDOUT_LIMIT`, `STDERR_LIMIT`, `EXECUTABLE`, `PROBE_FAILED`, `IO`, `JSON_INVALID`, `STREAM_LAYOUT`, `COUNT_UNAVAILABLE`, `COUNT_INVALID` or `COUNT_EMPTY`.

A complete scan reads the whole container, even for a small subtitle, so it can be slow on a network source: a 1.6 GB file on a share took 110 seconds. It is never replaced by a sample. To measure one file without writing anything, run on Windows from the repository, with the same user session as the application:

```powershell
$media = Read-Host 'Media path (kept local)'
python scripts/diagnose_extraction_packets.py --source $media --stream-index 5 --timeout-seconds 120
```

It prints one JSON line without names or paths. Exit code 0 means that the packets were counted, 1 that the scan failed and 2 that the arguments are not valid. The limit can be up to 300 seconds. `--output` also counts an existing local SRT. `TIMEOUT` does not prove a corrupt file or a network fault.

## Cancellation

Each operation receives its own `ExecutionControl` with a `CancellationToken`; do not reuse them. `cancel()` can be called from any thread. It returns true before publication and false afterwards.

Cancellation is checked before staging and launch, during FFmpeg and packet scans, around validation and before publication. A metadata probe in progress finishes or reaches its limit. The process is stopped and verified as in any other case. If that fails, the failure takes precedence and staging is kept.

A lock orders cancellation and publication: either the cancellation arrives first and nothing is published, or the publication completes and the result says so. A published file is never removed as a rollback.

## Progress

`ExecutionControl(listener=callback)` delivers immutable `ProgressEvent` values on the worker thread: phase, `determinate`, `percent`, `processed_seconds` and `terminal`. The phases are preparing, running, validating, publishing, cancelling and the final state.

- The percentage uses the durations of the selected audio and video. If one is missing, as in a subtitle extraction, progress is indeterminate. The container duration is never used in its place.
- It never goes back and stops at 99% until publication and cleanup finish. It is an estimate.
- There are at most ten periodic events per second, without a queue. Progress lines are limited to 4096 bytes and FFmpeg text is never exposed.
- The listener must return quickly, because it can delay cancellation. If it raises an exception it is disconnected, with the `PROGRESS_LISTENER_FAILED` diagnostic, and the operation continues.
