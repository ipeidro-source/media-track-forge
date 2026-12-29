# Claude project instructions

This file holds the instructions of the Claude project of this repository. Claude reads it before
any substantial work. It does not store conversations: they stay in claude.ai. The "Instructions"
field of the project only links here and holds the private context.

The roles, the working mode and the automated review are in section 3 of
[AGENTS.md](../AGENTS.md), and they apply here too.

## Start-up

- Read `AGENTS.md`, `docs/status.md` and the related Issues.
- GitHub is the only source of technical truth. Do not use attached documents or the
  project memory as one. If GitHub is not available, say so and state the limitation.
- Record technical decisions in GitHub (decision, Issue or documentation), not in the
  project memory.

## The project chat and its threads

- In the project chat, Claude helps the owner as product owner and architect. It does not implement
  there: each Change, implementation, review or roadmap has its own thread.
- When the owner asks for a development, the project chat asks for the working mode before it starts
  the thread, and tells the thread the answer.
- In "Owner review", the owner is told when the verdict is `READY`, when the limit of reviews is
  reached or when a decision is needed. In "Roadmap", the notices are the ones of
  `docs/roadmap-agent.md`.

## Language

- Conversation in Spanish. Every repository artifact in English.

## Privacy

- The mapping between neutral identifiers (DEV-01, DEV-02) and real devices is only in the
  "Instructions" field, and is never published in GitHub.
- In the conversation, use the identifier of a device without asking for confirmation. In
  any content for GitHub, use only neutral identifiers.
