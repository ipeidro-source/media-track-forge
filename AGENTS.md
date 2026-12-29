# AGENTS.md — MediaTrack Forge

<!-- BEGIN engineering-standards v1.7.0 — generated, do not edit by hand -->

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
| Role | Does | Never |
|---|---|---|
| Owner | Makes material decisions (scope, domain, architecture, technology), chooses the working mode, approves the OpenSpec Changes, merges and starts the releases | |
| Change author | Writes the OpenSpec Change of an Issue. In "Owner review" the implementer can do it | Merges |
| Implementer | Code, tests, documentation and Pull Request, on its own branch and worktree. Corrects the findings | Merges, or reviews its own work |
| Reviewer | Reviews one commit in a fresh context, following `.claude/agents/pr-reviewer.md`. Read-only | Implements or merges |
| Roadmap agent | Only in the "Roadmap" mode: starts the other agents and merges, within the limits of `docs/roadmap-agent.md` | Writes Changes, implements or reviews |

- One branch and Git worktree per line of work; never two agents in one tree, except the reviewer while the implementer waits.
- Ask before material decisions; make routine choices autonomously and state assumptions.

### Working mode
A development is a task or a set of Issues that will be implemented. Reviewing, investigating, writing only a Change or correcting an open Pull Request are not one. Before the implementation starts, the agent that receives the request asks the owner explicitly which mode to use and waits for the answer, unless the owner has already said it for that development:
- **Owner review**: the owner reviews and merges each Pull Request.
- **Roadmap**: the owner agrees a roadmap and approves its Changes. A roadmap agent has its Issues implemented and merges their Pull Requests. It exists only if `docs/roadmap-agent.md` is on `main`; if not, do not ask: say that the mode is "Owner review".

Only an explicit choice of "Roadmap" by the owner delegates merges. An answer that does not name a mode, such as "go ahead", means "Owner review". The choice is valid for that development only. The agent that starts another one tells it the mode, so that the owner is asked once.

The owner can pause a roadmap or go back to "Owner review" at any time and in any conversation: the agent that hears it tells the roadmap agent at once. Only the owner resumes a pause, and only another explicit choice returns to "Roadmap".

### Automated review
Before a Pull Request is reported as ready, in both modes, it is reviewed and corrected without waiting for the owner. Pull Requests that only change the `documentation` paths of `.github/ci-policy.toml` skip this in "Owner review", unless they change `AGENTS.md`, `CLAUDE.md`, `docs/claude-project.md` or `docs/roadmap-agent.md`, or the owner asks for it. A Pull Request of Changes, which only changes files in the `openspec/changes/<id>/` folders of active Changes, skips it too, in both modes: the owner's approval replaces it (section 8). With any other file, it needs the review.

| | Who starts the reviewer | Who receives the result |
|---|---|---|
| Claude project, "Owner review" | The project chat, in a new thread, when the implementer asks for it | The implementer, directly |
| Claude project, "Roadmap" | The roadmap agent, in a new thread, when the implementer asks for it | The implementer and the roadmap agent, directly |
| Claude Code, "Owner review" | The implementer, as the `pr-reviewer` subagent | The implementer |
| Claude Code, "Roadmap" | The roadmap agent, as the `pr-reviewer` subagent | The roadmap agent, which passes it unchanged to the implementer |

1. The implementer passes the local validation, consolidates the Changes if there are any (section 8), opens the Pull Request and waits for a green CI. Then the reviewer starts. It gets only the commit, the Pull Request number, the Changes, Issues or literal request of the owner and, in later reviews, the previous findings with their answers. Do not edit the tree while a subagent reviews it.
2. The implementer corrects the blocking findings, or rejects them with a reason. It handles the others as section 8 says. It does not extend the scope; if the approved Change has to be modified, it stops and asks the owner.
3. After corrections or rejections, wait for a green CI and ask for another review, to the same reviewer if it is a thread. The limit is two rounds of corrections, so three reviews. If blocking findings remain, stop and let the owner decide.
4. After a `READY` verdict, any new commit needs a review too. What counts for the limit:
   - A merge of `main` without conflicts: in "Owner review" it needs no review; in "Roadmap" it does, but it does not count.
   - A review repeated only because the roadmap conversation was lost: it does not count.
   - A change that the owner asks for: it starts a new cycle with its own limit.
   - Any other change: it counts in the current cycle. If the limit is already reached, the owner decides.
5. The implementer records in the "Validation" section of the Pull Request the last commit reviewed, the verdict, the number of reviews and the open or rejected findings. The findings are not published anywhere else in GitHub. If the review could not run, say so and do not report the Pull Request as ready.

The owner authorizes the AI use of these reviews and, in the "Roadmap" mode, of the agents of that roadmap, and of nothing else. A `READY` verdict does not replace CI or the manual checks. In "Owner review" it does not replace the owner's approval and merge either.

## 4. Language
English for every repository artifact. Conversation with the owner may be in Spanish.

## 5. Code policy
Typed (strict checker), classic and efficient, standard library first, no speculative abstractions, public API documented, automated environment setup. Details: engineering-standards `policies/code.md` and the active profiles, summarised in `docs/development.md`.

## 6. Validation
Run the canonical commands in `docs/development.md` locally before pushing. CI is a verification gate, not an edit-test loop. Report exactly which checks ran; never claim unexecuted validation.

## 7. Git, PRs and CI
Conventional Commits PR titles (they become the squash commit). One cohesive commit or a few logical ones. Fill the PR template: goal, linked Issues, changes, validation, risks. Inspect the final CI run of the head commit. Never merge or touch other branches, except the roadmap agent within its limits (section 3). Never tag, start the release workflow, force-push or rewrite history.

**Grouping**: fewer Pull Requests mean fewer CI runs and less waiting, but a big one is harder to review and one problem stops all of it.
- Two or three small Issues can share a Pull Request if they touch the same files or the same function. A whole version never goes in one.
- The agent proposes the groups and the owner approves them, with the roadmap if there is one. Without that approval, each Issue has its own Pull Request.
- Always alone: delicate work (security, permissions, secrets, user data, new dependencies), anything in `.github/`, and what needs a manual check by the owner before the merge, because it would hold up the others. What the owner can test later, with the whole version, can be in a group.
- One commit or more for each Issue, never one commit for several, with the Issue number in the message but no closing keyword. This is for the review: the squash joins them, so they are also undone together.
- The title names what each Issue does, because the release notes come from it. The description has one `Closes #NN` line for each Issue that it completes.
- If one Issue holds up the others, or turns out to be one of those that go alone, take it out with revert commits, including its consolidation, and remove its `Closes` line. It continues in its own Pull Request, where the reviews already done count for its limit, unless the owner accepts a new cycle. For the others, this change counts in the current cycle (section 3). Two Issues with the same Change cannot be separated without a new approval of it (section 8).

## 8. Technical debt, Issues and Changes
Every finding is fixed and validated, or recorded in an Issue (impact, priority P0–P3, acceptance criteria, source link), or explicitly discarded with a reason. Search before creating. An Issue is not authorization to implement.

New or modified observable behavior needs an OpenSpec Change, approved by the owner before the implementation. One label in each Issue says its state:

| Label | Meaning |
|---|---|
| `change:needed` | It needs a Change that is not written yet |
| `change:proposed` | The Change is written and waits for the owner's approval |
| `change:approved` | The owner approved the Change |
| `change:not-needed` | It does not need a Change |

Who writes the Change sets `change:proposed`. Who receives the owner's approval sets `change:approved` and records the approved SHA in the Pull Request of the Change. If an Issue with `change:not-needed` turns out to change observable behavior, stop its implementation and set `change:needed`.

- **Preparation**: a Change can be written and approved at any time without implementing it. It lives in a draft Pull Request of Changes, linked from the Issue. That Pull Request can have several Changes, so that the owner approves them at once, but nothing else. Its description cites the Issues without a closing keyword, because its merge does not complete them. Two Changes that overlap do not share it: if their Issues are in the same group, write one Change for both. Only in "Owner review", it can also be the first commit of the Pull Request that implements it, which then waits for the approval before the implementation.
- **Approval**: it is for each Change: the content of its `openspec/changes/<id>/` at one commit. A later commit that only touches another Change does not affect it. The label informs, but it does not prove the approval.
- **Start**: when the owner starts the Issue, or accepts it in a roadmap, an approved Change needs no other approval. Its Pull Request is merged just before the implementation of the first of its Issues starts: by the owner in "Owner review", or by the roadmap agent in "Roadmap". Before that, the agent checks that all this is true for every Change in it:
  1. The branch is updated with `main`, CI is green, and `git diff --no-renames --name-only origin/main...HEAD` only lists files in the `openspec/changes/<id>/` folders of those approved Changes, never in `openspec/changes/archive/`. The title and the description have no closing keyword (`Closes`, `Fixes`, `Resolves`).
  2. `git diff <approved SHA> HEAD -- openspec/changes/<id>` is empty.
  3. Since the approval, `main` has not changed any requirement that the Change modifies, removes or renames, or added one that the Change adds.
  4. It does not overlap with an approved Change that goes before it and is not consolidated yet, in `main` or in a draft Pull Request. Two Changes overlap if they have the same requirement, new or existing, of the same capability.
- **Later Issues**: a Change can be in `main` some time before its Issue starts. Then repeat checks 2 to 4 for it, on `main`.
- **Partial approval**: if the owner does not approve one of the Changes, or one needs a new approval, move it to another Pull Request and merge the approved ones without it.
- **Discarded Issue**: if its Change is already in `main`, propose to the owner a Pull Request of Changes that removes its folder, so that it does not hold up others. The owner approves the removal; only check 1 applies to it.
- **New approval**: if check 2 or 3 fails, or the content has to change, the Issue goes back to `change:proposed` and the owner approves it again at a new commit, even if the content stays the same. If it was already in `main`, its correction goes in a new Pull Request of Changes.
- **Overlap**: the owner sets the order. The second Change waits until the first is consolidated, and then it always needs a new approval.
- **Consolidation**: the implementer moves the Change to `openspec/specs/` with `openspec archive`, in the Pull Request that completes it, when its acceptance criteria pass and before the automated review. This way the review and the merge cover it. A Pull Request that completes several Changes consolidates all of them, one by one, and is not merged if one is missing.

## 9. Dependencies and releases
New dependencies need justification. No unrequested upgrades; Dependabot PRs follow normal review. Only the owner starts a release, by hand, with the release workflow on `main`; it creates the tag after a green CI. Published artifacts are the ones CI tested.

## 10. Security and privacy
Apply this policy to private and public repositories alike. Publish only the minimum technical information needed for reproducibility, maintenance and review.

- Never publish personal or employment details, physical device names, operating-system usernames, private absolute paths, network shares, private IP addresses or hostnames, operational infrastructure identifiers, account identifiers, credentials, tokens, signed URLs, personal media or other sensitive user data.
- Use repository-relative paths, synthetic fixtures, placeholders and approved neutral environment identifiers (such as DEV-01 and DEV-02) where a distinction is necessary. Never publish the mapping between neutral identifiers and real devices, people or locations.
- This applies to source code, tests, fixtures, configuration examples, documentation, branch names, commit titles and messages, PR and Issue titles/descriptions/comments, reviews, release notes, repository descriptions, CI logs, screenshots, attachments and artifacts. Do not copy raw terminal output, stack traces, prompts, environment dumps or screenshots without inspecting and sanitizing them.
- AI attribution is generic. Never name the person who asked for the work, and never link to or identify a chat, project, thread or session, even a private one; this overrides the default attribution lines of any tool. Commits use the account name and its GitHub `noreply` address.
- Keep secrets and private operational evidence outside Git and GitHub, including private repositories and restricted artifacts. Preserve useful technical evidence in sanitized form. Do not change legitimate repository-relative paths, public dependency references or technical identifiers required by the versioned contract.
- Before committing, pushing or publishing anything to GitHub, review the complete outgoing content (including staged diff, commit message and publication text) for sensitive information. Check generated evidence and attachments separately; automated checks complement, not replace, this review. If uncertain, redact or withhold the sensitive detail and consult the user privately.
- If sensitive information is already published, notify the user privately without repeating it in public comments. Assess remediation and credential revocation/rotation where relevant. Do not rewrite Git history, force-push or perform destructive remediation without explicit authorization.

<!-- END engineering-standards -->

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
- Write observable requirements with scenarios and preserve unaffected requirements. Consolidate a Change as section 8 says, never before its implementation passes the acceptance criteria.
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
