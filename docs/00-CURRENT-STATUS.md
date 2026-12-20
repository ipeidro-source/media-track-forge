# 00 — Current Project Status

**2026-12-20 · Preparing [v0.1.1](releases/v0.1.1.md) as a Windows x64 pre-release.**
[PR #33](https://github.com/ipeidro-source/media-track-forge/pull/33) merged at
[05a3972](https://github.com/ipeidro-source/media-track-forge/commit/05a397260f6dec7cefc64693621e1c305933c342).
[Main CI](https://github.com/ipeidro-source/media-track-forge/actions/runs/50647717095)
passed for that commit before the version bump.
[v0.1.0](https://github.com/ipeidro-source/media-track-forge/releases/tag/v0.1.0)
remains the published pre-release. The v0.1.1 preparation creates no tag or Release.

The merged [remux contract](14-OPERATION-PLAN-CONTRACT.md) uses v4.
Rebuild and review older plans before confirmation. Issues #18, #19, #20 and
#23 are closed. Consumer Windows 10/11 qualification remains pending.

The original UNC subtitle investigation identified a source full-packet count timeout,
not staged-output failure or JSON corruption. Owner read-only evidence: 30-second scan
timeout, then 1,006 packets in 109.797 seconds at a 120-second limit. PR-08 separates
metadata and complete-scan limits and adds bounded role-specific diagnostics. Owner
corrected-original extraction success is recorded in document 18. This is not proof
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

PR-06 reported 299 unit, 66 real-media integration and 8 native Tk scenarios. Hosted Windows Server 2025 testing is not consumer Windows 10/11 certification.

## Delivery directions and remaining gates

- MIT for application source; the packaging implementation inventories and ships actual third-party notices. Re-review runtime updates before Release.
- FFmpeg/ffprobe remain external. Packaging includes offline compatibility checks and manual winget guidance. Optional updates remain deferred; no silent installation.
- The packaging implementation provides onefile EXE and versioned onedir ZIP as verified CI review artifacts. Consumer acceptance and future release authorization remain separate.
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

The [UX record](18-UX-VALIDATION.md) distinguishes three AVI cases and the
standalone executable checks from automated clipboard coverage. Manual failure
report copying, broader Windows and DPI checks and real-share qualification remain
open. See the [implementation brief](21-EXECUTION-RECOVERY-AND-ICON.md) for
the recovery limits and [distribution contract](19-WINDOWS-PORTABLE-DISTRIBUTION.md)
for the separate publication gates.

## Source-of-truth map

Vision: [01](01-VISION-AND-SCOPE.md); roadmap/gates: [02](02-ROADMAP.md); requirements: [03](03-MVP-REQUIREMENTS.md); architecture/model/decisions: [04](04-ARCHITECTURE.md), [05](05-DOMAIN-MODEL.md), [06](06-ARCHITECTURE-DECISIONS.md); tests: [07](07-QUALITY-AND-TESTING.md); next work: [08](08-CODEX-IMPLEMENTATION-PLAN.md); risks: [10](10-RISKS-AND-OPEN-QUESTIONS.md); public contracts: [13](13-INSPECTION-CONTRACT.md)–[16](16-EXTERNAL-TRACKS-EXTRACTION-AND-CANCELLATION.md); GUI: [17](17-WINDOWS-DESKTOP-UI.md); UX evidence: [18](18-UX-VALIDATION.md). Historical PR notes remain traceability, not a live current-state statement.

## Historical PR-08 review-branch follow-ups

These entries describe checkpoints before PR-08 merged. Draft/readiness wording
below is historical; the current snapshot above prevails.

### Final desktop wizard follow-up

The owner approved replacing three tabs with five sequential steps and one explicit
final execution decision. The PR-08 review branch implements Media, Metadata,
Operation, automatic Review and Execution using the existing controller/backend.
ADRs 036/044 and document 17 define the revised interaction; no validation policy,
compatibility matrix, process/staging/publication or network-output rule is changed.
Local/native/hosted evidence for the final head belongs in Draft PR #8. This new UX
still requires owner review; selected backend manual acceptance is recorded in document 18.

## December 13 PR-08 review follow-up

Owner review broadly accepts Media, Review and Execution. The local follow-up refines
Metadata immediacy/default/reset semantics and splits Operation into visible Remux and
Extract modes, preserving backend and revision-bound execution behavior. Documents 17/18
and ADR-044 describe the scope. Local validation evidence belongs in the work report;
no new hosted CI evidence is claimed until publication is authorized. PR #8 remains Draft.

## Track table and disposition continuation

The next local PR-08 follow-up preserves ab131bb and shares grouped table presentation
across Metadata/Remux/Extract with stable Operation geometry. Default uses Set as default
under the existing optional/at-most-one contract. Forced transfers are exclusive per kind,
with a planner conflict error for included streams; zero remains valid. ADR-045 and
contracts 14/17 describe the behavior. Existing revisions, worker/cancellation and validated
extraction protections remain. No new hosted CI evidence is claimed for unpublished work.
