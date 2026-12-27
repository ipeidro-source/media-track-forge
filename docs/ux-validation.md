# UX validation record

Manual checks by the owner on real Windows. Automated tests, simulated network paths and Windows Server do not count as evidence here. The state of the pending work is in [#49](https://github.com/ipeidro-source/media-track-forge/issues/49).

## Accepted

| Area | Version | Result | Limit of the evidence |
| --- | --- | --- | --- |
| AVI recovery (UX-06) | Before v0.1.1 | Three independent real AVI files recovered. Playback, seeking, both AC3 tracks, external subtitles and synchronization around an empty slot were checked in the first two; the third only detection and recovery | Does not extend to other codecs or timing profiles |
| Icon, header and normal use of the standalone executable | Before v0.1.1 | Correct | Windows version and scaling not recorded |
| Published v0.1.1 | v0.1.1 | Correct identity, normal operation, and FFmpeg found when started from Explorer, also from a network location | FFmpeg not found when started from the browser |
| SRT extraction from an MKV on a UNC share | Development | 1006 packets and cues validated and published | One file; not a test of disconnections or permissions |
| Metadata, MP4 to MKV remux and MP3 extraction | Development | Correct tracks and flags | Media, Review and Execution were considered broadly acceptable |
| Interpretation of other SRT encodings | Before v0.1.1 | Correct | |

## Scenarios

| ID | Scenario | State |
| --- | --- | --- |
| UX-01 | First impression and discoverability | Pending |
| UX-02 | MKV inspection and track information | Pending |
| UX-03 | Including and removing audio | Pending |
| UX-04 | Language, metadata and order | Pending |
| UX-05 | External SRT | Pending |
| UX-06 | AVI to MKV | Accepted |
| UX-07 | Extraction | Pending |
| UX-08 | Errors and recovery | Pending |
| UX-09 | Progress and cancellation | Pending |
| UX-10 | Navigation, resizing and ergonomics | Pending |

For each one, record version, Windows version, scaling, sample used, steps, expected and actual result. Turn every finding into an Issue with priority. Do not share private paths or media names.

## Windows checklist

On Windows 10 and Windows 11, with a standard account and the published files or CI artifacts, after checking their SHA-256:

1. Extract the ZIP into a new path with spaces and Unicode, and start it from another folder. Repeat with the standalone EXE. Check startup, notices, close, and that the EXE removes its temporary files.
2. Without FFmpeg, check the guidance and that editing is blocked. Install it, restart and check that it is found.
3. With small synthetic media: inspect, edit metadata, reorder, import two SRT files and remove one, review and execute. Check the original, the expected tracks and that staging is removed.
4. Extract one track. Check cancellation, close during work and an existing destination.
5. Check 100%, 125%, 150% and 200% scaling, several monitors, light and dark theme, and the whole flow with the keyboard and a screen reader.
6. Check the icon in Explorer, title bar, Alt+Tab and taskbar, and the header in the five steps against `PROVENANCE.json`.
7. Cause an FFmpeg failure and compare the technical details with the pasted report.
8. Record the SmartScreen or antivirus messages without disabling protection.

## Network shares

Only with a share provided by the owner that contains small synthetic files, in the same Windows session as the application. Do not create shares, drives or credentials for this.

```powershell
Get-SmbConnection | Select-Object ServerName, ShareName, Dialect
uv run --locked python scripts/check_network_sources.py `
  --unc-media "\\server\fixtures\tiny-h264-aac.mp4" `
  --mapped-media "Z:\fixtures\tiny-h264-aac.mp4" `
  --unc-srt "\\server\fixtures\captions.srt" `
  --local-directory "C:\MediaTrackEvidence"
```

The script inspects, imports, remuxes and extracts to a new local folder, compares hashes and returns an error if something fails. Each input is limited to 16 MiB. Nothing is written to the share. In the application, also change or disconnect a source after Review, and choose a network destination: both must be rejected without publishing.
