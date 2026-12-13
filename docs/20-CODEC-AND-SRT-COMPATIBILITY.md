# Codec and external SRT compatibility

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

VC-1 remains blocked: mandatory fixture toolchains have no VC-1 encoder and no
approved independently redistributable fixture has been introduced. Other PCM
variants are not inferred from the three tested variants. Candidate MP4 combinations
remain blocked pending separate container-specific validation; they are not enabled
merely because Matroska muxing works. Unsupported/missing runtime tools fail closed.

The mandatory Windows/Ubuntu suites execute every enabled case without capability
skips. Local results are provisional until both final-head hosted jobs pass.
