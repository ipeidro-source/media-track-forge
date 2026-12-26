# Codec and external SRT compatibility

**2026-12-20 · Acceptance.** The owner confirmed additional SRT encoding interpretation. #18–#20 are complete. The owner also confirmed external SRT playback and synchronization during generalized AVI recovery. See [the acceptance cases](ux-validation.md).

This contract implements the approved scope of [COMP-01 #17](https://github.com/ipeidro-source/media-track-forge/issues/17),
[COMP-02 #18](https://github.com/ipeidro-source/media-track-forge/issues/18),
[SUB-01 #19](https://github.com/ipeidro-source/media-track-forge/issues/19) and
[SUB-02 #20](https://github.com/ipeidro-source/media-track-forge/issues/20).
Issues remain the authoritative acceptance/backlog records. Final-head hosted
evidence belongs in the implementation PR; local evidence alone is not cross-platform verification.

## Explicit stream-copy matrix

| Kind | Existing MKV | New MKV evidence | MP4 (unchanged) |
| --- | --- | --- | --- |
| Video | H.264, HEVC, MPEG4, VP9 | AV1, VP8, MPEG2 Video | H.264, HEVC |
| Audio | AAC, MP3, Opus | AC3, E-AC3, DTS, FLAC, ALAC, Vorbis, PCM s16le/s24le/f32le, TrueHD | AAC, MP3 |
| Subtitle | SubRip | None | mov_text |

SubRip to MP4 mov_text and mov_text to MKV SubRip retain existing conversion
warnings and acknowledgement rules. No audio/video encoder is invoked in product
operations. Extraction remains its own unchanged matrix; MKV support grants neither
MP4 nor elementary extraction support.

`test_codec_expansion.py` generates tiny synthetic media for each new combination
and executes through the real product pipeline. It checks explicit mappings, codec
and independently validated technical/metadata/disposition properties, packet payload
hash equality, original hashes, no-overwrite publication and staging cleanup. AC3
cases include MPEG4 AVI, two differently labelled tracks, reordering/exclusion,
existing MKV and external SRT. Fixture encoding is test-only. DTS/TrueHD fixture
encoders require FFmpeg's experimental flag; stream-copy product commands do not.

VC-1 remains blocked: the local toolchain offers no fixture encoder and no
approved independently redistributable fixture has been introduced. Other PCM
variants are not inferred from the three tested variants. Candidate MP4 combinations
remain blocked pending separate container-specific validation; they are not enabled
merely because Matroska muxing works. Unsupported/missing runtime tools fail closed.

The mandatory Windows/Ubuntu suites execute every enabled case without capability
skips. Local results are provisional until both final-head hosted jobs pass.

## External SRT text and source contract

Recognize UTF-32/other unsupported BOM signatures before the shorter supported BOMs;
reject them. Strictly decode UTF-8 BOM, UTF-16 LE BOM or UTF-16 BE BOM. Without a BOM,
strict UTF-8 succeeds automatically; on failure require explicit Windows-1252 or
ISO-8859-1. UTF-16 without a BOM is not supported. Never retry malformed BOM-declared
data as legacy content. No lossy decoding, detector dependency or Unicode composition
normalization is used. ASCII/valid UTF-8 safely resolves text without identifying its
original encoding. Different explicit legacy choices remain distinct intent even if
they produce identical text.

`read_srt` bounds original bytes, decoded characters and normalized UTF-8 to 8 MiB
each, plus 100,000 cues. Input BOMs/CRLF/CR normalize to UTF-8 without BOM and LF;
existing cue parsing preserves multiline content, punctuation, ordering and timing.
Reject decoded NUL, C0 controls except tab/newline, and C1/DEL controls. UTF-16's
encoded zero bytes are not decoded NUL. Output/extraction SRT validation remains
strict UTF-8; external encoding support never relaxes generated-output checks.

**Recovery clock in remux v4.** Missing initial video PTS can defeat the ordinary
three-packet comparison. For qualified recovery only, [full matched A/V evidence](execution-and-validation-contract.md)
establishes zero translation independently of cue content. Reject missing proof.
Apply the same text, order, count and ±2 ms cue checks, original and normalized
hash checks and private UTF-8 staging. The ordinary clock algorithm stays unchanged.
The qualified cases include 25 fps XviD with two 48 kHz multichannel AC3
streams and 30 fps XviD with one 48 kHz stereo AC3 stream. The latter includes
a verified empty video slot. A cue crossing that slot stays on the original
clock. Profile limits and evidence requirements are in the [execution recovery brief](execution-recovery-and-icon.md).

ExternalTrack v3 adds effective `encoding`, original `source_sha256` and
`normalized_sha256`. Original resolved path, size/mtime, actual probed SubRip/SRT
identity and selected stream index remain authoritative. No normalized import-time
file or global cache is created. Execution re-imports independently before staging
and publication; even a same-size/same-mtime subtitle edit is rejected by its hash.

The private stage's `add_input` owns exclusive UTF-8 companion files and verifies
identity, bounded content hash and strict SRT structure. Only regenerated original
input slots are replaced internally. Proposed plan arguments retain original source
paths for review and require this execution preparation; callers must not execute
them directly for encoded external inputs. Normal termination/cancellation cleans
owned inputs and output together. Unverified termination retains them and recovery
state; foreign entries are never recursively removed. The output validator independently
compares cue count, text and millisecond timing; formatting-loss comparison applies
only to acknowledged subtitle conversion, never to audio/video.

Timestamp comparison uses one independent copied-video clock translation. For each
selected video, probe at most its first three packets in source/output, require matching
payload hashes, subtract the input format origin and require all packet translations to agree
within the existing 2 ms quantization bound. Apply that single measured translation to
every imported cue; never fit an offset to subtitle content or widen cue tolerance.
Missing/disagreeing packet evidence fails closed. Stream start metadata alone is not
trusted: FFmpeg 6.1.1 can report zero while actual copied video packets start at 21 ms. This accounts for FFmpeg's normal
input-origin removal and muxer-wide negative-timestamp shifting, including older
Matroska builds rebasing AAC preroll. [FFmpeg documents shared output shifting](https://ffmpeg.org/ffmpeg-formats.html#Format-Options)
and [input timestamp processing](https://ffmpeg.org/ffmpeg.html#Advanced-options).
Actual subtitle-only skew, drift or changed text still fails validation. Forced shared
translation and deliberately skewed real-mux regressions verify both outcomes.

## Desktop and diagnostics

Operation -> Remux keeps Add SRT files. Automatic imports show no encoding dialog.
An ambiguous file opens Select subtitle encoding, with supported options, at most
1,200 preview characters from the first eight cues, validation feedback, Import and
Cancel. Reads/decoding/probing run on the existing worker. Each file retains its own
choice; changing a later file never applies it to earlier files. Preview content is
hash-bound when accepting a choice. Cancel preserves primary media, existing tracks
and edits. Subtitle encoding on an imported row updates intent and invalidates
review/acknowledgement/confirmation; language metadata remains independent.

| Stable import code | Meaning |
| --- | --- |
| SRT_ENCODING_REQUIRED | Explicit encoding choice required |
| SRT_ENCODING_UNSUPPORTED | Unsupported encoding/BOM |
| SRT_ENCODING_INVALID | Invalid bytes for the selected/declared encoding |
| SRT_STRUCTURE_INVALID | Empty/non-SRT structure |
| SRT_CUE_INVALID | Invalid timestamp, cue content or decoded controls |
| SRT_LIMIT_EXCEEDED | Original/decoded/normalized size or cue-count bound |
| SRT_UNREADABLE | Inaccessible/unreadable original |
| SRT_STREAM_INVALID | Independent probe cannot establish one SubRip/SRT stream |
| SRT_PROBE_FAILED | Probe availability, timeout or operational failure |
| SRT_SOURCE_CHANGED | Original content/snapshot changed |

Messages contain only controlled guidance and, where available, a cue number; never
source text, private paths or vendor logs. These refine the former generic import
INVALID_EXTERNAL_SRT code. That historical code remains for strict generated-SRT
validation. Existing generic CHANGED_INPUT still applies to execution snapshot changes.


Duration/layout limits remain fail-closed under the existing independent media checks.
[Issue #25](https://github.com/ipeidro-source/media-track-forge/issues/25) records cues
beyond selected media duration; [Issue #26](https://github.com/ipeidro-source/media-track-forge/issues/26)
records elapsed-duration versus mux-offset evidence for more complex timestamp layouts.
These are separate from encoding support and are not bypassed by clock alignment.

### Deferred duration evidence

Reproduce the [external #25 report](https://github.com/ipeidro-source/media-track-forge/issues/25#issuecomment-7759433130) on Windows and Ubuntu. With 400 ms video, test cue ends at 1399/1400/1401 ms. The contributor observed MP4 format durations of 1399/400/400 ms while mvhd and MKV followed the cue ends. Compare stream, header and cue evidence separately. This Rocky Linux 7.0.2 result does not establish playback or a universal threshold. Keep #26 mux translation separate.
