# remux-planning Specification

## Purpose
Turn an inspected source and explicit user choices into an immutable remux plan that states every change, loss and blocker before anything runs.

## Requirements

### Requirement: Explicit stream mapping
The system SHALL map every included stream explicitly by source and original index, ordered by kind (video, audio, subtitles, attachments) and by the requested order within each kind.

#### Scenario: Reordered audio
- **WHEN** the user changes the order of two audio tracks
- **THEN** the output keeps the requested order after the video tracks.

#### Scenario: Omitted stream
- **WHEN** a source stream is neither included nor explicitly excluded
- **THEN** the plan contains a warning that requires acknowledgement.

#### Scenario: No video
- **WHEN** no supported video stream is included
- **THEN** the plan is blocked.

### Requirement: Output containers and codecs
The system SHALL plan MKV and MP4 outputs only, copying video and audio without transcoding, and SHALL block combinations outside its tested compatibility matrix.

#### Scenario: MKV
- **WHEN** MKV is selected
- **THEN** it accepts H.264, HEVC, MPEG-4, VP9, AV1, VP8 and MPEG-2 video, and AAC, MP3, Opus, AC-3, E-AC-3, DTS, FLAC, ALAC, Vorbis, TrueHD and PCM s16le, s24le and f32le audio.

#### Scenario: MP4
- **WHEN** MP4 is selected
- **THEN** it accepts H.264 and HEVC video, and AAC and MP3 audio.

#### Scenario: Attachment
- **WHEN** an attachment is included
- **THEN** it is copied only to MKV and only if it is a plain text file with a name.

#### Scenario: Unsupported combination
- **WHEN** an included stream does not fit the selected container
- **THEN** the plan is blocked and suggests another container or excluding the stream.

### Requirement: Subtitle conversion
The system SHALL copy SubRip in MKV and mov_text in MP4, and SHALL convert between them when the container requires it.

#### Scenario: Format change
- **WHEN** SubRip goes to MP4 or mov_text goes to MKV
- **THEN** the stream is converted and a warning about possible formatting loss requires acknowledgement.

#### Scenario: Other subtitle codecs
- **WHEN** another subtitle codec is included
- **THEN** the plan is blocked.

### Requirement: Track metadata
The system SHALL preserve compatible language, title, default and forced values unless the user changes them, and SHALL disclose what cannot be preserved.

#### Scenario: Cleared value
- **WHEN** the user sets an empty title or language
- **THEN** the plan requests an empty value instead of keeping the source value.

#### Scenario: Unsupported tags
- **WHEN** a container or included stream has tags outside the supported set
- **THEN** the plan warns with their names.

#### Scenario: Conflicting flags
- **WHEN** more than one included track of the same kind is default, or more than one is forced
- **THEN** the plan is blocked until the conflict is resolved.

### Requirement: Chapters
The system SHALL preserve the chapters of the primary source in MKV on request.

#### Scenario: Chapters to MP4
- **WHEN** chapter preservation is requested for an MP4 output and the primary source has chapters
- **THEN** the plan is blocked until chapters are excluded or MKV is chosen.

#### Scenario: Excluded chapters
- **WHEN** source chapters are excluded
- **THEN** the plan contains a warning that requires acknowledgement.

### Requirement: Safe destination
The system SHALL accept only a new local file whose extension matches the container.

#### Scenario: Existing file
- **WHEN** the destination already exists
- **THEN** the plan is blocked and nothing is overwritten.

#### Scenario: Same as a source
- **WHEN** the destination is any of the sources
- **THEN** the plan is blocked.

#### Scenario: Network destination
- **WHEN** the destination is on a network share, a mapped network drive or an unknown volume
- **THEN** the plan is blocked.

### Requirement: Revision and acknowledgement
The system SHALL identify each plan with a revision derived from its sources, choices and findings, and SHALL accept acknowledgements only for that exact revision.

#### Scenario: Changed choice
- **WHEN** the user changes a track, value or destination after acknowledging warnings
- **THEN** the revision changes and the previous acknowledgement has no effect.

#### Scenario: Pending warnings
- **WHEN** a plan has warnings that are not acknowledged
- **THEN** it cannot be executed.

#### Scenario: Planning only
- **WHEN** a plan is generated
- **THEN** no output is written and FFmpeg does not run.
