# track-extraction Specification

## Purpose
Extract one internal track of a media file to its own elementary file without transcoding audio or video.

## Requirements

### Requirement: Extraction matrix
The system SHALL extract exactly one selected stream and only in its tested combinations of source, codec and extension.

#### Scenario: MP4 source
- **WHEN** the source is MP4
- **THEN** H.264 can be extracted to `.h264`, HEVC to `.h265`, AAC LC to `.aac` and mov_text to `.srt`.

#### Scenario: MKV source
- **WHEN** the source is Matroska
- **THEN** MP3 can be extracted to `.mp3` and SubRip to `.srt`.

#### Scenario: AVI source
- **WHEN** the source is AVI
- **THEN** MP3 can be extracted to `.mp3`.

#### Scenario: Other combination
- **WHEN** the codec, source or extension is not in the matrix, or the source is a MOV file
- **THEN** extraction is blocked.

### Requirement: Disclosed losses
The system SHALL require acknowledgement that container metadata, chapters and flags are not part of the extracted file.

#### Scenario: Subtitle conversion
- **WHEN** mov_text is extracted to SRT
- **THEN** a warning about possible styling loss also requires acknowledgement.

### Requirement: Validated extraction
The system SHALL apply the same confirmation, staging, cancellation and publication rules as a remux, and SHALL verify the format, codec, technical properties and completeness of the result.

#### Scenario: Missing packets
- **WHEN** the number of packets of an extracted audio or video track differs from the source
- **THEN** nothing is published.

#### Scenario: Different subtitles
- **WHEN** the number, text or times of extracted cues do not match the source
- **THEN** nothing is published.
