# Usage

How to use the Windows application. This guide also comes with each download as `USAGE.md`, so its links go to the [repository](https://github.com/ipeidro-source/media-track-forge).

## Start the application

| Download | How to run it |
| --- | --- |
| Portable ZIP | Extract the complete folder to a local disk and run `MediaTrackForge.exe`. Always move the folder as a whole |
| Standalone `MediaTrackForge.exe` | Run it directly and keep the notices next to it. It extracts itself to a temporary folder, so let it close normally |

Python and administrator rights are not needed. The executable is unsigned and Windows can show a warning: check that it comes from [GitHub Releases](https://github.com/ipeidro-source/media-track-forge/releases) and that its SHA-256 matches `SHA256SUMS.txt`.

FFmpeg and ffprobe are not included and must be on PATH. The application checks them at startup, without internet, and never installs anything. One way to install them, after reviewing the package yourself, is:

```powershell
winget install --id Gyan.FFmpeg --exact
```

Restart the application after installing them.

## Remux a file

Remuxing copies the chosen tracks to a new file without encoding audio or video again. The wizard has five steps:

1. **Media:** click **Open Media** and choose the file. It can be on a local disk or on a trusted Windows share.
2. **Metadata:** change the language, title and flags of the tracks, if needed.
3. **Operation:** choose **Remux**, the tracks, the format (`mkv` or `mp4`) and the output file.
4. **Review:** read the changes and warnings, and click **Execute operation** or **Accept warnings & execute**.
5. **Execution:** wait for the result. The new file appears only when it has been checked.

The original is never modified and an existing file is never overwritten.

## Choose and edit tracks

| To | Do this |
| --- | --- |
| Remove or recover a track | **Operation > Include / exclude**. All of them start included |
| Change the order | **Move up** and **Move down**, within the same kind of track |
| Change the language | **Metadata > Select language...**, by name or code |
| Change the title | Write it and click **Apply** |
| Choose the track that plays by default | **Set as default**. It clears the flag on the other tracks of that kind |
| Mark a forced track | **Forced**. Yes clears the flag on the others |
| Undo | **Reset track**, or **Reset all metadata changes** for everything |

If the original has several default tracks of the same kind, choose one before continuing: the application does not decide for you.

**Preserve primary chapters** keeps the chapters of the original.

## Add subtitles

In **Operation**, **Add SRT files** adds one or more SRT files. **Edit imported metadata** sets their language and flags, and **Remove imported SRT** takes them out without deleting the file.

UTF-8 is detected, and also UTF-16 when the file declares it. For older files the application shows a preview and asks you to choose Windows-1252 or ISO-8859-1: pick the one that shows accents correctly. **Subtitle encoding** changes the choice later. The encoding does not set the language of the track.

The application does not synchronize subtitles.

## Choose the format

| | MKV | MP4 |
| --- | --- | --- |
| Video | H.264, HEVC, MPEG4, VP9, AV1, VP8, MPEG2 | H.264, HEVC |
| Audio | AAC, MP3, Opus, AC3, E-AC3, DTS, FLAC, ALAC, Vorbis, TrueHD, some PCM | AAC, MP3 |
| Text subtitles | Kept as SRT | Converted to the MP4 format; they can lose styles |

If a track does not fit, Review says so and blocks the operation. Choose MKV or exclude that track.

## Extract a track

In **Operation**, choose **Extract** and select one row. Only these cases are supported:

| Original | Track | Result |
| --- | --- | --- |
| MP4 | H.264, HEVC, AAC LC or text subtitles | `.h264`, `.h265`, `.aac` or `.srt` |
| MKV | MP3 or SRT | `.mp3` or `.srt` |
| AVI | MP3 | `.mp3` |

The new file has no chapters, title or language.

## AVI files with missing timestamps

Some XviD AVI files do not say when each image is shown, and FFmpeg cannot write them to MKV. Review checks a sample of the video. If it can be recovered, **Generate missing timestamps** appears for you to decide, and the complete result is checked before it is saved. If it cannot, the operation can fail, but the original is not touched.

## Cancel and close

**Cancel operation** stops FFmpeg, removes the temporary work and creates no output. If the output was already being published, it can finish.

**Start over** begins with another file and keeps the ones already created. The application does not close while work or cleanup is pending.

## Common problems

| Problem | What to do |
| --- | --- |
| "Media tools unavailable" | Install FFmpeg and ffprobe, check that they are on PATH and restart. If you opened the application from the web browser, open it from Windows Explorer |
| "Unable to open media" | The file is damaged, is not a supported file or cannot be read |
| "Cannot execute" in Review | Read the errors: usually a codec that does not fit the format, two default tracks, or an output file that already exists |
| The output file is rejected | Use a new name, or **Suggest a new filename**, on a local disk. Network folders are valid for the original, not for the output |
| The operation fails with subtitles | It can happen if they end after the video. See [the known limitation](https://github.com/ipeidro-source/media-track-forge/issues/25) |
| Another FFmpeg failure | **Show technical result details** explains it, and **Copy diagnostics** copies a report without names or paths, to attach to an [Issue](https://github.com/ipeidro-source/media-track-forge/issues) |

If the application says that cleanup is not verified, keep the recovery information that it shows until you have checked the output folder.

## Privacy, licenses and removal

The application does not use the internet and has no telemetry. To remove it, close it and delete its files.

`LICENSE.txt` is the license of the application, `THIRD_PARTY_NOTICES.txt` has the notices of the included components and `THIRD_PARTY_COMPONENTS.json` lists them. **Licenses and notices**, in the menu, shows the first two. FFmpeg has its own license, which depends on the build that you install.

The header shows the version and a short revision. They help to report a problem, but only the checksums prove that a download is the original one.
