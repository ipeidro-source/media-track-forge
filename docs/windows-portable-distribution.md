# Windows portable distribution contract

## Formats

| Format | Contents |
| --- | --- |
| `MediaTrackForge.exe` (onefile) | Standalone executable, with its notices next to it |
| `MediaTrackForge-<version>-Windows-x64-portable.zip` (onedir) | Complete folder; it must be kept together |

Both are x64, unsigned, run as a normal user and include Python. There is no installer. FFmpeg and ffprobe are external and never bundled.

## Local build

On native Windows x64, in the [development environment](development.md#environment):

```powershell
uv run --locked python scripts/build_windows.py --mode onedir
uv run --locked python scripts/check_windows_exe.py --executable dist/onedir/MediaTrackForge/MediaTrackForge.exe --mode onedir
uv run --locked python scripts/smoke_windows.py --executable dist/onedir/MediaTrackForge/MediaTrackForge.exe --mode onedir
uv run --locked python scripts/build_windows.py --mode onefile
uv run --locked python scripts/check_windows_exe.py --executable dist/onefile/MediaTrackForge.exe --mode onefile
uv run --locked python scripts/smoke_windows.py --executable dist/onefile/MediaTrackForge.exe --mode onefile
uv run --locked python scripts/package_release.py --require-clean
```

The final folder must be empty; the scripts do not delete old outputs. Without `--require-clean`, the provenance records that the source had changes. Builds are repeatable, but not identical byte by byte.

## Build identity

`build_identity.py` gives the same identity to the desktop and the build scripts: version, revision (HEAD), whether there are uncommitted changes, and a source fingerprint. Git calls are limited to two seconds.

The fingerprint is the first 12 digits of a SHA-256 over the paths and content of the Python files of the package, the icon, `pyproject.toml`, `uv.lock`, `.python-version` and the build, entry and license scripts. It includes untracked files that are not ignored, and line endings count. Tests, documentation and the folder location do not. It distinguishes local edits with the same revision; it does not authenticate a build, which is the purpose of the checksums.

Each build embeds the package `METADATA`, from which the application reads its version, and `mediatrack_forge/build-identity.json`, so the executable needs neither Git nor network. `PROVENANCE.json` contains the same values, the versions of Python, PyInstaller and uv, and the head commit of the Pull Request, because CI can build its merge commit. Missing or invalid data is shown as unknown in the interface and fails the verification.

## Verification

- `check_windows_exe.py` checks the PE, version, icon, embedded identity and notices, and looks for absolute source paths, private build data and text that looks like credentials. It complements the manual review, it does not replace it.
- `smoke_windows.py` moves the build to a new path with Unicode and spaces, removes Python from PATH and opens the real window. An internal harness, available only in the packaged executable, then performs two operations with synthetic media: H.264/AAC to video-only MP4, and an MPEG-4 AVI with two AC3 tracks and a UTF-16 SRT to MKV. It checks the outputs, original hashes, cleanup, and that no child process shows a console. Each run is limited to 120 seconds.
- `package_release.py` creates the ZIP, checks its names, manifest and hashes, and repeats the test with the extracted application.

The harness initializes the window before scheduling its close, because closing during the CustomTkinter startup causes a Tcl error.

## Tool check at startup

The application checks FFmpeg and ffprobe locally, with five seconds per probe: version, file access, and MKV and MP4 output. If something is missing it blocks editing and shows how to install it. Before an operation it also checks the muxer, subtitle codecs and filters it needs. It never installs, updates or uses the network, and does not compare versions with the latest one.

The guidance proposes `winget install --id Gyan.FFmpeg --exact` ([manifest](https://github.com/microsoft/winget-pkgs/tree/master/manifests/g/Gyan/FFmpeg)). Its license is separate from the application.

## Notices

`windows_licenses.py` creates the inventory from what PyInstaller actually included, so it cannot be copied from another application. It includes the notices of the packages, PyInstaller, Python and Tk, and the reviewed texts of [Tcl](https://github.com/tcltk/tcl/blob/core-8-6-15/license.terms), [Roboto](https://github.com/googlefonts/roboto-2/blob/main/LICENSE) and [OpenSSL](https://github.com/openssl/openssl/blob/openssl-3.5.10/LICENSE.txt). Review these when a runtime version changes. The notices, `LICENSE` and [the usage guide](usage.md), as `USAGE.md`, are included in both formats and next to them.

## Icon

[`img/icon-concept.svg`](../img/icon-concept.svg) is the only master. To check or regenerate the PNG and ICO, on Windows x64:

```powershell
uv run --no-project --with resvg-py==0.2.6 --with Pillow==11.3.0 python scripts/generate_icon.py --check
```

Without `--check` it writes both files. It renders at 2048 px and reduces each size separately: a 512 px PNG and an ICO from 16 to 256 px. The ICO is included in the package and in each executable. The process sets its AppUserModelID before creating the window, and the application still works if the icon fails.

## CI artifacts

CI uploads both formats for 14 days, each with `SHA256SUMS.txt` and `PROVENANCE.json`. The checksums cover the two formats, so checking all of them requires both downloads. They are review builds, not releases.

## Publication

The owner starts every pre-release by hand, with [Run workflow](development.md#releases) on `main`. A merge or a tag never publishes. The workflow:

1. checks that the run is on `main`, that the version entered is the one of the project and that neither its tag nor its release exists, and shows in the run summary the commit and the changes since the last release, so that the run can still be cancelled;
2. runs the complete CI on that commit;
3. takes the two exact artifacts of that CI and checks digests, checksums, ZIP contents, clean source, version and commit;
4. repeats the first checks and publishes a pre-release with all its files. GitHub creates the `v<version>` tag at that moment;
5. checks that the tag points to that commit.

Rules:

- The published binaries are the ones CI tested, without rebuilding. The original `PROVENANCE.json` is kept, the CI checksums are published as `CI-SHA256SUMS.txt`, and `RELEASE-PROVENANCE.json` records run, commit and artifacts.
- Only the last job can write, and there is one publication at a time. It never moves a tag or replaces a published release or its files: to repeat one, create a new version.
- Do not merge anything into `main` until it finishes. GitHub can refuse to create the tag if the commit is no longer the last one of `main` and it changes a workflow.
- The notes combine a standard text, which says that the files are not signed and that the manual acceptance is pending, with the notes that GitHub generates from the Pull Requests.

If it fails before publishing, there is no tag and no release: use **Re-run failed jobs** or start it again. A failed attempt can leave a draft in **Releases**, which can be deleted. If only the last check fails, the release is already published: compare its tag with the commit in the run summary.

There is no code signing. Promotion to stable needs the owner's decision and the [manual acceptance](ux-validation.md).
