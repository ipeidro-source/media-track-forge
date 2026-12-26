## Why

The repository adopts engineering-standards, which keeps the current behaviour of the product in OpenSpec Specifications. MediaTrack Forge has none yet: its behaviour is described in long contracts that mix rules, implementation details and history.

## What Changes

A baseline that documents what the application does today (v0.1.1 plus the changes merged in `main`). There are no functional changes.

## Capabilities

### New Capabilities

- `media-inspection`: read-only inspection of a source and the `inspect` command.
- `remux-planning`: explicit plan, compatibility, metadata, chapters, destination and acknowledgement.
- `safe-execution`: confirmation, staging, validation, publication, cancellation and diagnostics.
- `external-subtitles`: import of SRT files with an explicit encoding.
- `track-extraction`: extraction of one track to its own file.
- `avi-timestamp-recovery`: detection and approved rebuilding of missing timestamps.
- `desktop-interface`: guided workflow, authorization, results, closing and tool check.
- `windows-distribution`: formats, contents and origin of the published files.

### Modified Capabilities

None.

## Impact

Documentation, one validation script and one CI job. The application code does not change.

## Out of Scope

- New or corrected behaviour. Differences between the code and the intended behaviour are recorded in Issues.
- Implementation details such as arguments, internal codes and schema fields. They stay in the contracts under `docs/`.

## Constraints

Each requirement describes observable behaviour that exists in the code. The Specifications do not state that consumer Windows, screen scaling or real network shares have been accepted.

## Acceptance Criteria

- Every capability of the application has a Specification with scenarios.
- The Specifications pass the strict validation of the pinned OpenSpec version.

## Tests

Strict OpenSpec validation in CI. The behaviour itself is covered by the existing test suites, which do not change.

## Definition of Done

The owner reviews and merges the Pull Request. Validation alone does not imply acceptance.
