# MediaTrack Forge

<p align="center"><img src="img/project-banner.svg" alt="MediaTrack Forge — inspect, remux and manage video, audio and subtitle tracks with FFmpeg" width="100%"></p>

**Manage media tracks, add subtitles and remux video files without re-encoding audio or video.**

A free, open-source, Windows-first desktop media track manager built with Python, CustomTkinter, FFmpeg and ffprobe. Designed for local media workflows, explicit stream selection and safe, independently validated output.

[![CI](https://github.com/ipeidro-source/media-track-forge/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ipeidro-source/media-track-forge/actions/workflows/ci.yml)
[![MIT license](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-blue)](https://www.python.org/)

**[Download a tested Windows build](https://github.com/ipeidro-source/media-track-forge/actions/workflows/ci.yml?query=branch%3Amain)** · [Report an issue](https://github.com/ipeidro-source/media-track-forge/issues) · [Roadmap](docs/02-ROADMAP.md)

> Development preview: portable Windows builds are available through successful full CI runs. No GitHub Release has been published yet. Consumer Windows 10/11 acceptance remains pending.

## What you can do

- Inspect MKV, MP4, AVI and other readable media using ffprobe: codecs, resolution, duration, stream order, metadata and dispositions.
- Remux selected streams to MKV or MP4 using a tested compatibility policy and audio/video stream copy.
- Add external SRT subtitles, including UTF-8, BOM-declared UTF-16 and explicitly selected Windows-1252 or ISO-8859-1.
- Edit track language, title, Default and Forced flags; reorder, include or exclude tracks.
- Extract supported video, audio and subtitle streams into separate files.
- Review planned changes and warnings before running an operation; follow progress and cancel safely.

Original media is never modified. Existing destinations are never overwritten. Output is written to private staging, independently validated, and published only after the operation succeeds.

## Quick start — Windows

1. Open a successful full [CI run on main](https://github.com/ipeidro-source/media-track-forge/actions/workflows/ci.yml?query=branch%3Amain) and download the Windows x64 artifact. GitHub sign-in is required for Actions artifact downloads.
2. Extract the downloaded artifact. Use the standalone `MediaTrackForge.exe` or extract the versioned portable ZIP and keep its entire application folder together. Python is bundled; no installer is required.
3. Ensure FFmpeg and ffprobe are on PATH. Startup checks run offline and provide guidance if tools are missing. One manual installation option is `winget install --id Gyan.FFmpeg --exact`. Review the package before installing; restart after PATH changes.
4. Follow the five-step wizard: **Media → Metadata → Operation → Review → Execution**. Choose Remux or Extract, configure the destination, review warnings, then execute.

CI artifacts are unsigned review builds and expire after 14 days. Verify checksums and origin before running. See [portable usage](docs/PORTABLE-USAGE.md) and [distribution and verification](docs/19-WINDOWS-PORTABLE-DISTRIBUTION.md) for details.

## Formats and compatibility

| Output | Validated video copy | Validated audio copy | Subtitle handling |
| --- | --- | --- | --- |
| MKV | H.264, HEVC, MPEG4, VP9, AV1, VP8, MPEG2 | AAC, MP3, Opus, AC3, E-AC3, DTS, FLAC, ALAC, Vorbis, selected PCM variants, TrueHD | SubRip copy; supported mov_text conversion |
| MP4 | H.264, HEVC | AAC, MP3 | mov_text copy; supported SubRip conversion |

Extraction has its own narrower matrix: selected H.264/HEVC, AAC, MP3 and SRT workflows. See the [compatibility contract](docs/20-CODEC-AND-SRT-COMPATIBILITY.md) and [extraction contract](docs/16-EXTERNAL-TRACKS-EXTRACTION-AND-CANCELLATION.md) for exact source/container combinations, encoding rules and limits.

### Current limitations

- No audio/video transcoding, arbitrary codec passthrough, general external audio/video imports, batch processing or subtitle synchronization.
- Trusted Windows mapped-drive and UNC inputs are supported read-only; outputs must use supported local volumes. Network output is not implemented.
- Some legacy AVI timestamp layouts and complex duration/timing cases remain unsupported. See [#27](https://github.com/ipeidro-source/media-track-forge/issues/27), [#25](https://github.com/ipeidro-source/media-track-forge/issues/25) and [#26](https://github.com/ipeidro-source/media-track-forge/issues/26). Unsupported or unverified output fails safely.

## Development

Python 3.11+; Windows is the target desktop platform. The core is also tested on Ubuntu. Start with [AGENTS.md](AGENTS.md), the [architecture](docs/04-ARCHITECTURE.md) and the [development guide](docs/12-DEVELOPMENT-AND-DELIVERY.md).

```powershell
git clone https://github.com/ipeidro-source/media-track-forge.git
cd media-track-forge
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pip install --no-build-isolation --no-deps -e .
python -m pip check
python -m mediatrack_forge.ui.desktop
```

The public inspection CLI emits structured JSON:

```powershell
mediatrack-forge inspect "C:\Media\example.mkv"
```

Planning and execution are available through Python services; there is no public remux/editing CLI.

### Architecture

The desktop UI is separated from application orchestration, immutable domain models and infrastructure adapters. Declarative operation plans bind review and authorization to a revision. The execution layer regenerates and checks the plan, uses explicit FFmpeg mappings, manages cancellation and staging, and independently validates output before exclusive publication.

### Tests and CI

```powershell
python -m ruff check .
python -m ruff format --check .
python -m mypy
python -m pytest tests/unit tests/ci
python -m pytest tests/integration -m integration -v
python -m pytest tests/gui -v
```

Real-media integration requires FFmpeg/ffprobe on PATH and uses synthetic fixtures. Native GUI tests require Windows. CI checks Windows Python 3.11–3.13 and Ubuntu 24.04 Python 3.12, plus packaged Windows operations and distribution integrity. The stable `CI result` check aggregates mandatory jobs; narrowly classified documentation changes may skip heavier checks.

See [quality and testing](docs/07-QUALITY-AND-TESTING.md) and [Windows packaging](docs/19-WINDOWS-PORTABLE-DISTRIBUTION.md) for the isolated build environment, PyInstaller recipes, license inventory, checksums and verification. Merging into main does not publish a Release.

## Contributing

Open or search [GitHub Issues](https://github.com/ipeidro-source/media-track-forge/issues) before starting work. Discuss changes against the approved scope and architecture, use a topic branch and pull request, and include relevant tests and documentation. Use English for repository artifacts and synthetic, privacy-safe evidence.

## Documentation

| Area | Reference |
| --- | --- |
| Product | [Vision](docs/01-VISION-AND-SCOPE.md) · [Roadmap](docs/02-ROADMAP.md) · [Requirements](docs/03-MVP-REQUIREMENTS.md) |
| Engineering | [Architecture](docs/04-ARCHITECTURE.md) · [Domain model](docs/05-DOMAIN-MODEL.md) · [Decisions](docs/06-ARCHITECTURE-DECISIONS.md) |
| Contracts | [Inspection](docs/13-INSPECTION-CONTRACT.md) · [Planning](docs/14-OPERATION-PLAN-CONTRACT.md) · [Execution](docs/15-EXECUTION-AND-VALIDATION-CONTRACT.md) |
| Desktop and distribution | [Wizard](docs/17-WINDOWS-DESKTOP-UI.md) · [Portable usage](docs/PORTABLE-USAGE.md) · [Packaging](docs/19-WINDOWS-PORTABLE-DISTRIBUTION.md) |
| Project maintenance | [Current status](docs/00-CURRENT-STATUS.md) · [Risks](docs/10-RISKS-AND-OPEN-QUESTIONS.md) · [Agent instructions](AGENTS.md) |

## License

Application-owned code is licensed under [MIT](LICENSE). FFmpeg and ffprobe are external tools with their own licenses. Portable builds include applicable third-party notices. MediaTrack Forge operates on existing files and does not download media from the internet.
