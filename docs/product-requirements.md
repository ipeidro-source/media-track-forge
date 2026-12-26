# Product scope and requirements

Requirements are normative; they do not prove that something is implemented or accepted. See the [current status](status.md), the detailed behaviour in `openspec/specs/` and the evidence in the [UX validation record](ux-validation.md).

## Problem and users

Managing tracks, languages, subtitles and containers usually needs FFmpeg commands or several tools. Windows users with local recordings, personal archives or media that they are authorized to process need to see exactly what a file contains, and to keep, remove, add and extract tracks without losing quality.

The core is **inspect, select streams, review the plan, execute, validate the output**: local privacy, explicit operations per stream, stream copy and verified results.

## Scope

- Read local media with any number of video, audio and subtitle streams, including video without audio.
- Keep, remove, reorder, extract and label individual streams; add external SRT.
- Remux to MKV and MP4 with a tested compatibility policy. AVI and MOV are input only.

These need separate owner approval: transcoding, GPU, batch processing or library automation, presets, a player, bitmap subtitle OCR, subtitle synchronization, file-size prediction, external audio import, a headless service or Docker, and AI features. Downloading media and editing on a timeline are outside the product.

## Functional requirements

### Input and inspection

- **FR-01:** Open AVI, MP4, MKV, MOV and other media readable by ffprobe, with a clear error for unreadable files. Reading a format does not guarantee every output.
- **FR-02:** Support zero audio and zero subtitle streams. Show every detected track with index, type, codec, language, title and dispositions.
- **FR-03:** Add external SRT subtitles from local files. External audio is not supported.
- **FR-04:** Allow keeping no audio, no subtitles, and one or more video streams.

### Editing and output

- **FR-05:** Keep, remove and reorder tracks within their type, and set language, title, Default and Forced. Preserve compatible metadata that was not edited, name the tags that cannot be kept, and distinguish clearing a value from keeping it.
- **FR-06:** Remux to MKV or MP4 without encoding audio or video.
- **FR-07:** Convert supported text subtitles between SubRip and `mov_text` after a warning about formatting. Never convert bitmap subtitles to text silently.
- **FR-08:** Extract one stream to a file suitable for its codec when it can be copied, and explain the limits.
- **FR-09:** Let the user choose the destination. Never overwrite a file or modify the original.
- **FR-10:** Show the complete plan before execution: sources, kept, removed and added streams, conversions, destination, warnings and errors. Require an explicit decision.

### Execution and reliability

- **FR-11:** Work outside the UI thread, with progress where it can be calculated and safe cancellation.
- **FR-12:** Use explicit stream mappings and stream copy. No audio or video encoders.
- **FR-13:** Probe the output independently: container, duration, streams, codecs, order and metadata, and state what is uncertain.
- **FR-14:** Write to private staging, validate, then publish. Keep useful diagnostics after a failure and never publish partial output.
- **FR-15:** Support Windows 10 and 11 x64 with an understandable and accessible interface.

## Acceptance scenarios

| ID | Input | Action | Expected result |
| --- | --- | --- | --- |
| AC-01 | H.264/AAC MP4 | Remove all audio | Video-only MP4 |
| AC-02 | Multi-track MKV | Keep one audio, remove other audio and subtitles | Exactly the selected streams, copied |
| AC-03 | Xvid/MP3 AVI | Add SRT, output MKV | Valid MKV when the streams can be copied |
| AC-04 | MP4 with audio and SRT | Output MP4 | `mov_text` subtitle, audio and video copied |
| AC-05 | Silent video | Add SRT, output MKV | Video and subtitle, no audio |
| AC-06 | Input that MP4 cannot copy | Choose MP4 | Plan blocked, MKV suggested |
| AC-07 | Input path equals output path | Attempt execution | Rejected before writing |
| AC-08 | Running remux | Cancel | Original intact, no final output |
| AC-09 | Unicode and spaces in paths | Remux | Valid output |
| AC-10 | Several video streams | Keep only one | The chosen stream with its metadata |
| AC-11 | Malformed SRT | Import | Contextual error, nothing published |
| AC-12 | Destination already exists | Execute | Blocked or a new name requested |

Every scenario has automated tests with real FFmpeg and synthetic media. That does not replace the owner's manual acceptance on Windows.

## Non-functional requirements

- No telemetry and no network use by the application.
- Responsive interface, Unicode Windows paths, bounded probes and sanitized diagnostics.
- Tests never need copyrighted or personal media, secrets or downloads.
