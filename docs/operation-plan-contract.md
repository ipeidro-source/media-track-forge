# Operation plan contract (`plan_version` 4)

An `OperationPlan` describes a remux completely before anything is executed: sources, selected streams, output, changes, diagnostics and the proposed FFmpeg arguments. It is immutable and planning never writes files or runs FFmpeg. Execution consumes it through the [execution contract](execution-and-validation-contract.md).

It is separate from the [inspection](inspection-contract.md) JSON (`schema_version` 1) and from the [extraction](external-tracks-extraction-and-cancellation.md) JSON (`extraction_version` 1).

## API

```python
from mediatrack_forge.application.planning import OperationPlanningService
from mediatrack_forge.domain.planning import OutputProfile, StreamReference, TrackSelection

selection = TrackSelection(StreamReference(asset.source, asset.streams[0].index))
plan = OperationPlanningService().plan((asset,), (selection,), OutputProfile("mkv", "output.mkv"))
```

`sources` is an ordered tuple of inspected `MediaAsset`; each position is its FFmpeg input index and position zero is the primary source. The service only reads the filesystem to check sources and destination.

For AVI to MKV, a client must also call `TimestampReview.review` on the plan before collecting warnings, and again after rebuilding it with acknowledgements. Confirm the resulting revision, even if timestamps are preserved; otherwise execution can reject the plan with `INVALID_PLAN`. See the [recovery contract](avi-timestamp-recovery.md).

## Fields

| Field | JSON type | Meaning |
| --- | --- | --- |
| plan_version | integer | Exactly 4 |
| timestamp_policies | array | One entry per non-external source, in order; see below |
| revision | string | SHA-256 of the plan content; see [revision](#revision-and-acknowledgement) |
| acknowledged_revision | string or null | Revision reviewed by the caller; a missing or stale value acknowledges nothing |
| sources | array | Complete inspection documents in FFmpeg input order |
| output | object | `container`: mkv or mp4; `requested_path`: original string; `path`: resolved absolute path, or null if invalid |
| selections | array | Requested order of `{reference, include, metadata}`, including exclusions and invalid requests |
| output_format_tags | object | Container tags of the primary source that are preserved |
| external_tracks | array | External tracks, defined below |
| included | array | Output streams in final order; blocked requests stay in selections and issues |
| excluded | array | `{reference, explicit, action: "exclude"}` for every stream left out, including data and unknown kinds |
| preserve_chapters | boolean | Whether the primary chapters were requested; true by default |
| chapter_input_index | integer or null | 0 when chapters are copied to MKV, otherwise null |
| preservation | array | `{category, status, detail, reference}`; status is preserve, modify, exclude, unsupported or uncertain |
| issues | array | `{code, severity, message, suggestion, reference}` |
| intrinsically_valid | boolean | No issue with severity error |
| acknowledged_warnings | array of strings | Effective acknowledged codes; empty if the acknowledged revision does not match |
| pending_warnings | array of strings | Warning codes without acknowledgement |
| execution_allowed | boolean | Valid, without pending warnings and with arguments. It is not an authorization to run |
| confirmation_required | boolean | Always true |
| arguments | array of strings or null | Proposed arguments, including `ffmpeg`; null with errors or pending warnings |

### References and metadata

A `reference` is `{source: {path, size_bytes, modified_time_ns}, index}`. Path, size and modification time identify the inspected file, and `index` is the original ffprobe index, never an output position or a row of the interface.

Selection `metadata` is `{language, title, default, forced}`. Null preserves the source value, an empty string clears a tag and false clears a flag. Unknown languages and `und` are not normalized. NUL bytes are rejected.

### Included streams

| Field | Type | Meaning |
| --- | --- | --- |
| reference | object | Original source and stream |
| input_index | integer | Position in `sources`, on the left of `-map` |
| output_index | integer | Final position |
| kind | string | Original stream kind |
| source_codec | string or null | Inspected codec |
| target_codec | string or null | Copied codec, `mov_text` or `subrip` for a conversion, null for a text attachment |
| action | string | `copy` or `convert_subtitle`. There is no audio or video encoding |
| output_tags | object | Compatible source tags with the requested changes |
| output_disposition | object | Default and forced values, 0 or 1; missing source values are not invented |

### External tracks

`ExternalTrack` contains `source`, `intended_kind`, `stream_index`, `codec`, `format_name`, `metadata`, `validated`, `encoding`, `source_sha256` and `normalized_sha256`. `ExternalSubtitleService` creates it with an inspected source; see [external SRT](external-tracks-extraction-and-cancellation.md#external-srt).

A record that is not validated, or that does not match its inspected source, blocks the plan. The planner does not read the subtitle, and execution validates it again without trusting the record. The proposed arguments keep the original paths: do not run them directly for an external subtitle, because execution replaces its input with a private UTF-8 copy.

### Timestamp policies

| Field | Meaning |
| --- | --- |
| source | Source identity |
| policy | `preserve` (default) or `generate_missing_pts` |
| reason | `early_detection`, `late_selection` or null |
| video_index | Original index of the inspected video, or null |
| sample | `not_applicable`, `unsupported`, `clean`, `inconclusive` or `qualified` |
| evidence_sha256 | Digest of the sample: timing fields, packet hashes and positions, and decoded pictures; null if there is no evidence |
| video_slots | Declared number of frame slots verified by a complete sample, or null |
| missing_pts | Whether missing PTS were seen, regardless of eligibility |

`generate_missing_pts` requires a `qualified` sample, a reason and the `TIMESTAMP_RECOVERY_REQUESTED` warning. Generation adds only `-fflags +genpts` before the affected `-i`.

## Selection, order and metadata

- No stream is selected automatically. Streams that are not mentioned are excluded with a warning, and duplicated or unknown references are errors.
- At least one supported video is required. No audio and no subtitles is valid.
- Output order is video, audio, subtitle and attachment; the caller's order is kept inside each group.
- More than one effective Default, or more than one effective Forced, among included streams of the same kind is an error. The service never chooses one. None is valid.
- Preserved container tags of the primary source: title, artist, album, comment, genre, date, copyright and description. Preserved stream tags: language and title, plus comment, description and the attachment `filename` and `mimetype` in MKV, or `handler_name` in MP4. Known names are compared without case. The others are named in a warning.
- Dispositions other than default and forced are lost with a warning. MP4 language, title and disposition round trips are uncertain, and Matroska can omit an explicit `und`. FFmpeg can add its own encoder, duration and brand tags.
- Chapters are copied only from the primary source to MKV, with times and titles. FFmpeg can shift their times, so this needs acknowledgement. Requesting chapters in MP4 is an error, because it can add data streams. Excluded chapters and other chapter tags produce warnings.
- MKV accepts `text/plain` attachments with a filename and without codec. Other attachments are blocked.

The codecs of each container are in the [compatibility contract](codec-and-srt-compatibility.md).

## Issues

Severity is info, warning or error. `code` is stable, `message` is English, and `suggestion` and `reference` can be null. The order is deterministic for the same request and filesystem state.

Errors:

```text
NO_SOURCE DUPLICATE_SOURCE SOURCE_CHANGED INVALID_SOURCE INVALID_STREAM_IDENTITY
EXTERNAL_TRACK_NOT_VALIDATED EXTERNAL_METADATA_CONFLICT UNSUPPORTED_OUTPUT_CONTAINER
OUTPUT_EXTENSION_MISMATCH DESTINATION_EXISTS SOURCE_DESTINATION_CONFLICT
INVALID_DESTINATION DUPLICATE_SELECTION UNKNOWN_STREAM_REFERENCE
UNSUPPORTED_CODEC_FOR_CONTAINER INVALID_METADATA VIDEO_REQUIRED
CONFLICTING_DEFAULT_FLAGS CONFLICTING_FORCED_FLAGS CHAPTER_COPY_UNVALIDATED
TIMESTAMP_RECOVERY_AVAILABLE TIMESTAMP_RECOVERY_UNVERIFIED
```

Warnings:

```text
FORMAT_METADATA_EXCLUDED STREAM_METADATA_EXCLUDED LANGUAGE_UND_UNCERTAIN
DISPOSITION_LOSS DISPOSITION_ABSENCE_UNCERTAIN MP4_METADATA_UNCERTAIN
SUBTITLE_FORMATTING_MAY_CHANGE STREAM_IMPLICITLY_OMITTED CHAPTERS_EXCLUDED
CHAPTER_METADATA_EXCLUDED CHAPTER_TIMESTAMPS_UNCERTAIN TIMESTAMP_RECOVERY_REQUESTED
TIMESTAMP_RISK_UNVERIFIED TIMESTAMP_SAMPLE_INCONCLUSIVE
```

## Revision and acknowledgement

The revision covers the plan version, sources, selections, external tracks with their encoding and hashes, timestamp policies, output, mappings, preservation decisions and all diagnostics with their occurrences. Only the acknowledgement and the generated arguments are left out. Any other change, even one that keeps the same warning codes, needs a new review.

First generate and review a plan. Then repeat the request with `acknowledged_warnings=frozenset(reviewed.pending_warnings)` and `acknowledged_revision=reviewed.revision`. Codes without the matching revision acknowledge nothing, and acknowledgements never override errors. The final confirmation is a separate step of execution.

The revision is an opaque equality check: obtain it from the planner. It is not a secret, an authorization or a hash of the media content. Plans from older versions must be generated and reviewed again.

## Arguments and destination

Arguments contain an explicit `-map`, codec, disposition and metadata per output stream, the muxer, `-n` and `-protocol_whitelist file` for each input. Automatic copying of metadata and chapters is disabled. The generator rejects blocked plans on its own.

The destination must be local, with the extension of the container, and must not exist or match any source. URLs, network volumes and invalid Windows names are rejected, and Windows paths are compared without case. Folders are not created. Execution checks everything again, because paths can change after planning.

## Versioning and complete example

`ui.operation_plan_json` provides `plan_document` and `serialize_plan`. Keys are sorted, Unicode is escaped, arrays keep their order and nonfinite numbers are rejected. Consumers must ignore unknown fields and codes and honour the severity. Removing or renaming fields, or changing their type or meaning, requires a new `plan_version`.

A test compares this example with the real serialization. It contains one H.264 stream without warnings; the paths and the revision are illustrative.

```json
{
  "plan_version": 4,
  "timestamp_policies": [
    {
      "source": {
        "path": "/examples/source.mkv",
        "size_bytes": 7,
        "modified_time_ns": 1794667285644668300
      },
      "policy": "preserve",
      "reason": null,
      "video_index": null,
      "sample": "not_applicable",
      "evidence_sha256": null,
      "video_slots": null,
      "missing_pts": false
    }
  ],
  "output_format_tags": {},
  "revision": "0000000000000000000000000000000000000000000000000000000000000000",
  "acknowledged_revision": null,
  "sources": [
    {
      "schema_version": 1,
      "source": {
        "path": "/examples/source.mkv",
        "size_bytes": 7,
        "modified_time_ns": 1794667285644668300
      },
      "format": {
        "name": null,
        "long_name": null,
        "duration_seconds": null,
        "bit_rate_bps": null,
        "tags": {}
      },
      "streams": [
        {
          "index": 5,
          "kind": "video",
          "codec": "h264",
          "language": null,
          "title": null,
          "disposition": {
            "default": 0,
            "forced": 0
          },
          "duration_seconds": null,
          "properties": {
            "width": null,
            "height": null,
            "channels": null,
            "sample_rate_hz": null,
            "channel_layout": null,
            "pixel_format": null,
            "bit_rate_bps": null,
            "codec_long_name": null,
            "profile": null,
            "time_base": null,
            "average_frame_rate": null
          },
          "tags": {}
        }
      ],
      "chapters": []
    }
  ],
  "output": {
    "container": "mkv",
    "requested_path": "/examples/output.mkv",
    "path": "/examples/output.mkv"
  },
  "selections": [
    {
      "reference": {
        "source": {
          "path": "/examples/source.mkv",
          "size_bytes": 7,
          "modified_time_ns": 1794667285644668300
        },
        "index": 5
      },
      "include": true,
      "metadata": {
        "language": null,
        "title": null,
        "default": null,
        "forced": null
      }
    }
  ],
  "external_tracks": [],
  "included": [
    {
      "reference": {
        "source": {
          "path": "/examples/source.mkv",
          "size_bytes": 7,
          "modified_time_ns": 1794667285644668300
        },
        "index": 5
      },
      "input_index": 0,
      "output_index": 0,
      "kind": "video",
      "source_codec": "h264",
      "target_codec": "h264",
      "action": "copy",
      "output_tags": {},
      "output_disposition": {
        "default": 0,
        "forced": 0
      }
    }
  ],
  "excluded": [],
  "preserve_chapters": true,
  "chapter_input_index": null,
  "preservation": [
    {
      "category": "format_tags:0",
      "status": "preserve",
      "detail": "Compatible primary tags are preserved; other input tags are disclosed.",
      "reference": null
    },
    {
      "category": "language",
      "status": "preserve",
      "detail": "Preserve available value; no missing value is invented.",
      "reference": {
        "source": {
          "path": "/examples/source.mkv",
          "size_bytes": 7,
          "modified_time_ns": 1794667285644668300
        },
        "index": 5
      }
    },
    {
      "category": "title",
      "status": "preserve",
      "detail": "Preserve available value; no missing value is invented.",
      "reference": {
        "source": {
          "path": "/examples/source.mkv",
          "size_bytes": 7,
          "modified_time_ns": 1794667285644668300
        },
        "index": 5
      }
    },
    {
      "category": "other_tags",
      "status": "preserve",
      "detail": "Compatible tags survive edits; unsupported tags are disclosed by name.",
      "reference": {
        "source": {
          "path": "/examples/source.mkv",
          "size_bytes": 7,
          "modified_time_ns": 1794667285644668300
        },
        "index": 5
      }
    },
    {
      "category": "default",
      "status": "preserve",
      "detail": "Explicit flag intent; missing source flags remain absent in the snapshot.",
      "reference": {
        "source": {
          "path": "/examples/source.mkv",
          "size_bytes": 7,
          "modified_time_ns": 1794667285644668300
        },
        "index": 5
      }
    },
    {
      "category": "forced",
      "status": "preserve",
      "detail": "Explicit flag intent; missing source flags remain absent in the snapshot.",
      "reference": {
        "source": {
          "path": "/examples/source.mkv",
          "size_bytes": 7,
          "modified_time_ns": 1794667285644668300
        },
        "index": 5
      }
    }
  ],
  "issues": [],
  "intrinsically_valid": true,
  "acknowledged_warnings": [],
  "pending_warnings": [],
  "execution_allowed": true,
  "confirmation_required": true,
  "arguments": [
    "ffmpeg",
    "-nostdin",
    "-v",
    "error",
    "-n",
    "-protocol_whitelist",
    "file",
    "-i",
    "/examples/source.mkv",
    "-map",
    "0:5",
    "-map_metadata",
    "-1",
    "-map_metadata:s",
    "-1",
    "-map_chapters",
    "-1",
    "-c:0",
    "copy",
    "-disposition:0",
    "0",
    "-f",
    "matroska",
    "/examples/output.mkv"
  ]
}
```
