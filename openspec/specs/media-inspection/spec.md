# media-inspection Specification

## Purpose
Inspect a media file read-only and return an immutable description of its container, streams and chapters.

## Requirements

### Requirement: Source validation
The system SHALL accept only readable regular files as sources, including files on mapped drives and UNC shares on Windows, and SHALL reject URLs, other protocol inputs and device paths.

#### Scenario: Network share
- **WHEN** a readable regular file on a mapped drive or UNC share is opened on Windows
- **THEN** it is inspected like a local file and identified by its resolved path.

#### Scenario: URL
- **WHEN** a URL or a device path is supplied
- **THEN** inspection is rejected before ffprobe starts.

#### Scenario: Unavailable file
- **WHEN** the file is missing, is not a regular file or cannot be read
- **THEN** a controlled error explains the cause.

### Requirement: Faithful snapshot
The system SHALL report container, streams and chapters with their original stream indices and order, and SHALL NOT infer values that ffprobe does not provide.

#### Scenario: Missing metadata
- **WHEN** a stream has no language, title, duration or flag
- **THEN** the value is reported as absent.

#### Scenario: Unknown stream
- **WHEN** the file contains attachments, data or unrecognized streams
- **THEN** they are listed with their original index and kind, or as unknown.

### Requirement: Stable source during inspection
The system SHALL identify a source by resolved path, size and modification time, and SHALL reject the inspection if that identity changes meanwhile.

#### Scenario: Changed file
- **WHEN** the size or modification time changes while ffprobe runs
- **THEN** the inspection fails and asks for a stable file.

### Requirement: Bounded probe
The system SHALL run ffprobe without a shell, limited to file access, with a wall-clock timeout and bounded output.

#### Scenario: Timeout
- **WHEN** ffprobe exceeds the configured time
- **THEN** it is stopped and a timeout error is reported.

#### Scenario: Excessive output
- **WHEN** ffprobe output exceeds the safety limit
- **THEN** it is stopped and no partial result is returned.

### Requirement: Command-line inspection
The system SHALL provide an `inspect` command that writes one JSON document with schema version 1 to standard output.

#### Scenario: Success
- **WHEN** a valid file is inspected
- **THEN** only the JSON document is written to standard output and the exit code is 0.

#### Scenario: Failure
- **WHEN** the inspection fails
- **THEN** a short message is written to standard error, no JSON is written and the exit code is 2 for invalid input, 3 for an unusable ffprobe, 4 for a failed probe or changed source, 5 for a timeout and 6 for an invalid or excessive response.
