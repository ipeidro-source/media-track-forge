# Windows portable distribution and CI contract

Status: packaging PR #22 is merged at `c4910f3`, after merged PR-08 and the
backlog policy from PR #21. This is a review-build pipeline, not Release authorization.
The codec/SRT branch extends packaged regression coverage below. Final-head hosted
evidence belongs in its PR. The intermittent local frozen TclError investigation is
tracked in [Issue #23](https://github.com/ipeidro-source/media-track-forge/issues/23);
the cause is a shutdown timer racing CTk native titlebar initialization. Initialize
the real window before arming shutdown; a delayed-mainloop native regression covers
the correction. Consumer Windows qualification remains separate.

## Distribution and local verification

Use native Windows x64 Python 3.12. Install `requirements-build.txt` in a separate
virtual environment; do not build from the development environment. The version
comes only from `src/mediatrack_forge/__init__.py`. PE identity uses a neutral
contributor publisher, GUI subsystem, x64, ordinary-user manifest and no icon.
No suitable approved icon exists. FFmpeg and ffprobe are external, never bundled.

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
construction repeatable; bit-for-bit reproducible PE binaries are not claimed.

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

## Reference review and future Release gate

Reviewed YouTube Smart Downloader at main `3707b95cb9992ae4c334a853807df349b6deb3aa`:
CI/release workflows, build/check/smoke/package/check-release/policy scripts,
metadata, tests, privacy, license inventory and dependency manifests. Reused the
engineering approach of shared construction, PE verification, actual frozen smoke,
notices, hashes and conservative aggregate CI. Adapted it to two formats, real
MediaTrack Forge operations, actual extracted ZIP verification and existing required
contexts. Downloader-specific OpenSpec, tool installation/updaters, icons, dependencies,
flat onefile ZIP and automatic tag publication were intentionally not adopted.

No release workflow is enabled. A future separately authorized workflow must:

1. Use an owner-approved protected environment and explicit version/tag input;
   validate a `v<version>` tag, canonical version and exact reviewed commit integrated
   into main before any publication.
2. Invoke this complete reusable CI for that exact commit with full validation;
   require its aggregate, real media/GUI/distribution checks and both artifact IDs.
3. Download those exact artifacts without rebuilding, verify provenance/commit,
   inventory, privacy and every checksum; reject expired/missing/mismatched artifacts.
4. Require owner acceptance of Windows 10/11 startup, unsigned-binary/SmartScreen
   behavior, layout/DPI/keyboard, cancellation and tool guidance; retain limitations.
5. Grant `contents: write` only to an approved publication job, serialize publication
   with cancellation disabled, and create no tag/Release from an ordinary main merge.
6. Publish only tested EXE, portable ZIP, notices, hashes and sanitized release notes;
   record artifact lineage, signature status and immutable CI evidence.

Signing is not implemented. Automated hosted Server 2025 testing is not consumer
Windows certification. Manual layout/DPI/keyboard and Windows 10/11 acceptance remain
outstanding. Real SMB fault/recovery testing remains separate; synthetic tests do not
verify SMB. Network destinations remain blocked. No installer, transcoding, GPU,
batch processing, automatic updates, tag or Release is introduced.

Existing follow-up work remains in GitHub Issues: [COMP-01 #17](https://github.com/ipeidro-source/media-track-forge/issues/17),
[COMP-02 #18](https://github.com/ipeidro-source/media-track-forge/issues/18),
[SUB-01 #19](https://github.com/ipeidro-source/media-track-forge/issues/19) and
[SUB-02 #20](https://github.com/ipeidro-source/media-track-forge/issues/20).
This packaging PR neither implements nor duplicates that backlog.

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

None of these consumer Windows manual checks is claimed as performed by this PR.

## Codec/encoding packaged regression extension

The pipeline now retains the original video-only MP4 operation and also executes a
synthetic MPEG4 AVI with two AC3 tracks and BOM-declared UTF-16 SRT into MKV. Each
format and the actual extracted ZIP perform both operations (six final packaged
operations), with independent output checks, original hashes and staging cleanup.
No fixture encoder is used by product operations. Application version remains 0.1.0;
external encoding changes are remux contract v3, separately documented in document 20.


Non-interactive Windows children use shared CREATE_NO_WINDOW configuration, including
tool checks and fixture/build/test utilities. Existing flags, process trees, capture,
cancellation and timeouts remain unchanged. The real frozen harness observes actual
spawn flags and child counts without replacing execution, then verifies them in its
report. It withdraws the initialized internal window to reduce test visibility; native
focus/keyboard scenarios remain visible. The normal packaged GUI remains visible and
uses the same quiet FFmpeg/ffprobe launch path. ADR-049 records the decision.
