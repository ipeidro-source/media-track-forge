# external-subtitles Specification

## Purpose
Import SRT files as additional subtitle tracks of a remux with an explicit and verified character encoding.

## Requirements

### Requirement: Validated import
The system SHALL import an external `.srt` file only if its structure is valid and ffprobe finds exactly one SubRip stream.

#### Scenario: Invalid cue
- **WHEN** a cue has an invalid time, no text or control characters
- **THEN** the import is rejected and the message states the cue number when it is known.

#### Scenario: Limits
- **WHEN** the file, its decoded text or its normalized text exceeds 8 MiB, or it has more than 100,000 cues
- **THEN** the import is rejected.

#### Scenario: Several files
- **WHEN** several valid SRT files are added
- **THEN** each one becomes an independent subtitle track, and a file that is already present is skipped.

### Requirement: Explicit encoding
The system SHALL accept UTF-8 and UTF-16 with a byte order mark automatically, and SHALL ask for Windows-1252 or ISO-8859-1 instead of guessing.

#### Scenario: Ambiguous file
- **WHEN** a file without a byte order mark is not valid UTF-8
- **THEN** the user must choose an encoding and sees a bounded preview before importing.

#### Scenario: Malformed Unicode
- **WHEN** a file declares an encoding with a byte order mark but its content is not valid
- **THEN** the import is rejected without trying another encoding.

#### Scenario: Encoding and language
- **WHEN** the user chooses an encoding
- **THEN** the language of the track does not change.

### Requirement: Original preserved
The system SHALL read the original file without changing it and SHALL normalize text to UTF-8 only inside private staging.

#### Scenario: Changed subtitle
- **WHEN** the content of the file changes after the import, even with the same size and date
- **THEN** execution fails and the file must be imported again.

#### Scenario: Removed track
- **WHEN** the user removes an imported track
- **THEN** the file stays on disk.

### Requirement: Subtitle timing
The system SHALL verify in the output the number, order, text and times of every imported cue against the copied video, within 2 ms.

#### Scenario: Common shift
- **WHEN** the container moves all streams by the same amount
- **THEN** the shift measured on the video is applied to the comparison.

#### Scenario: Subtitle drift
- **WHEN** cues do not match after that shift
- **THEN** nothing is published.
