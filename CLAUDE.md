# CLAUDE.md — MediaTrack Forge

Repository instructions for Claude Code and any other coding agent. `AGENTS.md` points here.

Read `README.md`, [`docs/00-CURRENT-STATUS.md`](docs/00-CURRENT-STATUS.md) and the specifications/ADRs relevant to the task before implementation. For UI refinement also read `docs/18-UX-VALIDATION.md`. The repository is the source of truth. **Document 00 is the only live implementation status**; never infer status from the roadmap, historical PR sections or this file.

## Roles

- **Owner:** approves requirements, decisions, merges, tags and Releases.
- **Project assistant (Claude project):** product, architecture, roadmap and review; prepares implementation specifications.
- **Implementation agent (Claude Code):** implements only owner-authorized scopes on topic branches with tests and evidence.

See [document 11](docs/11-AI-COLLABORATION.md) for the collaboration workflow.

## Verification commands

Run from the repository root in the project virtual environment (setup: `docs/12-DEVELOPMENT-AND-DELIVERY.md`).

```powershell
python -m pip check
python -m ruff check .
python -m ruff format --check .
python -m mypy
python -m pytest tests/unit tests/ci
python -m pytest tests/integration -m integration -v   # requires FFmpeg/ffprobe on PATH
python -m pytest tests/gui -v                          # native Windows only
python scripts/check_yaml.py                           # workflow changes; also run actionlint
```

Use `python -m pytest`, not bare `pytest`: some tests import the repository-level `scripts` package.

## Language policy — mandatory

Use **English exclusively** for repository files, code identifiers, comments, docstrings, documentation, tests, test names, user-facing UI text, error messages, commit messages, pull requests, Issues, release notes, and technical discussion recorded in the repository. Do not introduce Spanish documentation or mixed-language headings. Owner conversations outside the repository may take place in Spanish.

## Mandatory engineering rules

1. Stay within the MVP scope. No audio/video transcoding, GPU, Docker, large-scale recursive scanning, automatic subtitle synchronization, or AI features without explicit scope approval.
2. Separate desktop UI, application services, domain entities, media probing, operation planning, process execution, validation, and publication. The core must be usable without the GUI.
3. Invoke `ffprobe` and `ffmpeg` as subprocesses with argument arrays. **Never use `shell=True`** or execute user-supplied command strings.
4. Build **explicit stream mappings**. Never rely on FFmpeg's automatic stream selection. Preserve stream order and supported language/title/default/disposition metadata, or clearly disclose limitations.
5. Never alter or remove an original source. Produce temporary output, validate it, then publish safely. Existing final destinations must not be overwritten by default. On failure, retain useful diagnostics and apply a documented cleanup/recovery policy.
6. Support Windows subprocess-tree cancellation. Do not publish incomplete output. Report progress where feasible and indicate when progress cannot be calculated reliably.
7. Do not assume arbitrary codec/container compatibility. Implement a tested policy with actionable validation errors.
8. Use synthetic, local media fixtures for unit and integration tests. Do not require copyrighted sample content, external network access, private files, or credentials.
9. Every implementation PR must include relevant tests, affected documentation, lint/type-check evidence, and Windows CI validation.
10. Work on topic branches and submit reviewable PRs. Do not merge branches, create tags, or publish Releases without explicit user authorization.
11. When product behavior is ambiguous, record the assumption and alternatives in `docs/10-RISKS-AND-OPEN-QUESTIONS.md`; ask before committing to irreversible design choices.
12. Never claim an acceptance criterion has passed without concrete test evidence.
13. Keep related changes focused. Parallel agent sessions use separate branches and `git worktree` directories. Never let two agents modify the same working tree concurrently.

## Documentation maintenance

- Update `docs/00-CURRENT-STATUS.md` when merged behavior, releases or acceptance state change. Replace outdated statements instead of appending dated sections.
- Update the affected contract (documents 13–21) and record a new or superseding ADR in document 06 when a decision changes.
- Do not add per-PR narrative sections to documents 01–10; PR descriptions and Git history keep that traceability.

## GitHub Actions maintenance — mandatory

- Verify that every selected Action tag or SHA exists; inspect `runs.using` and release notes. Require supported Node.js 24 runtimes for JavaScript Actions; never rely on setup-node to change another Action's runtime or suppress deprecation warnings.
- Use explicitly versioned, currently supported runner labels (`windows-2025` and `ubuntu-24.04` for this foundation). No floating `*-latest` runners. Verify official support before changes and review quarterly and before release.
- Run YAML validation and actionlint for workflow changes. Use a verified official actionlint binary; review version and checksum updates.
- Keep weekly Dependabot updates enabled for GitHub Actions and Python manifests. Updates require review and the same mandatory CI as other changes.
- After pushing, inspect all actual CI job results and full logs, including setup and cleanup, for Node.js deprecation, runner-image migration/retirement, unsupported Actions and dependency compatibility warnings. Correct avoidable warnings before marking a PR ready. Record run URLs, skipped checks and any unavailable evidence; syntax validation alone is insufficient.
- Keep default workflow permissions minimal and publication gated by explicit owner authorization. A merge into main must never publish a Release.

## Git and CI discipline — mandatory

- Prepare a coherent complete change set **before pushing**. Perform local/static/documentation checks first; GitHub and hosted CI are review/verification gates, **not** a trial-and-error workspace.
- Prefer **one commit per coherent scope**; use at most two when a meaningful independent boundary justifies it. Avoid per-file commits, repetitive small fixes and unnecessary PR pushes. If a correction is necessary, batch related corrections before publishing.
- Read the existing document and current branch state before editing. Prefer a single atomic tree/commit update for multi-file documentation changes; review the diff and references before pushing.
- Do not repeatedly push while PR CI is running unless a real blocker requires intervention. Allow the final checks to finish, and distinguish cancelled/superseded CI from actual failures.
- No history rewrite, force push or destructive cleanup without explicit owner authorization. Do not use a large series of commits as a substitute for proper preparation.
- Report exactly which local checks ran and which hosted CI run validates the **final head commit**. A previously green run does not validate a later commit.

## Technical debt and backlog tracking — mandatory

- Use GitHub Issues as the authoritative actionable backlog for technical debt, defects, deferred improvements and follow-up validation work. Search existing Issues before creating a new one; update or link an existing issue instead of duplicating it.
- Record each identified out-of-scope finding promptly, with a concise title, sanitized technical evidence, impact, proposed priority, acceptance criteria and relevant PR/ADR links. If issue creation is unavailable, report the limitation explicitly and provide a ready-to-create draft.
- Link relevant Issues in specifications and PR descriptions. Do not silently expand the current PR to implement deferred work. Issue creation is not implementation approval.
- Keep Markdown roadmaps and risk/decision records focused on milestones, architectural decisions, constraints and acceptance gates; reference Issues rather than duplicating their actionable backlog or status.
- Before completing a review or implementation, ensure newly identified deferred work is tracked in Issues. Close an issue only after its acceptance criteria are met and the relevant change is integrated, or an explicit disposition is recorded.
- Apply the repository language and publication privacy policies to all issue content and evidence.

## PR reporting template

Describe the goal and linked acceptance criteria; list files changed; summarize architectural decisions; report executed checks and results; state residual risks and open questions. Never report a test as passed unless it was actually run.

## D24 network input boundary — owner approved

Allow trusted Windows mapped-drive and direct UNC regular files as read-only media/
SRT sources. Preserve resolved source identity, original stream indices, reinspection,
revision binding and change detection. Reject URL/protocol inputs and non-file device paths;
keep file-only FFmpeg/ffprobe arguments. Inputs do not authorize network outputs:
reject UNC/remote/unknown Windows destinations, recheck before staging/publication
and retain all private-staging/no-overwrite/atomic/cancellation/cleanup protections.
Show bounded specific controlled InspectionError messages in the GUI; never expose
raw vendor logs or unexpected exception text. Simulated UNC tests are not real SMB
evidence. Real-share checks are opt-in with owner-supplied tiny synthetic fixtures;
report unavailable evidence, session/permissions, filesystem metadata/cache and OS
I/O timeout limitations. Do not create shares, mappings or credentials implicitly.
ADR-039 records D24; ADR-034..038 retain their PR-06 meanings.

## Privacy of repository content and GitHub publications — mandatory

Apply this policy to private and public repositories alike. Publish only the minimum technical information needed for reproducibility, maintenance and review.

- Never publish personal or employment details, physical device names, operating-system usernames, private absolute paths, network shares, private IP addresses or hostnames, operational infrastructure identifiers, account identifiers, credentials, tokens, signed URLs, personal media or other sensitive user data.
- Use repository-relative paths, synthetic fixtures, placeholders and approved neutral environment identifiers (such as DEV-01 and DEV-02) where a distinction is necessary. Never publish the mapping between neutral identifiers and real devices, people or locations.
- This applies to source code, tests, fixtures, configuration examples, documentation, branch names, commit titles and messages, PR and Issue titles/descriptions/comments, reviews, release notes, repository descriptions, CI logs, screenshots, attachments and artifacts. Do not copy raw terminal output, stack traces, prompts, environment dumps or screenshots without inspecting and sanitizing them.
- Keep secrets and private operational evidence outside Git and GitHub, including private repositories and restricted artifacts. Preserve useful technical evidence in sanitized form. Do not change legitimate repository-relative paths, public dependency references or technical identifiers required by the versioned contract.
- Before committing, pushing or publishing anything to GitHub, review the complete outgoing content (including staged diff, commit message and publication text) for sensitive information. Check generated evidence and attachments separately; automated checks complement, not replace, this review. If uncertain, redact or withhold the sensitive detail and consult the user privately.
- If sensitive information is already published, notify the user privately without repeating it in public comments. Assess remediation and credential revocation/rotation where relevant. Do not rewrite Git history, force-push or perform destructive remediation without explicit authorization.
