# Current Project Status

**2026-12-20 · [v0.1.1](https://github.com/ipeidro-source/media-track-forge/releases/tag/v0.1.1) is published as a Windows x64 pre-release.**
Tag `v0.1.1` points to [c03fe81](https://github.com/ipeidro-source/media-track-forge/commit/c03fe81a3ead4b4f4854794c75ee8586a77d29c8)
(PR #38, version bump and [release notes](releases/v0.1.1.md)), which follows the PR #33 merge at
[05a3972](https://github.com/ipeidro-source/media-track-forge/commit/05a397260f6dec7cefc64693621e1c305933c342).
The Release contains ten verified assets: the unsigned standalone EXE, the portable ZIP,
SHA-256 checksums, provenance, license notices and usage instructions. v0.1.0 remains
available as an earlier pre-release. No stable Release exists.

This document is the **single live status**. Other documents describe intent,
contracts and history; where they disagree about current state, this document prevails.

## v0.1.1 publication and owner checks

- The [publication workflow](https://github.com/ipeidro-source/media-track-forge/actions/runs/50650863006)
  passed all tests, builds and artifact verification, but its final job reported
  `Release creation could not be verified` after creating the draft. Re-running only
  the failed job completed publication without rebuilding (11/11 jobs). The probable
  cause, delayed API visibility, is unconfirmed; [#39](https://github.com/ipeidro-source/media-track-forge/issues/39) tracks the fix.
- The owner downloaded and ran v0.1.1: build identity was correct, local operation
  succeeded and FFmpeg was detected when launched from Windows Explorer, including
  from a network location. FFmpeg was **not** detected when the executable was launched
  directly from a web browser; the cause (likely the inherited browser environment) is
  unconfirmed and relates to [#40](https://github.com/ipeidro-source/media-track-forge/issues/40).
- Full manual qualification across Windows versions, DPI settings and user environments remains pending.

## Open backlog

Open Issues: [#25](https://github.com/ipeidro-source/media-track-forge/issues/25),
[#26](https://github.com/ipeidro-source/media-track-forge/issues/26),
[#32](https://github.com/ipeidro-source/media-track-forge/issues/32),
[#37](https://github.com/ipeidro-source/media-track-forge/issues/37),
[#39](https://github.com/ipeidro-source/media-track-forge/issues/39) and
[#40](https://github.com/ipeidro-source/media-track-forge/issues/40).
GitHub Issues are authoritative; the proposed order is in the [implementation plan](implementation-plan.md).

The merged [remux contract](operation-plan-contract.md) uses v4.
Rebuild and review older plans before confirmation. Issues #18, #19, #20 and
#23 are closed. Consumer Windows 10/11 qualification remains pending.

The original UNC subtitle investigation identified a source full-packet count timeout,
not staged-output failure or JSON corruption. Owner read-only evidence: 30-second scan
timeout, then 1,006 packets in 109.797 seconds at a 120-second limit. PR-08 separates
metadata and complete-scan limits and adds bounded role-specific diagnostics. Owner
corrected-original extraction success is recorded in the [UX validation record](ux-validation.md). This is not proof
of an SMB fault or comprehensive real-share fault/recovery acceptance.

## Status terminology

**Approved** = owner decision; **Implemented** = merged code; **Automated verified** = relevant passing tests; **Owner accepted** = explicit human acceptance; **Released** = authorized public artifact. These are distinct statuses.

| Scope | Implemented evidence | Pending |
| --- | --- | --- |
| Inspection, planning, stream editing and safe remux | PR-01–PR-04 merged | End-user acceptance |
| External SRT, extraction, cancellation and progress | PR-05 merged | End-user acceptance |
| Windows CustomTkinter GUI | [PR-06](https://github.com/ipeidro-source/media-track-forge/pull/6) merged | UX-01–UX-10 and real Windows 10/11 manual verification |
| Trusted mapped/UNC file **input** | D24/ADR-039 implemented in PR-06 | Real SMB share testing (simulation is not transport evidence) |
| UNC/mapped **output** | **Not implemented; deliberately blocked** | New approved design and safe real-SMB verification |
| Windows portable packaging and tag-authorized pre-release publication | #22 and #31 merged; v0.1.0 and v0.1.1 published | Consumer Windows qualification; #39 publication robustness |
| Matroska codec expansion and external SRT encodings | #24 merged | End-user acceptance |
| FFmpeg failure diagnostics, AVI timestamp recovery, icon and build identity | #33 merged; owner accepted | Broader Windows/DPI checks |
| FFmpeg installation and update management | Not implemented; startup checks and manual winget guidance only | #40 design approval |

PR-06 reported 299 unit, 66 real-media integration and 8 native Tk scenarios. Hosted Windows Server 2025 testing is not consumer Windows 10/11 certification.

## Delivery directions and remaining gates

- MIT for application source; the packaging implementation inventories and ships actual third-party notices. Re-review runtime updates before Release.
- FFmpeg/ffprobe remain external. Packaging includes offline compatibility checks and manual winget guidance. Optional updates remain deferred; no silent installation.
- The packaging implementation provides onefile EXE and versioned onedir ZIP as verified CI review artifacts. Published pre-releases use the tag-authorized workflow (ADR-050); stable promotion and consumer acceptance remain separate owner decisions.
- Owner-approved output writing to trusted SMB/UNC/mapped destinations, **not currently supported**. A separate ADR must determine private staging, independent validation, exclusive no-overwrite publication, disconnection/recovery and durability guarantees.
- Selective transcoding, GPU and batch automation remain later phases, without implementation authorization.

## Merged changes for v0.1.1

The owner functionally accepted all four blocks in PR #33. The following issues
are closed. [PR CI](https://github.com/ipeidro-source/media-track-forge/actions/runs/50646424340)
passed all eight jobs, including Windows distributions and the extracted ZIP.

| Issue | Merged behavior |
| --- | --- |
| [#28](https://github.com/ipeidro-source/media-track-forge/issues/28) | Remux and extraction show bounded, sanitized FFmpeg failure details and support explicit copy. |
| [#27](https://github.com/ipeidro-source/media-track-forge/issues/27) | Review checks eligible AVI video before MKV remux. Timestamp generation requires confirmation and independent timing and payload validation. |
| [#30](https://github.com/ipeidro-source/media-track-forge/issues/30) | The desktop and both packaged executables use the approved anvil icon. |
| [#34](https://github.com/ipeidro-source/media-track-forge/issues/34) | The header identifies the running build. Technical results and copied reports include a source fingerprint. |

The [UX record](ux-validation.md) distinguishes three AVI cases and the
standalone executable checks from automated clipboard coverage. Manual failure
report copying, broader Windows and DPI checks and real-share qualification remain
open. See the [implementation brief](execution-recovery-and-icon.md) for
the recovery limits and [distribution contract](windows-portable-distribution.md)
for the separate publication gates.

## Source-of-truth map

Vision: [vision and scope](vision-and-scope.md); roadmap/gates: [roadmap](roadmap.md); requirements: [product requirements](product-requirements.md); architecture/model/decisions: [architecture](architecture.md), [domain model](domain-model.md), [architecture decisions](decisions/0001-0057-architecture-decisions.md); tests: [quality and testing](quality-and-testing.md); next work: [implementation plan](implementation-plan.md); risks: [risks and open questions](risks-and-open-questions.md); public contracts: [inspection contract](inspection-contract.md)–[external tracks, extraction and cancellation contract](external-tracks-extraction-and-cancellation.md); GUI: [Windows desktop UI contract](windows-desktop-ui.md); UX evidence: [UX validation record](ux-validation.md). Collaboration workflow: [AI collaboration](ai-collaboration.md). Historical per-PR notes live in merged PRs and Git history.
