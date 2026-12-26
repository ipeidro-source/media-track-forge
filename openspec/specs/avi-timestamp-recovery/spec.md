# avi-timestamp-recovery Specification

## Purpose
Detect missing video timestamps in AVI sources before a remux to MKV and rebuild them only with evidence and explicit approval.

## Requirements

### Requirement: Bounded inspection
The system SHALL sample the video timestamps of an AVI source with one selected MPEG-4 video when it plans an MKV output, without scanning the whole file.

#### Scenario: Clean sample
- **WHEN** the sample has no missing timestamps
- **THEN** timestamps are preserved, without claiming that the rest of the file is correct.

#### Scenario: Inconclusive sample
- **WHEN** the sample is incomplete or cannot be interpreted
- **THEN** timestamps are preserved and a warning requires acknowledgement.

#### Scenario: Other operations
- **WHEN** the source is not AVI or the output is not MKV
- **THEN** timestamps are preserved without sampling.

### Requirement: Explicit recovery
The system SHALL rebuild missing timestamps only for a source that meets the tested conditions and after the user accepts the change for that exact revision.

#### Scenario: Qualified defect
- **WHEN** the sample proves missing timestamps in a supported file
- **THEN** the review states that they will be rebuilt and requires acknowledgement and confirmation.

#### Scenario: Unsupported tracks
- **WHEN** timestamps are missing but the included tracks are outside the tested conditions
- **THEN** recovery is not offered and a warning states that the remux may fail.

### Requirement: Recovery after a failure
The system SHALL offer a new review after a remux fails because of missing timestamps and its cleanup is complete.

#### Scenario: New evidence
- **WHEN** a new inspection qualifies the source
- **THEN** the user can choose to generate the missing timestamps, which creates a new revision to confirm.

#### Scenario: No evidence
- **WHEN** the new inspection does not qualify the source
- **THEN** the operation stays blocked and its choices are kept.

#### Scenario: Failure after recovery
- **WHEN** an operation that already rebuilds timestamps fails
- **THEN** no further recovery is offered.

### Requirement: Verified recovery
The system SHALL verify the content and timing of the recovered tracks against the source before publication.

#### Scenario: Unexplained difference
- **WHEN** a packet is lost or its timing cannot be explained from the source
- **THEN** nothing is published.
