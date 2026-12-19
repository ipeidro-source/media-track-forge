# 00 — Current Project Status

Snapshot: PR-08 and Windows portable packaging PR #22 are merged; current main
baseline is `c4910f3`. Functional wizard design is owner accepted. Consumer Windows
10/11 layout/DPI/keyboard/unsigned-artifact acceptance remains outstanding; no Release
is published. Packaging provides both tested CI review formats with external media tools.

The codec/SRT review branch implements explicit Matroska additions and external UTF-8,
UTF-16 BOM and explicitly selected Windows-1252/ISO-8859-1 input. Remux plan v3 binds
encoding and original/normalized content hashes; owned staging handles normalization.
See [document 20](20-CODEC-AND-SRT-COMPATIBILITY.md) and Issues #17-#20 for scope and
acceptance. Final-head hosted evidence belongs in that PR; this branch is not merged.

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
- FFmpeg/ffprobe remain external. The packaging branch adds offline compatibility checks and manual winget guidance. Optional updates remain deferred; no silent installation.
- The packaging implementation provides onefile EXE and versioned onedir ZIP as verified CI review artifacts. Consumer Windows acceptance and separate Release authorization remain gates.
- Owner-approved output writing to trusted SMB/UNC/mapped destinations, **not currently supported**. A separate ADR must determine private staging, independent validation, exclusive no-overwrite publication, disconnection/recovery and durability guarantees.
- Selective transcoding, GPU and batch automation remain later phases, without implementation authorization.

## Near-term sequence

PR-08, packaging/CI and codec/SRT implementation merged. Address open compatibility and execution-diagnostic Issues and consumer Windows manual acceptance. Complete the existing v0.1.0 pre-release using the owner-approved publication workflow and verified main CI artifacts. Network-output design remains a separate approved requirement; see the roadmap and GitHub Issues.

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
