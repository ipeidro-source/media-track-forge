# Project status

## Current baseline

Application version 0.1.2, distributed as a Windows x64 pre-release. Builds and their notes are in [GitHub Releases](https://github.com/ipeidro-source/media-track-forge/releases). There is no stable release: promotion is a separate owner decision that needs the manual acceptance on Windows ([record](ux-validation.md), [#49](https://github.com/ipeidro-source/media-track-forge/issues/49)).

This is the only document with live status. The others describe intent, contracts and procedures.

## Current product

Windows portable desktop application with a five-step wizard. It inspects media, remuxes to MKV or MP4 with audio and video copied, imports external SRT, edits track metadata and order, extracts single tracks, and recovers missing timestamps in some XviD AVI files. Each output is validated before publication and originals are never modified.

`openspec/specs/` holds the behavioural baseline, and [product requirements](product-requirements.md) the scope.

## Operational limitations

- Windows is the only supported desktop platform. Linux CI covers the core, not a supported distribution. The executables are unsigned.
- FFmpeg and ffprobe are external and must be on PATH. No minimum version is defined ([#50](https://github.com/ipeidro-source/media-track-forge/issues/50)). They were not found when the application was started directly from a web browser; starting it from Windows Explorer works. The inherited environment is the likely cause, not a confirmed one ([#40](https://github.com/ipeidro-source/media-track-forge/issues/40)).
- Audio and video are never transcoded. A codec that is not in the tested [compatibility matrix](codec-and-srt-compatibility.md) is blocked.
- Network shares are accepted as sources, never as destinations. One extraction from a real share is accepted; disconnections, permissions and recovery are not tested on real shares. Safe output to shares needs its own design ([#52](https://github.com/ipeidro-source/media-track-forge/issues/52)).
- Subtitles that end after the selected media ([#25](https://github.com/ipeidro-source/media-track-forge/issues/25)) and some mux clock offsets ([#26](https://github.com/ipeidro-source/media-track-forge/issues/26)) can make validation reject the output.
- AVI recovery is limited to the [qualified profiles](avi-timestamp-recovery.md). The initial sample can miss later defects.
- Validation is structural evidence, not a full decode or a guarantee of playback in every player.
- Accessibility depends on Tk: screen reader support is limited and not certified.

## Next step

The repository follows [engineering-standards](https://github.com/ipeidro-source/engineering-standards) v1.7.0 ([ADR-057](decisions/0001-0057-architecture-decisions.md)). The next release will be the first one that the owner starts with "Run workflow" ([0059](decisions/0059-start-releases-from-github.md)). No functional change is in progress: the owner chooses the next one from the Issues.

Pending work and debt are tracked in [GitHub Issues](https://github.com/ipeidro-source/media-track-forge/issues); this document is not a backlog.
