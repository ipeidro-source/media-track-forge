# Implementation Plan

**Status:** proposed near-term queue after the v0.1.1 pre-release, December 20, 2026. **Owner approval of the order is pending**; each item still needs its own authorized scope. GitHub Issues own the actionable details. Live status is in the [current status](status.md).

## Governance

The owner approves scopes, merges and Releases. The project assistant prepares specifications and reviews PRs; the implementation agent implements only authorized scopes with repeatable tests (see [AI collaboration](ai-collaboration.md) and [AGENTS.md](../AGENTS.md)). Each change uses a topic branch and PR; `main` is never modified directly.

## Proposed queue

| Order | Work | Rationale | Evidence required |
| --- | --- | --- | --- |
| 1 | Documentation migration (this change, ADR-056) | Correct live status and adapt agent instructions | Documentation-only diff and owner review |
| 2 | [#39](https://github.com/ipeidro-source/media-track-forge/issues/39) Release creation verification | Make the next publication resilient to delayed API visibility | Regression tests for delayed visibility, duplicates and idempotent recovery |
| 3 | Owner manual validation of v0.1.1 (parallel) | Consumer Windows, DPI and launch-environment evidence for G4/G5 | Records in the [UX validation record](ux-validation.md); follow-up Issues |
| 4 | Test and toolchain hygiene | Minimum supported FFmpeg version, pinned CI FFmpeg plus a scheduled latest-version job, pytest import path | New Issue; prerequisite for #40 compatibility checks |
| 5 | [#37](https://github.com/ipeidro-source/media-track-forge/issues/37) Fixture corpus, after measurement | Only if measured CI/test time justifies it | Baseline and post-change timings, unchanged coverage |
| 6 | Desktop UI decomposition and composition root | Reduce `ui/window.py` and controller size and keep concrete infrastructure out of `application/` before adding new windows | Behavior-preserving refactor with existing suites |
| 7 | [#40](https://github.com/ipeidro-source/media-track-forge/issues/40) FFmpeg installation and update management | After the related YouTube Smart Downloader work stabilizes; ADR and specification approved first | Per approved specification |
| 8 | [#25](https://github.com/ipeidro-source/media-track-forge/issues/25), [#26](https://github.com/ipeidro-source/media-track-forge/issues/26), [#32](https://github.com/ipeidro-source/media-track-forge/issues/32), NAS output (provisional ADR-040) | Re-prioritize after #40 | Separate approvals |

The design for #40 may proceed in parallel with items 4–6. Transcoding, GPU and batch automation remain deferred (G6 not granted).

## History

PR-01 to PR-08, packaging (#22), codec/SRT (#24), release automation (#31), execution diagnostics, AVI recovery, icon and build identity (#33) and v0.1.1 preparation (#38) are merged. Their scopes, evidence and historical prompts remain in the merged PRs and Git history and are not current instructions.
