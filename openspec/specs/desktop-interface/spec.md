# desktop-interface Specification

## Purpose
Guide the user through inspection, editing, review and execution in one Windows desktop window.

## Requirements

### Requirement: Guided steps
The system SHALL present five steps in one window: Media, Metadata, Operation, Review and Execution.

#### Scenario: Navigation
- **WHEN** the user goes back to an earlier step before execution
- **THEN** valid choices are kept.

#### Scenario: Busy
- **WHEN** an operation is running
- **THEN** editing and navigation are disabled and the window stays responsive.

#### Scenario: Failed replacement
- **WHEN** a new media file cannot be opened
- **THEN** the error is shown and the current source and edits are kept.

### Requirement: Track editing
The system SHALL allow including, excluding and reordering tracks within their kind, and editing language, title, default and forced.

#### Scenario: Default track
- **WHEN** the user sets a track as default
- **THEN** the other tracks of the same kind stop being default.

#### Scenario: Reset
- **WHEN** the user resets the metadata of one track or of all tracks
- **THEN** the source values are restored without changing inclusion or order.

### Requirement: Operation choice
The system SHALL offer Remux and Extract as separate modes with only the options that apply to each one.

#### Scenario: Extraction target
- **WHEN** the user selects Extract
- **THEN** only the formats supported for the selected internal track are offered.

#### Scenario: Mode change
- **WHEN** the user switches between modes
- **THEN** track inclusion and order are kept.

### Requirement: Explicit authorization
The system SHALL start an operation only after an explicit action on the reviewed plan, which shows its sources, changes, destination, warnings and errors.

#### Scenario: Warnings
- **WHEN** the plan has pending warnings
- **THEN** the action is labelled as accepting the warnings and applies only to those shown.

#### Scenario: Plan changed
- **WHEN** the plan or its warnings change before execution starts
- **THEN** the operation does not start and a new review is required.

#### Scenario: Blocked plan
- **WHEN** the plan has errors
- **THEN** the operation cannot be started.

### Requirement: Result and diagnostics
The system SHALL show the state, publication, output path and cleanup of each operation.

#### Scenario: Copy diagnostics
- **WHEN** the user copies the diagnostics of an FFmpeg failure
- **THEN** the text contains the application identity and safe technical details, without file names, paths, metadata or commands.

#### Scenario: Start over
- **WHEN** a finished operation has complete cleanup
- **THEN** the user can clear the session, and sources and published files are kept.

### Requirement: Safe close
The system SHALL wait for a safe state before closing.

#### Scenario: Close during work
- **WHEN** the user closes the window while an operation runs
- **THEN** it asks whether to stay open or cancel and close once processing has stopped.

#### Scenario: Incomplete cleanup
- **WHEN** temporary cleanup could not be verified
- **THEN** the recovery information stays visible and new operations and automatic closing are blocked.

### Requirement: Local tool check
The system SHALL check at startup that FFmpeg and ffprobe are available and support files, MKV and MP4, without network access or automatic installation.

#### Scenario: Missing tools
- **WHEN** FFmpeg or ffprobe is missing or not suitable
- **THEN** editing is blocked and manual installation instructions are shown.

#### Scenario: Missing capability
- **WHEN** an operation needs an encoder, decoder, filter or format that the tools lack
- **THEN** it fails before processing starts.

### Requirement: Application identity
The system SHALL show its version, whether it is a development or packaged build, and the source revision when it is known.

#### Scenario: Unknown source
- **WHEN** the revision cannot be determined
- **THEN** the application works and shows that its source is unknown.
