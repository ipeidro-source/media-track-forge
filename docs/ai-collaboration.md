# AI Collaboration and Knowledge Management

**Status:** current workflow since December 20, 2026 (ADR-056 and ADR-057). The former ChatGPT + Codex workflow is archived in [docs/archive](archive/CHATGPT-PROJECT-INSTRUCTIONS.md).

## 1. Roles

| Role | Responsibility |
| --- | --- |
| Owner | Approves requirements, decisions, scope changes, merges, tags and Releases |
| Project assistant (Claude project) | Requirements, architecture and ADR reviews, roadmap and backlog, trade-off analysis, implementation specifications and PR review |
| Implementation agent (Claude Code) | Implements owner-authorized scopes on topic branches, writes tests, runs checks and prepares PRs following [AGENTS.md](../AGENTS.md) |

Another implementation agent may be used under the same rules. `CLAUDE.md` only imports `AGENTS.md`, so that a single copy of the repository instructions is maintained.

## 2. Source hierarchy

Use the following precedence, depending on the question:

1. **Implementation status:** current code, tests, merged PRs, tags and Releases, summarized in the [current status](status.md). A documented requirement does not prove that code exists.
2. **Approved intent:** accepted specifications, contracts and ADRs in the repository.
3. **Current work:** open PRs, branches and Issues, identified as proposed or in progress.
4. **Assistant memory and conversation:** useful context, never authoritative. Verify against the repository before relying on it.

If sources conflict, name the conflict and the relevant commits. Do not silently replace an approved decision.

## 3. Documentation map

| File | Content |
| --- | --- |
| `README.md` | Product overview and documentation index |
| `AGENTS.md` | Repository rules for implementation agents (`CLAUDE.md` only imports it) |
| `docs/status.md` | **Single live implementation, release and acceptance status** |
| `docs/vision-and-scope.md` | Vision, users and scope |
| `docs/roadmap.md` | Milestones and approval gates |
| `docs/product-requirements.md` | Functional requirements and acceptance criteria |
| `docs/architecture.md`, `docs/domain-model.md` | Architecture and domain model |
| `docs/decisions/0001-0057-architecture-decisions.md` | ADRs |
| `docs/quality-and-testing.md` | Test strategy and CI |
| `docs/implementation-plan.md` | Near-term work queue |
| `docs/github-and-development.md`, `docs/development.md` | Repository configuration, environment and delivery |
| `docs/risks-and-open-questions.md` | Risks and open questions |
| `docs/13`–`docs/16`, `docs/20`, `docs/21` | Versioned contracts and compatibility |
| `docs/windows-desktop-ui.md`, `docs/ux-validation.md` | Desktop contract and UX evidence |
| `docs/windows-portable-distribution.md`, `docs/PORTABLE-USAGE.md` | Packaging, publication and portable usage |
| `docs/releases/` | Release notes |

GitHub Issues are the authoritative actionable backlog.

## 4. Workflow

1. Review the [current status](status.md), the relevant documents, open Issues and recent merged PRs.
2. Identify the applicable requirements and ADRs.
3. Discuss alternatives with the owner and obtain approval.
4. Record approved decisions in English in the relevant document or ADR.
5. Prepare an implementation specification linked to an Issue.
6. The implementation agent works on a topic branch and opens a PR with evidence.
7. Review the PR against the specification before any status changes to implemented.
8. Update the [current status](status.md) after merge or release; the owner merges and publishes.

Conversations with the owner may be in Spanish; every repository artifact is in English.

## 5. Context recovery checklist

When resuming after a gap, establish the latest `main` commit, open PRs and Issues, the latest Release, CI status, recent ADRs and the current gate in the [roadmap](roadmap.md). Never imply the repository was checked unless it was.
