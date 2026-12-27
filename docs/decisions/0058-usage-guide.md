# 0058 — One usage guide, also distributed

Status: proposed on 2026-12-27; accepted when the owner merges it.

## Context

`docs/PORTABLE-USAGE.md` explained the portable build, FFmpeg and the licenses, but not how to use the application. engineering-standards v1.5.0 requires `docs/usage.md`.

## Decision

- `docs/usage.md` replaces it, covers the whole application and keeps the information about the portable build.
- The distribution includes the same file as `USAGE.md`. This supersedes the name exception of ADR-057.

## Consequences

- The next version contains `USAGE.md`. v0.1.2 and its checksums do not change.
- The guide uses absolute links, because it is also read outside the repository.
- A change in the guide runs the full CI, because it changes the distributed files.
