# windows-distribution Specification

## Purpose
Deliver the application for Windows x64 as a portable ZIP and as a standalone executable with verifiable contents.

## Requirements

### Requirement: Two formats
The system SHALL be distributed as `MediaTrackForge.exe` and as a versioned portable ZIP, both usable without Python or administrator rights.

#### Scenario: Portable ZIP
- **WHEN** the ZIP is extracted to a local folder with spaces or Unicode characters
- **THEN** the application starts and works from there.

#### Scenario: Media tools
- **WHEN** either format runs on a computer without FFmpeg
- **THEN** the application explains that FFmpeg and ffprobe must be installed separately, because they are not included.

### Requirement: Verifiable contents
The system SHALL include SHA-256 checksums, provenance, license, third-party notices and usage instructions with each release.

#### Scenario: Checksums
- **WHEN** a user compares a downloaded file with the published checksums
- **THEN** the values match the files that CI tested.

#### Scenario: Privacy
- **WHEN** the distribution is built
- **THEN** it is rejected if it contains private build paths or values that look like credentials.

### Requirement: Tested artifacts
The system SHALL publish only the files that passed the complete CI for the tagged commit, without rebuilding them.

#### Scenario: Version mismatch
- **WHEN** the tag, the version or the commit of the artifacts do not match
- **THEN** nothing is published.

#### Scenario: Existing asset
- **WHEN** a release already contains a different file with the same name
- **THEN** it is not replaced and the publication fails.

### Requirement: Unsigned pre-release
The system SHALL state that the executables are not signed and publish them as pre-releases until the owner decides otherwise.

#### Scenario: Release text
- **WHEN** a release is published
- **THEN** its text states that the files are unsigned and lists the pending manual acceptance.
