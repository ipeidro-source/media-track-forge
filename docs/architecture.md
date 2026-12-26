# Architecture

Python 3.11+ desktop application. The core does not depend on the interface and also runs on Linux. FFmpeg and ffprobe are required external executables, used as subprocesses.

```text
ui               CustomTkinter window and wizard, controller, worker, CLI, JSON
 |
application      inspect, plan, review timestamps, import SRT, extract, execute
 |
domain           immutable sources, streams, plans, compatibility, results
 ^
infrastructure   ffprobe, FFmpeg processes, arguments, staging, validation, Windows
```

The domain imports nothing from the other layers. Application services define their boundaries in `application/execution_ports.py`, but some still create concrete infrastructure adapters by default ([#51](https://github.com/ipeidro-source/media-track-forge/issues/51)). Nothing outside `ui/` imports the interface.

## Flow

1. **Inspect.** ffprobe reads a source and the service returns an immutable snapshot with its identity.
2. **Edit.** The interface keeps the choices as immutable intent: streams, order, metadata, destination.
3. **Plan.** The planner applies the compatibility policy and produces a complete plan, with issues, revision and proposed arguments. For AVI to MKV, a bounded sample reviews the timestamps.
4. **Review and confirm.** The user acknowledges the warnings and confirms that exact revision.
5. **Execute.** The service inspects and plans again, and runs FFmpeg on a private file next to the destination.
6. **Validate.** The output is probed independently and compared with the plan.
7. **Publish.** An exclusive hard link gives the file its final name; then staging is removed.

## Modules

| Module | Responsibility |
| --- | --- |
| `domain/media.py` | Inspected sources, streams and chapters |
| `domain/planning.py`, `extraction.py` | Plans, references, metadata intent, issues, timestamp policy, extraction matrix |
| `domain/compatibility.py`, `metadata.py` | Codecs per container and tags that are preserved |
| `domain/execution.py`, `timing.py`, `subtitles.py`, `subtitle_import.py` | Requests, results and diagnostics; exact clocks; cues and import codes |
| `application/inspection.py`, `planning.py`, `extraction.py`, `external_subtitles.py` | Main services |
| `application/timestamp_review.py` | Qualifies the recovery of missing AVI timestamps |
| `application/execution.py`, `control.py` | Orchestration shared by remux and extraction; cancellation and progress |
| `infrastructure/ffprobe*.py`, `tool_checks.py` | Bounded probes, normalization, tool capabilities |
| `infrastructure/ffmpeg_*.py`, `windows_job.py`, `subprocess_options.py` | Arguments, managed process, progress, diagnostics, containment |
| `infrastructure/staging.py`, `planning_paths.py`, `windows_paths.py`, `windows_security.py` | Destination checks, private staging and publication |
| `infrastructure/*_validation.py`, `packet_probe.py`, `subtitle_*.py`, `avi_*.py`, `srt.py` | Output validation, clocks, AVI evidence and SRT |
| `ui/presentation_model.py`, `wizard.py`, `worker.py` | Controller, navigation and background work, without Tk |
| `ui/window.py` and dialogs | Presentation on the main thread |
| `ui/cli.py`, `*_json.py` | Read-only `inspect` command and public JSON |
| `build_identity.py`, `distribution_metadata.py` | Version and origin of the build |

## Main types

| Type | Meaning |
| --- | --- |
| `MediaSource` | Resolved path, size and modification time |
| `MediaAsset` | Inspection of a source: format, streams and chapters in their original order |
| `StreamReference` | Source plus original stream index. It never represents a row or an output position |
| `TrackSelection`, `MetadataIntent` | Inclusion, order and changes; null means to preserve |
| `ExternalTrack` | Validated external SRT with encoding and hashes |
| `OperationPlan`, `ExtractionPlan` | Complete operation with its revision |
| `TimestampPolicy` | Whether a source preserves or generates timestamps, and the evidence |
| `ExecutionRequest`, `ExecutionResult` | Confirmed revision and limits; state, diagnostics, validation and publication |
| `ProgressEvent` | Phase and progress |

They are frozen dataclasses with tuples. Raw ffprobe output does not leave infrastructure. There is no database, and nothing is stored between sessions.

## Rules

- Originals are only read. Existing destinations are never replaced.
- Every output stream has an explicit source, and every stream left out is visible in the plan.
- Audio and video are copied or blocked. Only text subtitles can be converted.
- Any change in the source, the choices or the diagnostics invalidates the review.
- Without independent evidence nothing is published.
- Subprocesses use argument arrays without a shell, limits on output and time, and only the `file` protocol.
- Error messages are controlled: no raw logs, paths or metadata.

## Trust limits

The tools, the folders and the network shares chosen by the user are trusted. The application is not a sandbox against malicious media, executables or an administrator. A source is identified by its path, size, time and inspection, not by a hash, except for external SRT.

## Contracts

| Contract | Subject |
| --- | --- |
| [Inspection](inspection-contract.md) | `inspect` command and JSON |
| [Operation plan](operation-plan-contract.md) | Fields, issues and revision |
| [Execution and validation](execution-and-validation-contract.md) | Staging, processes, validation and results |
| [Codecs and SRT](codec-and-srt-compatibility.md) | Compatibility matrix, encodings and subtitle timing |
| [External tracks and extraction](external-tracks-extraction-and-cancellation.md) | SRT import, extraction, cancellation and progress |
| [AVI timestamp recovery](avi-timestamp-recovery.md) | Qualification and proof |
| [Desktop interface](windows-desktop-ui.md) | Steps, threads and keyboard |
| [Windows distribution](windows-portable-distribution.md) | Build, verification and publication |

`openspec/specs/` describes the observable behaviour, and the [decisions](decisions/0001-0057-architecture-decisions.md) the reasons.
