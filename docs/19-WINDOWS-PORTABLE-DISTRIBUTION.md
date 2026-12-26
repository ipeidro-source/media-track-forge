# Windows portable distribution and CI contract

**2026-12-20 · [v0.1.1 pre-release preparation](releases/v0.1.1.md).**
[PR #33](https://github.com/ipeidro-source/media-track-forge/pull/33) merged
the anvil icon and offline build identification for the desktop, onefile and
onedir. The published v0.1.0 assets stay unchanged.

The v0.1.1 Windows x64 outputs are `MediaTrackForge.exe` with its companions
and `MediaTrackForge-0.1.1-Windows-x64-portable.zip`. Both executables are
unsigned and require external FFmpeg and ffprobe on PATH. The PR workflow
produces review artifacts. Publication requires separate owner authorization
under ADR-050. The Release workflow retains its built-in summary and provenance
links. The detailed notes above are maintained in the repository.

Status: packaging PR #22 is merged at `c4910f3`, after merged PR-08 and the
backlog policy from PR #21. PR #24 extends packaged regression coverage below; its final-head CI and the
integrated main build passed. Owner-controlled pre-release publication is described
below; consumer Windows qualification remains separate. The resolved frozen TclError is documented in [Issue #23](https://github.com/ipeidro-source/media-track-forge/issues/23);
the cause is a shutdown timer racing CTk native titlebar initialization. Initialize
the real window before arming shutdown; a delayed-mainloop native regression covers
the correction. Consumer Windows qualification remains separate.

## Distribution and local verification

Use native Windows x64 Python 3.12. Install `requirements-build.txt` in a separate
virtual environment; do not build from the development environment. The version
comes only from `src/mediatrack_forge/__init__.py`. PE identity uses a neutral
contributor publisher, GUI subsystem, x64, ordinary-user manifest and the approved
anvil icon. FFmpeg and ffprobe are external, never bundled.

```powershell
python -m venv .tools/packaging-venv
.tools/packaging-venv/Scripts/python.exe -m pip install -r requirements-build.txt
.tools/packaging-venv/Scripts/python.exe -m pip check
.tools/packaging-venv/Scripts/python.exe scripts/build_windows.py --mode onedir
.tools/packaging-venv/Scripts/python.exe scripts/check_windows_exe.py --executable dist/onedir/MediaTrackForge/MediaTrackForge.exe --mode onedir
.tools/packaging-venv/Scripts/python.exe scripts/smoke_windows.py --executable dist/onedir/MediaTrackForge/MediaTrackForge.exe --mode onedir
.tools/packaging-venv/Scripts/python.exe scripts/build_windows.py --mode onefile
.tools/packaging-venv/Scripts/python.exe scripts/check_windows_exe.py --executable dist/onefile/MediaTrackForge.exe --mode onefile
.tools/packaging-venv/Scripts/python.exe scripts/smoke_windows.py --executable dist/onefile/MediaTrackForge.exe --mode onefile
.tools/packaging-venv/Scripts/python.exe scripts/package_release.py --require-clean
```

The final directory must be empty before packaging. Rebuilds are explicit; scripts
do not recursively delete arbitrary output directories. Omit `--require-clean`
only for local development; provenance then explicitly records dirty sources.
CI requires a clean checkout, records both tested checkout and original PR-head
commits, Python version, artifact hashes and validation results. A PR checkout may
be GitHub's synthetic merge commit. Pinned dependencies and a shared recipe make
construction repeatable. Bit-for-bit reproducible PE binaries are not claimed.

### Build identity and fingerprint

For [#34](https://github.com/ipeidro-source/media-track-forge/issues/34), the
desktop source checkout and packaging tools share the same resolver. Each Git
call has a two-second timeout. The revision is HEAD and the dirty flag includes
staged, unstaged and non-ignored untracked changes across the repository.
The development header shows the first eight hex digits. In a frozen build
the same value identifies the checkout used to build the executable.

The source fingerprint is the first 12 lowercase hex digits of SHA-256 over
sorted, unique Git path bytes. For each existing file append its repository
path, a NUL and the binary SHA-256 of its working bytes. Include tracked and
non-ignored untracked Python files under `src/mediatrack_forge`, the runtime
ICO, `pyproject.toml`, `requirements-build.txt` and the build, desktop entry
and license scripts (`build_windows.py`, `desktop_entry.py`, `windows_licenses.py`).
Skip deleted files. Limit the inventory to 256 KiB and source data to 16 MiB.
Line endings matter. Staging alone, tests, docs, timestamps, installed tools,
ignored output and the checkout location do not enter the digest. A documentation
edit alone can make a checkout dirty without changing this fingerprint.

Each recipe generates `mediatrack_forge/build-identity.json` in build output
with version, full source_commit, source_dirty and source_fingerprint. The
final PROVENANCE.json records these values and separately retains source_head_commit.
Verification compares the embedded bytes to the current source, then compares
the relocated desktop's identification with the expected packaged value for
startup and both operations. The isolated startup must spawn zero children.
Frozen startup reads only package data for identity. Missing, stale-version
or malformed metadata falls back to unknown in the UI and fails verification.
There is no Git or network lookup in the frozen resolver.

The frozen-only, environment-gated internal harness initializes the real window,
processes GUI events and shuts down normally within a bounded subprocess deadline.
Its operation mode uses the existing controller, inspection, planning, explicit
authorization, execution, independent validation and publication. Synthetic H.264/AAC
input is remuxed to video-only MP4; independent probing, source hashing and staging
checks confirm the result. It is not a public media-writing CLI.

Both distributions are relocated to fresh paths with Unicode and spaces, started
from an unrelated directory with Python removed from PATH. Onefile runs as its EXE
alone, including temporary extraction. ZIP validation checks paths, duplicate names,
manifest completeness and every file digest, then runs the actual extracted onedir
application. Each packaged process has a 120-second limit with existing Windows
process-tree containment. This is separate from source-tree GUI/integration tests.

## Offline tool compatibility

Normal GUI startup runs bounded, local version/protocol/capability probes on the
existing worker. Missing/incompatible tools block editing and produce one controlled
message with manual installation guidance. No package manager, network request or
update service runs. A five-second bound applies to each probe, not the entire
sequence. Versions are verified for identity, not compared against the latest release.
Startup requires file protocols and MKV/MP4 muxers. Before staging, operation preflight
checks the selected output muxer and any subtitle encoder/decoder or bitstream filter
actually required. Optional extraction/conversion capabilities are not startup blockers.
The normal source inspection CLI retains its ffprobe-only contract.

The manual `winget install --id Gyan.FFmpeg --exact` guidance was checked against the
[official winget manifest](https://github.com/microsoft/winget-pkgs/blob/master/manifests/g/Gyan/FFmpeg/8.1.2/Gyan.FFmpeg.locale.en-US.yaml).
Review its publisher and licensing before installing. Media-tool licenses belong to
their external distribution, separately from application MIT and bundled runtimes.

## Notices and publication privacy

The actual PyInstaller analysis determines imported third-party distributions,
module names and runtime resource names. Installed package notices are mandatory;
the PyInstaller bootloader/runtime notice is added explicitly. Python's full installed
license includes its bundled notices; installed Tk terms are retained. The Tcl,
Roboto and OpenSSL supplemental texts are reviewed upstream notices from
[Tcl 8.6.13](https://github.com/tcltk/tcl/blob/core-8-6-13/license.terms),
[Roboto](https://github.com/googlefonts/roboto-2/blob/main/LICENSE) and
[OpenSSL 3.0.13](https://github.com/openssl/openssl/blob/openssl-3.0.13/LICENSE.txt).
Re-review these sources when runtime versions/resources change. The inventory includes
actual Python/Tcl/Tk/OpenSSL versions and font/runtime filenames; do not copy an
unrelated application's dependency list. Full notices, inventory, MIT and usage ship
inside both formats and as companions; the frozen GUI exposes a read-only notices menu.

PE/resource inspection recursively examines frozen Python code filenames and archive
payloads, rejects absolute source filenames, current private build identifiers and
credential-shaped values. It compares embedded and companion notice bytes. These
checks complement manual outgoing-content review; they are not a universal secret
detector. Private PyInstaller logs/specs remain ignored locally and are never uploaded.
Only final verified artifacts, notices, provenance and checksums are uploadable.

## CI policy and owner migration

`scripts/ci_policy.py` has a small exact docs-only allowlist. Unknown paths, policy,
security, licenses, shipped usage, application/build code, manifests, tests and
workflows require full validation. Renames inspect both paths. Missing history,
invalid revisions, parse/detection failure, manual/reusable runs and tags select full
validation. Policy tests run before classification. No workflow-level path filters
can leave a required context absent.

The four existing test matrix jobs and Workflow validation remain present on every
run so existing protection contexts still work. Docs-only optimization skips real
media/native GUI steps and Windows distribution construction, while retaining lint,
types, units, YAML, source distributions and workflow checks. `CI result` always
aggregates detection, the complete matrix, workflow validation and packaging. Missing,
failed, cancelled or unauthorized skipped jobs fail it; full runs also require both
tested artifact IDs. The reusable `full-validation` input cannot weaken this policy.

No branch protection is changed here. After observing the aggregate on real runs,
the owner can add `CI result` as required, retain the five existing checks during
migration, test a documentation-only PR, then separately decide whether to remove
redundant required contexts. Packaging must never be treated as optional for code.

Actions were verified by tag, release notes and `action.yml`: checkout v7.0.1,
setup-python v7.1.0 and upload-artifact v7.0.2 use Node.js 24. Explicit supported
runner labels remain `windows-2025` and `ubuntu-24.04`; verify quarterly and before
Release against [runner support](https://github.com/actions/runner-images#available-images).
Actionlint 1.7.12 uses a verified official checksum. Dependabot remains weekly for
Actions and Python manifests. Review setup, test, packaging, upload and cleanup logs
on the final head for runtime/dependency/runner warnings, not just syntax results.

CI publishes two review artifacts with 14-day retention:
`MediaTrackForge-<version>-Windows-x64-onefile` and
`MediaTrackForge-<version>-Windows-x64-portable`. The latter contains the versioned
portable ZIP; the former contains the standalone EXE and companion notices. Both
include the final distribution-set checksum manifest and provenance; entries for
the other format require downloading that format too. Workflow outputs expose the
two artifact IDs. Download them from the successful run's Artifacts section.

## Owner-controlled release publication

The Release workflow uses the same CI as review builds, following the tag-driven
approach used by YouTube Smart Downloader. Creating a version tag or explicitly
selecting publish in a manual dispatch authorizes pre-release publication. A normal main merge does not publish.

No deployment environment, additional reviewer or repository variable is required.

### New version

Update the canonical version through a reviewed PR. After integration, create a
matching `v<version>` tag on the approved main commit. The tag starts the Release
workflow, which verifies the tag, version and ancestry, invokes the full reusable
CI and consumes its two exact artifact IDs. The publish job runs automatically after successful verification.
New releases are created as drafts, assets are verified and
only then is the pre-release published. No automatic stable promotion is authorized
while consumer Windows acceptance remains outstanding.

### Historical v0.1.0 recovery example

The owner created `v0.1.0` at `eb7632e1fa936917ba330a8528bc06e31709d336`.
It initially had no binary attachments. The full successful main CI run
[49152062999](https://github.com/ipeidro-source/media-track-forge/actions/runs/49152062999)
produced artifact IDs `16692925163` (onefile) and `16692776264` (portable).
Both expire after their original retention period.

For existing-tag recovery, a manual dispatch on main with `publish` unchecked
verifies without mutation. Attaching verified assets requires explicit owner
authorization with `publish` checked. No tag change or rebuild occurs.
The source run must be a successful full CI run on main for the exact
tagged commit; PR synthetic merge builds, expired/missing artifacts, mismatched
provenance and partial validation are rejected. If original artifacts expire,
stop and establish separately authorized exact-commit build evidence.

### Publication invariants

- Read-only verification checks the source workflow, jobs and exact artifact IDs;
  official download-artifact v8.0.2 uses Node 24 and fails on digest mismatch.
  See [action metadata](https://github.com/actions/download-artifact/blob/v8.0.2/action.yml)
  and [release notes](https://github.com/actions/download-artifact/releases/tag/v8.0.2).
- Retain both binaries byte-for-byte, all companion notices, original PROVENANCE.json
  and the original CI checksum manifest as CI-SHA256SUMS.txt. Verify the inner
  portable ZIP inventory, all original checksums, clean source/version and packaged
  validation evidence. Generate a flat SHA256SUMS.txt and RELEASE-PROVENANCE.json
  recording source run/commit, artifact IDs/digests and unsigned status.
- Only the publish job receives contents: write. All other jobs are
  read-only. Publication is serialized per tag with cancellation disabled.
- Never create or move a tag implicitly, replace an existing asset, or change an
  existing release's stability. Retry only with identical assets; mismatched,
  unexpected or failed remote assets block publication and require owner review.
  New releases remain draft until all remote asset sizes and SHA-256 digests match.
  Existing published pre-releases can be temporarily partial during attachment;
  retries add only verified missing assets. Preserve nonempty release notes.
- A release is created once and identified by the creation response. GitHub can list a
  new release or asset late, so the job waits up to 30 seconds for each before failing.
  A failed creation is never retried automatically. If the wait ends, run only the failed
  job again: it continues with the same draft.
- New releases add the notes that GitHub generates from the merged Pull Requests to the
  standard text.
- Existing owner-approved pre-release publication explicitly discloses unsigned
  binaries, pending manual consumer Windows acceptance and known limitations.
  Stable promotion requires a separate owner decision and acceptance.
- No media tools are installed or bundled by publication, no binary is rebuilt
  during recovery, and no downloaded binary is executed in the publish job.

Signing is not implemented. Automated hosted Server 2025 testing is not consumer
Windows certification. Manual layout/DPI/keyboard and Windows 10/11 acceptance remain
outstanding. Real SMB fault/recovery testing remains separate; synthetic tests do not
verify SMB. Network destinations remain blocked.

## Windows icon generation and verification

For [#30](https://github.com/ipeidro-source/media-track-forge/issues/30), keep
[the approved SVG](../img/icon-concept.svg) as the sole master. From the repository
root on Windows x64 with Python 3.12, use a separate rendering environment.

```powershell
python -m venv .tools/icon-venv
.tools/icon-venv/Scripts/python.exe -m pip install resvg-py==0.2.6 Pillow==11.3.0
.tools/icon-venv/Scripts/python.exe scripts/generate_icon.py --check
```

Omit `--check` to intentionally regenerate both derivatives. Rasterize at 2048 px
without system fonts and downsample each size independently with Lanczos. Keep
the 512 px RGBA PNG and the 32-bit ICO with transparency masks at 16, 20, 24,
32, 40, 48, 64, 96, 128 and 256 px. The artwork comes from the project. Neither
renderer ships with the application or adds a bundled third-party notice.

Wheel and sdist include `mediatrack_forge/app.ico`. PyInstaller embeds it in
each PE and also bundles it relative to the Python package for Tk, including
onefile extraction. Verification compares the runtime ICO, PE icon group,
dimensions and every referenced image byte against the checked-in ICO. The
relocated harness checks the AppUserModelID and both live Windows icon handles.

See [current status](00-CURRENT-STATUS.md) for merged work and
[GitHub Issues](https://github.com/ipeidro-source/media-track-forge/issues)
for remaining follow-ups.

## Outstanding owner Windows acceptance

On both Windows 10 and Windows 11, use a standard account and download the tested
CI artifacts. Verify SHA-256 values before running. Record OS, artifact hash and
sanitized results; do not attach private paths or personal media.

1. Extract the complete ZIP into a fresh Unicode/space path and run it from another
   working directory. Repeat with the separate onefile EXE; verify startup, notices
   access, clean close and onefile temporary extraction cleanup.
2. With media tools unavailable, verify the controlled guidance and blocked editing.
   After installing a trusted external build yourself, restart and verify offline
   compatibility checks succeed. Do not rely on an automatic installer or updater.
3. Use a tiny synthetic local media file to inspect, review and execute; verify the
   source hash, expected tracks, validation result and staging cleanup. Exercise
   cancellation and existing-output rejection without using valuable destinations.
4. Check 100%, 125%, 150% and 200% OS scaling, resize/multiple-monitor behavior,
   readable track tables and notices, keyboard navigation/focus, dialogs and close
   during work. Automated CustomTkinter scaling is separate from these OS checks.
5. Record unsigned-binary/antivirus/SmartScreen behavior without bypassing security
   policy. Report failures through the existing GitHub Issues backlog policy.
6. Compare the anvil in Explorer at small and large sizes, the title bar,
   Alt+Tab and taskbar for both formats and the extracted ZIP. Check grouping,
   sharpness, transparency and contrast in both themes at each scale. Compare
   the source window too. Use fresh paths to distinguish stale shell cache entries.
7. Check the header on all five pages at each scale. Compare version, checkout
   prefix, state and technical fingerprint with PROVENANCE.json. For a controlled
   FFmpeg failure, compare the expanded result and pasted report. Keep paths and
   personal content out of shared evidence.

The owner accepted the icon, visual integration, header and normal operation
of the [local standalone executable](18-UX-VALIDATION.md). This does not establish coverage of the full
checklist, other distribution formats, specific Windows versions or DPI settings.

## Codec/encoding packaged regression extension

The pipeline now retains the original video-only MP4 operation and also executes a
synthetic MPEG4 AVI with two AC3 tracks and BOM-declared UTF-16 SRT into MKV. Each
format and the actual extracted ZIP perform both operations (six final packaged
operations), with independent output checks, original hashes and staging cleanup.
No fixture encoder is used by product operations. The [SRT encoding rules](20-CODEC-AND-SRT-COMPATIBILITY.md)
introduced in remux v3 remain in [remux v4](14-OPERATION-PLAN-CONTRACT.md).


Non-interactive Windows children use shared CREATE_NO_WINDOW configuration, including
tool checks and fixture/build/test utilities. Existing flags, process trees, capture,
cancellation and timeouts remain unchanged. The real frozen harness observes actual
spawn flags and child counts without replacing execution, then verifies them in its
report. It withdraws the initialized internal window to reduce test visibility; native
focus/keyboard scenarios remain visible. The normal packaged GUI remains visible and
uses the same quiet FFmpeg/ffprobe launch path. ADR-049 records the decision.
