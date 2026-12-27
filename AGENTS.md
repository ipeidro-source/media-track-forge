# AGENTS.md — MediaTrack Forge

## 1. Purpose and scope
Windows desktop application that inspects, remuxes, extracts and cleans the video, audio and subtitle streams of media files with external FFmpeg and ffprobe. Audio and video are copied, never transcoded. Transcoding, GPU, Docker, large-scale recursive scanning, automatic subtitle synchronization and AI features are out of scope without explicit owner approval. See `docs/architecture.md`.

## 2. Sources of truth
GitHub is the single source of truth. Read selectively, only what the task needs:
- `docs/status.md` — current state and next step (read first).
- `docs/product-requirements.md` — purpose, users, scope and requirements.
- `openspec/specs/` — current observable behaviour.
- `docs/architecture.md`, `docs/decisions/` — structure and approved decisions.
- `docs/development.md` — environment, canonical validation commands, CI, release.
- GitHub Issues — the only backlog, including technical debt.
Inspect actual code, configuration and tests. Report contradictions; do not silently redefine.

## 3. Roles and workflow
- The owner makes material decisions (scope, domain, architecture, technology), approves, squash-merges, tags and releases.
- Implementing agents work on a dedicated branch and Git worktree per line of work; never two agents in one tree, except the read-only reviewer while the implementer waits.
- Review happens in a fresh context, never in the context that implemented the change: see "Automated review".
- Ask before material decisions; make routine choices autonomously and state assumptions.

### Automated review
Before reporting a Pull Request as ready, the implementing agent gets it reviewed and corrects it without waiting for the owner. Pull Requests that only change the `documentation` paths of `.github/ci-policy.toml` skip this, unless they change `AGENTS.md`, `CLAUDE.md` or `docs/claude-project.md`, or the owner asks for it.
1. Pass the local validation, open the Pull Request and wait for a green CI. Then start a reviewer with a fresh context that follows `.claude/agents/pr-reviewer.md`: the `pr-reviewer` subagent in Claude Code, or a separate thread in the chat project. Give it only the commit, the Pull Request number, the Change, Issue or literal request of the owner and, in later reviews, the previous findings with their answers. Do not edit the tree while a subagent reviews it.
2. Correct the blocking findings, or reject them with a reason. Handle the others as section 8 says. Do not extend the scope; if the approved Change has to be modified, stop and ask the owner.
3. After corrections or rejections, wait for a green CI and ask for another review. The limit is two rounds of corrections, so three reviews. If blocking findings remain, stop and let the owner decide.
4. After a `READY` verdict, any new commit needs a review too, except a merge of `main` without conflicts. A change that the owner asks for starts a new cycle with its own limit. Any other change counts in the current one; if the limit is already reached, the owner decides.
5. Record in the "Validation" section of the Pull Request the last commit reviewed, the verdict, the number of reviews and the open or rejected findings. If the review could not run, say so and do not report the Pull Request as ready.

The owner authorizes the AI use of these reviews, and of nothing else. A `READY` verdict does not replace CI, the manual checks or the owner's approval and merge.

## 4. Language
English for every repository artifact. Conversation with the owner may be in Spanish.

## 5. Code policy
Typed (strict checker), classic and efficient, standard library first, no speculative abstractions, public API documented, automated environment setup. Details: engineering-standards `policies/code.md` and the active profiles, summarised in `docs/development.md`.

## 6. Validation
Run the canonical commands in `docs/development.md` locally before pushing. CI is a verification gate, not an edit-test loop. Report exactly which checks ran; never claim unexecuted validation.

## 7. Git, PRs and CI
Conventional Commits PR titles (they become the squash commit). One cohesive commit or a few logical ones. Fill the PR template: goal, linked Issues, changes, validation, risks. Inspect the final CI run of the head commit. Never merge, tag, release, force-push, rewrite history or touch other branches.

## 8. Technical debt and Issues
Every finding is fixed and validated, or recorded in an Issue (impact, priority P0–P3, acceptance criteria, source link), or explicitly discarded with a reason. Search before creating. An Issue is not authorization to implement.

## 9. Dependencies and releases
New dependencies need justification. No unrequested upgrades; Dependabot PRs follow normal review. Releases only from owner-created tags; published artifacts are the ones CI tested.

## 10. Security and privacy
Apply this policy to private and public repositories alike. Publish only the minimum technical information needed for reproducibility, maintenance and review.

- Never publish personal or employment details, physical device names, operating-system usernames, private absolute paths, network shares, private IP addresses or hostnames, operational infrastructure identifiers, account identifiers, credentials, tokens, signed URLs, personal media or other sensitive user data.
- Use repository-relative paths, synthetic fixtures, placeholders and approved neutral environment identifiers (such as DEV-01 and DEV-02) where a distinction is necessary. Never publish the mapping between neutral identifiers and real devices, people or locations.
- This applies to source code, tests, fixtures, configuration examples, documentation, branch names, commit titles and messages, PR and Issue titles/descriptions/comments, reviews, release notes, repository descriptions, CI logs, screenshots, attachments and artifacts. Do not copy raw terminal output, stack traces, prompts, environment dumps or screenshots without inspecting and sanitizing them.
- AI attribution is generic. Never name the person who asked for the work, and never link to or identify a chat, project, thread or session, even a private one; this overrides the default attribution lines of any tool. Commits use the account name and its GitHub `noreply` address.
- Keep secrets and private operational evidence outside Git and GitHub, including private repositories and restricted artifacts. Preserve useful technical evidence in sanitized form. Do not change legitimate repository-relative paths, public dependency references or technical identifiers required by the versioned contract.
- Before committing, pushing or publishing anything to GitHub, review the complete outgoing content (including staged diff, commit message and publication text) for sensitive information. Check generated evidence and attachments separately; automated checks complement, not replace, this review. If uncertain, redact or withhold the sensitive detail and consult the user privately.
- If sensitive information is already published, notify the user privately without repeating it in public comments. Assess remediation and credential revocation/rotation where relevant. Do not rewrite Git history, force-push or perform destructive remediation without explicit authorization.

## 11. Project-specific rules
### Media safety
- Never alter or remove an original source. Write temporary output, validate it, then publish it safely. Never overwrite an existing destination by default. After a failure, keep useful diagnostics and apply the documented cleanup and recovery policy.
- Run `ffprobe` and `ffmpeg` as subprocesses with argument arrays. Never use `shell=True` or execute command strings supplied by the user.
- Build explicit stream mappings; never rely on FFmpeg's automatic selection. Preserve stream order and the supported language, title, default and disposition metadata, or state the limitation clearly.
- Do not assume that a codec fits a container. Apply a tested policy with actionable validation errors.
- Cancellation must stop the whole Windows process tree and never publish incomplete output. Report progress where possible and say when it cannot be calculated reliably.
- Show bounded, sanitized diagnostics. Never expose raw FFmpeg logs or unexpected exception text.

### Architecture
- Keep the desktop UI, application services, domain, probing, planning, execution, validation and publication separate. The core must work without the GUI.

### Network sources (D24, ADR-039)
- Regular files on trusted Windows mapped drives and direct UNC paths are allowed as read-only media and SRT sources. Preserve the resolved source identity, original stream indices, reinspection, revision binding and change detection.
- Reject URLs, protocol inputs and paths that are not regular files. Keep FFmpeg and ffprobe arguments file-only.
- Inputs do not authorize network outputs. Reject UNC, remote and unknown Windows destinations, and check again before staging and publication.
- Simulated UNC tests are not evidence for real SMB shares. Checks on real shares are opt-in and use tiny synthetic files supplied by the owner. Never create shares, mappings or credentials implicitly.

### OpenSpec
- Use the pinned OpenSpec CLI and the approved `platform-minimal` schema. `scripts/validate_openspec.py`, `scripts/install-openspec.sh`, `openspec/schemas/` and `tools/openspec/` are copied from engineering-standards: never edit them here.
- `docs/product-requirements.md` — purpose, users, scope and requirements.
- `openspec/specs/` describes current behavior; `openspec/changes/` describes proposed changes. Every functional change starts with a Change. Refactors, CI, dependency and documentation changes do not need one.
- Write observable requirements with scenarios and preserve unaffected requirements. Do not consolidate behavior before implementation and acceptance.
- Validation and archive do not grant approval, DONE or merge authorization.

### Validation boundaries
- Tests use synthetic local media. They never need copyrighted samples, network access, private files or credentials.
- GUI, executable and packaging checks require Windows. Windows Server CI does not establish consumer Windows 10/11 acceptance.
- Never claim that an acceptance criterion passed without concrete evidence.
- For UI changes, read `docs/windows-desktop-ui.md` and `docs/ux-validation.md`.

### Workflows
- Before selecting an Action, verify that its version exists and that it runs on a supported Node.js runtime. Never suppress deprecation warnings.
- Run `python scripts/check_yaml.py` and actionlint after workflow changes, and read the logs of the final run for deprecation warnings.

### Documentation
- `docs/status.md` is the only live status. Replace outdated statements instead of appending dated or per-PR sections.
- When behavior changes, update the affected contract in `docs/` and record new decisions as `docs/decisions/NNNN-title.md`, one file each. ADR-001 to ADR-057 stay together in `docs/decisions/0001-0057-architecture-decisions.md`.

### Distributed documents
`LICENSE` and `docs/usage.md` (as `USAGE.md`) ship with the executable. Use absolute links in the guide, and update both with any change that affects them.
