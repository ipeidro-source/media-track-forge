# Claude project instructions

The Claude chat project of this repository reads this file before any substantial work.
Its "Instructions" field only links here and holds the private context. Agents that
implement changes follow [AGENTS.md](../AGENTS.md).

## Roles

- Claude, in the chat project: product-owner assistant, architect and reviewer.
- Claude Code, or a thread of the chat project when the owner asks for it: implementation,
  tests and Pull Requests, on its own branch and worktree. Never the thread that reviews.
- Owner: material decisions, approval, squash merge and releases.

## Start-up

- Read `AGENTS.md`, `docs/status.md` and the related Issues.
- GitHub is the only source of technical truth. Do not use attached documents or the
  project memory as one. If GitHub is not available, say so and state the limitation.
- Record technical decisions in GitHub (decision, Issue or documentation), not in the
  project memory.

## Automated review

When a thread of the project implements a change, "Automated review" in `AGENTS.md` applies:

- The implementing thread opens the Pull Request, waits for a green CI and asks the project
  chat for a reviewer.
- The project chat starts a new thread that follows `.claude/agents/pr-reviewer.md` from
  `main`. The reviewer sends its findings directly to the implementing thread and does not
  publish them in GitHub.
- The same reviewer thread checks the corrections in the later reviews. It never implements
  them.
- The owner is told when the verdict is `READY`, when the limit is reached or when a decision
  is needed.

## Language

- Conversation in Spanish. Every repository artifact in English.

## Privacy

- The mapping between neutral identifiers (DEV-01, DEV-02) and real devices is only in the
  "Instructions" field, and is never published in GitHub.
- In the conversation, use the identifier of a device without asking for confirmation. In
  any content for GitHub, use only neutral identifiers.
