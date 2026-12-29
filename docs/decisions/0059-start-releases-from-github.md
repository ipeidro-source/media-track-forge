# 0059 — Start releases from GitHub

Status: proposed on 2026-12-29; accepted when the owner merges it.

## Context

Under ADR-050 a `v<version>` tag started the publication, and a manual run completed an existing tag with the CI run of its commit. Creating the tag needs Git commands, and a failure left a tag without a release. engineering-standards v1.7.0 requires a manual start on `main`, which YouTube Smart Downloader already uses.

## Decision

- The owner starts the Release workflow with "Run workflow" on `main` and enters the version. A pushed tag starts nothing.
- The complete CI and the publication happen in the same run. GitHub creates the tag when the pre-release is published.
- The title of the release is its tag, such as `v0.1.3`. Releases stay pre-releases with the same files.
- This supersedes ADR-050, including the recovery of an existing tag.

## Consequences

- A failure before the publication leaves no tag, so the workflow is started again instead of recovered.
- The code that verified another CI run and resumed a draft is removed. `RELEASE-PROVENANCE.json` changes to schema 2: it no longer repeats the digests of the CI artifacts, which are checked when they are downloaded.
- The complete workflow can only be seen with a real release. The first one will be the next version.
