# Codec and SRT compatibility contract

## Stream copy matrix

| Kind | MKV | MP4 |
| --- | --- | --- |
| Video | H.264, HEVC, MPEG-4 Part 2, VP9, AV1, VP8, MPEG-2 | H.264, HEVC |
| Audio | AAC, MP3, Opus, AC3, E-AC3, DTS, FLAC, ALAC, Vorbis, PCM s16le/s24le/f32le, TrueHD | AAC, MP3 |
| Subtitle | SubRip; `mov_text` converted to SubRip | `mov_text`; SubRip converted to `mov_text` |
| Attachment | `text/plain` with a filename | None |

Subtitle conversion needs acknowledgement because the format can change. No audio or video encoder is used. Decisions use the inspected kind and codec, never the file extension. [Extraction](external-tracks-extraction-and-cancellation.md#extraction) has its own matrix.

Everything else is blocked, including VC-1, other PCM variants, ASS/SSA and bitmap subtitles. Muxing with FFmpeg is not enough to enable a codec: every entry in `domain/compatibility.py` has a test that runs the real product on Windows and Ubuntu with synthetic media, and compares packets, properties, metadata and original hashes. These tests validate small samples, not every profile or player. MP4 candidates need their own validation.

## External SRT text

- UTF-8, with or without BOM, and UTF-16 LE/BE with BOM are detected. Anything else needs an explicit choice of Windows-1252 or ISO-8859-1, because the bytes alone cannot distinguish them.
- UTF-16 without BOM, UTF-32 and other BOMs are rejected. A file with an invalid declared encoding is never retried as legacy text, and decoding is never lossy.
- Original bytes, decoded text and normalized text are limited to 8 MiB each, with at most 100,000 cues and 999 hours.
- Text is normalized to UTF-8 without BOM and LF. Content, order and times of the cues do not change. Control characters other than tab and newline are rejected.
- Generated SRT files are always validated as strict UTF-8.

The original file keeps its identity: path, size, time, stream index, effective encoding and the SHA-256 of the original and normalized content. Nothing is written on import. Before staging and before publication the file is imported again, so an edit with the same size and time is detected by its hash.

Execution writes the normalized UTF-8 copy in private staging and gives FFmpeg only that copy. It is removed with the rest of staging.

## Subtitle timing

The output cues must have the same text, count and order, and times within ±2 ms. Text differences are accepted only in an acknowledged conversion.

FFmpeg can shift all the streams together when it writes the container. That shift is measured on the copied video, never on the subtitles: up to the first three packets of each selected video must have the same hash in source and output, and agree on one translation within 2 ms. It is then applied to every cue. If the packets are missing or disagree, the output is rejected. The stream start in the metadata is not enough, because FFmpeg 6.1.1 can report zero when the packets start at 21 ms.

With [generated timestamps](avi-timestamp-recovery.md), the complete video and audio proof replaces that measurement.

A cue that ends after the selected media ([#25](https://github.com/ipeidro-source/media-track-forge/issues/25)) and some mux offsets ([#26](https://github.com/ipeidro-source/media-track-forge/issues/26)) can still fail duration validation. References: [FFmpeg format options](https://ffmpeg.org/ffmpeg-formats.html#Format-Options) and [input timestamps](https://ffmpeg.org/ffmpeg.html#Advanced-options).

## Import codes

| Code | Meaning |
| --- | --- |
| SRT_ENCODING_REQUIRED | An explicit encoding is needed |
| SRT_ENCODING_UNSUPPORTED | Unsupported encoding or BOM |
| SRT_ENCODING_INVALID | Invalid bytes for the chosen or declared encoding |
| SRT_STRUCTURE_INVALID | Empty file or not an SRT |
| SRT_CUE_INVALID | Invalid time, content or control character in a cue |
| SRT_LIMIT_EXCEEDED | Size or cue limit exceeded |
| SRT_UNREADABLE | The original cannot be read |
| SRT_STREAM_INVALID | ffprobe does not find exactly one SubRip stream |
| SRT_PROBE_FAILED | ffprobe is missing, timed out or failed |
| SRT_SOURCE_CHANGED | The original changed |

Messages contain guidance and, when known, the cue number. They never contain subtitle text, paths or FFmpeg output. `INVALID_EXTERNAL_SRT` is used only when validating a generated SRT.
