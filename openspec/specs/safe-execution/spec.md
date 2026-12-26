# safe-execution Specification

## Purpose
Execute a confirmed plan so that sources stay intact and only a complete, independently validated file reaches the destination.

## Requirements

### Requirement: Confirmed revision
The system SHALL execute only the exact revision that the user reviewed and confirmed, after inspecting the sources again and rebuilding the plan.

#### Scenario: Missing confirmation
- **WHEN** the confirmed revision does not match the reviewed one
- **THEN** execution fails before FFmpeg starts.

#### Scenario: Changed source
- **WHEN** a source changed or is unavailable
- **THEN** execution fails, nothing is published and a new review is requested.

### Requirement: Private staging
The system SHALL write to a private staging folder beside the destination and SHALL never write to a source.

#### Scenario: Failed process
- **WHEN** FFmpeg fails or exceeds its time limit
- **THEN** nothing is published and the staged files are removed.

#### Scenario: Foreign files
- **WHEN** a staged file is not the one that the operation created
- **THEN** it is not deleted and the incomplete cleanup is reported.

### Requirement: Independent validation
The system SHALL inspect the staged output with ffprobe and compare it with the plan before publication.

#### Scenario: Valid output
- **WHEN** container, streams, codecs, technical properties, metadata, chapters and known durations match the plan
- **THEN** the output can be published.

#### Scenario: Mismatch
- **WHEN** a check finds an error, even if FFmpeg reported success
- **THEN** nothing is published and the failed checks are reported.

#### Scenario: Unknown source duration
- **WHEN** the source does not state a duration
- **THEN** the report warns that its integrity was not verified.

### Requirement: Exclusive publication
The system SHALL publish in one step that never overwrites an existing file.

#### Scenario: Destination created meanwhile
- **WHEN** another file appears at the destination during execution
- **THEN** it stays unchanged and the operation fails with a collision.

#### Scenario: Unsupported filesystem
- **WHEN** the destination filesystem does not support exclusive hard links
- **THEN** the operation fails without an unsafe alternative.

### Requirement: Cancellation and timeouts
The system SHALL stop the whole process tree when the user cancels or the time limit ends.

#### Scenario: Cancelled
- **WHEN** the user cancels before publication
- **THEN** processing stops, nothing is published, staging is removed and the state is cancelled.

#### Scenario: Too late
- **WHEN** cancellation arrives after publication
- **THEN** the published file is kept and the operation is reported as completed.

#### Scenario: Unverified termination
- **WHEN** the end of the process cannot be verified
- **THEN** staging is kept and the user is told that manual recovery is needed.

### Requirement: Progress
The system SHALL report the current phase, and a percentage only when the expected duration is known.

#### Scenario: Unknown duration
- **WHEN** the duration is not available
- **THEN** activity is reported without a percentage.

#### Scenario: Completion
- **WHEN** the operation is still running
- **THEN** the percentage stays below 100.

### Requirement: Controlled diagnostics
The system SHALL report failures with stable codes and safe messages, without raw FFmpeg output, paths, metadata or commands from the process log.

#### Scenario: Known cause
- **WHEN** FFmpeg fails with a recognized message
- **THEN** its category, exit code, tool version and a bounded sanitized excerpt are available.

#### Scenario: Unknown cause
- **WHEN** the output is not recognized
- **THEN** the cause is reported as unknown without showing the original text.
