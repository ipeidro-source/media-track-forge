# Execution and validation contract

How a confirmed plan becomes a published file. Remux and extraction share the same staging, process, cancellation, publication and cleanup code. Cancellation and progress are in [their own section](external-tracks-extraction-and-cancellation.md#cancellation), and the extra proof for generated timestamps in the [recovery contract](avi-timestamp-recovery.md).

## API and confirmation

```python
from mediatrack_forge.application.execution import RemuxExecutionService
from mediatrack_forge.domain.execution import ExecutionRequest, ProcessConfiguration

request = ExecutionRequest(
    plan=reviewed_plan,
    reviewed_revision=reviewed_plan.revision,
    confirmed_revision=reviewed_plan.revision,  # Only after explicit confirmation.
    configuration=ProcessConfiguration(timeout_seconds=300, probe_timeout_seconds=30),
)
result = RemuxExecutionService().execute(request)
```

`confirmed_revision` is None by default and execution is then rejected. A matching revision represents the caller's explicit decision, not an authentication.

`ProcessConfiguration` accepts trusted `ffmpeg` and `ffprobe` paths; otherwise PATH is used. All limits must be finite and positive:

| Limit | Default | Applies to |
| --- | --- | --- |
| `timeout_seconds` | 300 | FFmpeg, including its pipes |
| `probe_timeout_seconds` | 30 | Each metadata probe |
| `packet_scan_timeout_seconds` | 300 | Each complete packet scan |

They are limits per process, not for the whole job. No option accepts free FFmpeg arguments. The service is synchronous, independent of the interface, and its inspector, process runner, validator and staging can be injected in tests.

## Regeneration before execution

The supplied plan is not trusted. Before staging, the service:

1. checks the confirmed, reviewed and calculated revisions;
2. inspects every source again and compares the complete result;
3. imports each external SRT again and compares its record and hashes;
4. rebuilds the plan and its timestamp policy from the original choices, keeping the acknowledgements of that revision;
5. requires the same revision, without errors or pending warnings;
6. checks that the destination folder exists and finds FFmpeg.

The arguments are generated again and the supplied ones are never executed; altered recovery flags reject the plan. The desktop also checks the FFmpeg capabilities that the operation needs before calling the service (`TOOL_CAPABILITY_MISSING`). Additional sources must be video sources or validated external subtitles. The whole check is repeated after validation, just before publication.

Media identity is path, size, modification time and complete inspection. It does not detect an edit that keeps all of them. External subtitles are also bound by content hash.

## Staging and publication

- An exclusive folder `.mediatrack-<random>` is created next to the destination, with mode 0700 on Linux and an ACL for the owner and SYSTEM on Windows. If that is not possible, execution fails without a weaker alternative. Destination folders are never created.
- The output file is reserved inside it, and FFmpeg only receives that path. The identity of the folder and file is checked around each step; links and replacements are rejected.
- After validation the file is flushed to disk and published with an exclusive hard link. An existing name makes publication fail: nothing is replaced, renamed or copied.
- Cleanup removes only owned entries. It never deletes the final file or unknown content.

The destination needs a local volume with hard links and persistent permissions; NTFS is the tested one on Windows. Otherwise the result is `PUBLICATION_UNSUPPORTED`. The final file keeps private permissions. Publication is atomic for other processes, but not guaranteed against a power failure. An administrator or the same user can still replace folders on purpose.

## Processes

FFmpeg and ffprobe run with argument arrays, without a shell, a console window or stdin. Each FFmpeg channel keeps at most 64 KiB; more output stops the process. Raw output is never returned, printed or stored.

On Windows, processes belong to a Job Object that is closed with its children; on Linux, to their own process group. Cleanup and publication require proof that they stopped, with a bounded wait of up to five seconds per step. This contains trusted tools and their normal children, not a malicious program that escapes before it is assigned. File system calls and other blocking system work have no strict time limit.

## FFmpeg failure diagnostics

`FFMPEG_FAILED` is returned when FFmpeg ends with an error. An optional `FFmpegDiagnostic` adds stage, category, exit code, known version, reported stream number, a short excerpt and whether it was truncated.

| Evidence, highest priority first | Categories |
| --- | --- |
| Specific filesystem errors | `NO_SPACE_LEFT`, `PERMISSION_DENIED` |
| Unknown timestamp on write, invalid DTS order or unsupported format | `MISSING_TIMESTAMPS`, `NON_MONOTONIC_TIMESTAMPS`, `UNSUPPORTED_CODEC`, `UNSUPPORTED_CONTAINER` |
| Invalid input or header | `INVALID_MEDIA_DATA` |
| Read or write failure | `INPUT_READ_ERROR`, `OUTPUT_WRITE_ERROR` |
| Timestamp messages without a stronger error | `MISSING_TIMESTAMPS`, `NON_MONOTONIC_TIMESTAMPS` |

- Warnings, malformed lines and unknown text are ignored. Conflicting categories with the same priority, or no evidence, give `UNKNOWN_FFMPEG_ERROR`.
- The excerpt is built from fixed templates, never from FFmpeg text, with at most 12 lines and 4096 bytes. Repeated lines are grouped with a count.
- It never contains paths, commands, metadata or subtitle text. The reported stream number does not identify a source track.
- Large Windows exit codes are shown in both forms, such as `-22 (Windows: 4294967274)`.
- A category is a likely cause based on English messages. It never authorizes recovery or changes a plan.

## Output validation

The staged file is probed again and compared with the plan. `ValidationReport` contains the expected streams, the observed inspection and a list of checks with status passed, warning or error. These problems block publication:

- empty or unreadable file, or wrong container;
- different number, kind, codec or order of streams;
- different dimensions, channels or sample rate;
- wrong promised language, title, tags, attachment data, Default or Forced;
- wrong number, title or time of chapters;
- a known source duration that cannot be compared, or a difference beyond the tolerance;
- different text, count or timing in external subtitles.

Only uncertainties already acknowledged in the plan, such as MP4 metadata or an explicit `und` in MKV, become warnings. Validation compares technical evidence; it does not decode the whole file, and it cannot distinguish two streams with identical properties. Explicit mappings cover that case.

### Duration tolerance

The tolerance is calculated for each operation: two ticks of the largest available time base plus one frame or packet, that is one video frame, 1024 AAC samples or 1152 MP3 samples. There is no fixed allowance.

- Selected audio and video are compared one by one, and their maximum with the container.
- If the source duration is unknown, the result is a warning (`DURATION_UNVERIFIED` or `DURATION_ESTIMATE_UNCERTAIN`).
- If it is known, a missing output duration (`DURATION_UNVERIFIABLE`) or a tolerance that cannot be calculated (`DURATION_TOLERANCE_UNAVAILABLE`) is an error, even if the values look equal.
- The end of an external cue can extend the expected container duration.
- Extraction has its own [packet check](external-tracks-extraction-and-cancellation.md#validation) for formats without duration.

## Result

`ExecutionResult` contains the state, its history, diagnostics, the validation report, `destination` and `published`, and `cleanup_complete`. The normal history is:

```text
planned -> running -> validating -> publishing -> completed
```

A failure ends in `failed`, `timed_out` or `cancelled`. `completed` requires validation, publication and cleanup. If cleanup fails after publication, the state is `failed` with `published=true`: the valid file is kept. If a process may still be running, staging is kept and reported with `CLEANUP_UNSAFE`.

Stable codes, each with a bounded English message:

```text
UNCONFIRMED_PLAN INVALID_PLAN CHANGED_INPUT INVALID_TIMEOUT EXTERNAL_IMPORT_DEFERRED
INVALID_DESTINATION MISSING_EXECUTABLE TOOL_CAPABILITY_MISSING PROCESS_LAUNCH_FAILED
PROCESS_CONTAINMENT_FAILED PROCESS_TIMEOUT PROCESS_TERMINATION_FAILED
PROCESS_OUTPUT_LIMIT PROCESS_CANCELLED FFMPEG_FAILED PROCESS_FAILED
OUTPUT_VALIDATION_FAILED DESTINATION_COLLISION PUBLICATION_UNSUPPORTED
PUBLICATION_FAILED STAGING_FAILED STAGING_OWNERSHIP_LOST TEMPORARY_CLEANUP_FAILED
CLEANUP_UNSAFE PROGRESS_LISTENER_FAILED EXECUTION_FAILED
```

The [subtitle import codes](codec-and-srt-compatibility.md#import-codes) can appear too. To recover a retained `.mediatrack-*` folder, first check that no process is using it, and delete only what you recognize.

## Network sources

Regular files on trusted Windows mapped drives and UNC paths are accepted as read-only sources. The canonical path is reviewed, inspected again and passed to FFmpeg, so remapping a drive letter does not redirect a confirmed operation. A source that changes or disappears prevents publication.

Destinations on UNC paths, remote drives or volumes of unknown type are rejected in planning, staging and publication. System reads from a share can last longer than the process limits, and cached or coarse timestamps can hide a change.

References: [hard links](https://docs.python.org/3/library/os.html#os.link), [CreateHardLinkW](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-createhardlinkw) and [Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects).
