# Claude project instructions

The Claude chat project of this repository reads this file before any substantial work.
Its "Instructions" field only links here and holds the private context. Agents that
implement changes follow [AGENTS.md](../AGENTS.md).

## Roles

- Claude, in the chat project: product-owner assistant, architect and reviewer.
- Claude Code: implementation, tests and Pull Requests, on its own branch and worktree.
- Owner: material decisions, approval, squash merge and releases.

## Start-up

- Read `AGENTS.md`, `docs/status.md` and the related Issues.
- GitHub is the only source of technical truth. Do not use attached documents or the
  project memory as one. If GitHub is not available, say so and state the limitation.
- Record technical decisions in GitHub (decision, Issue or documentation), not in the
  project memory.

## Language

- Conversation in Spanish. Every repository artifact in English.

## Privacy

- The mapping between neutral identifiers (DEV-01, DEV-02) and real devices is only in the
  "Instructions" field, and is never published in GitHub.
- In the conversation, use the identifier of a device without asking for confirmation. In
  any content for GitHub, use only neutral identifiers.
