# 08 — Incremental Implementation Plan

**2026-12-20 · Delivery update.** [PR #33](https://github.com/ipeidro-source/media-track-forge/pull/33)
merged the [four implementation blocks](21-EXECUTION-RECOVERY-AND-ICON.md).
The [v0.1.1 pre-release](releases/v0.1.1.md) is in preparation. Earlier
authorizations below are historical.

## Governance

Owner approves requirements, merges and Releases; ChatGPT reviews product/architecture; Codex implements only separately authorized scopes with repeatable tests. Each code feature uses a branch and PR, never commits directly to main. Concurrent agents use separate git worktrees.

## Historical queue (November 15, 2026; superseded by document 19)

| Order | Work | Acceptance/evidence |
| --- | --- | --- |
| PR-07 documentation (merged e3ee5af391) | Consolidate status, license, roadmap, open NAS design and UX test protocol | Documentation-only diff, references and owner review |
| UX session (no code PR) | UX-01–UX-10 individually and real SMB mapped/UNC **input** verification | Reproducible P0–P3 observations in document 18 |
| PR-08 backend and GUI refinement | B1?B4 followed by U1?U10 after backend CI 43740079375 | Final-head evidence in PR #8; owner/manual Windows and exact MKV investigation pending |
| NAS output design and subsequent implementation (number TBD) | Separately approve safe SMB output architecture before any code | No overwrites/partial committed output, genuine SMB/failure recovery evidence |
| Packaging PR (historically PR-07, expected #9 or later) | PyInstaller standalone `onefile` `.exe` plus versioned portable `onedir` ZIP, MIT and third-party notices, mandatory external FFmpeg checks, winget guidance, optional updates and Windows 10/11 acceptance | Owner-approved release candidate, no automatic publication |
| G5 acceptance | All FR/AC/user acceptance and release gates | Explicit separate Release decision |
| Future phases | Selective transcoding, conditional GPU, batch and library automation | New approved requirements/ADRs |

Actual GitHub PR numbers cannot be reserved and may differ as further work is interleaved.
The owner has now authorized PR-08 backend B1–B4 and UI U1–U10 in two coherent
commits on one feature branch/PR. Complete backend checks, commit and hosted CI
before modifying GUI widgets. Complete final local/native/hosted verification before
review readiness. No merge, tags, packaging or Release is authorized.

## Historical completion

PR-01 foundation, PR-02 inspection, PR-03 planning, PR-04 safe remux, PR-05 SRT/extraction/cancellation and PR-06 GUI/D24 have all merged into main at `9298fd46` ([passing CI 43630367616](https://github.com/ipeidro-source/media-track-forge/actions/runs/43630367616)). Their original contracts, test counts, scope and decisions remain traceable through merged PRs. Historical Codex prompts and pending declarations are not current instructions.

## Expected future PR reports

Record linked requirements/ADR, scope, changed files, unit/integration/native Windows tests with actual evidence, CI checks, security compatibility, risks and explicit separation of implemented, verified, owner-accepted and released. No tags, merges or Releases without express owner authorization.

## Approved PR-08 final wizard scope

Continue from cc592045 on the same topic branch and Draft PR. Prepare one coherent
follow-up commit for the five-step wizard, local language picker, inspection modal,
revision-safe single execution decision and safe reset. Preserve all backend reliability
and real-media suites; run full local/static/native/build checks before a single hosted
verification push. No main modification, merge, tag, release or history rewrite.
Owner backend manual results are recorded separately from new wizard acceptance.
