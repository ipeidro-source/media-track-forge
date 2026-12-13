# 00 — Current Project Status

Snapshot: November 15, 2026. PR-07 documentation is merged at `e3ee5af391`.
PR-01 through PR-06 provide the implementation baseline; their historical
[five-job CI](https://github.com/ipeidro-source/media-track-forge/actions/runs/43630367616)
does not validate PR-08. No GitHub Release has been published.

PR-08 changes are on the review branch, not merged: subtitle validation diagnostics,
compatible metadata preservation with plan v2, tested compatibility additions,
failed replacement recovery and desktop refinements. Backend commit `977ea5a` passed
all five jobs in [CI 43740079375](https://github.com/ipeidro-source/media-track-forge/actions/runs/43740079375)
before GUI edits began. Final-head local/hosted evidence is recorded in
[PR #8](https://github.com/ipeidro-source/media-track-forge/pull/8); that final run is
distinct from the backend checkpoint and must pass before readiness.
See [owner audit findings](18-UX-VALIDATION.md), ADRs 041–043 and contracts 14–16.
The owner now reports successful corrected original UNC MKV extraction and selected
backend acceptance cases at cc592045 (document 18). Broader SMB fault/recovery and
consumer Windows wizard acceptance remain pending.

Owner retest at `59408c0` reproduced `EXTRACTION_PACKET_SCAN` on the original UNC
MKV/index 5. The owner's read-only result confirms the **source count** exceeded
its 30-second deadline (30.078 seconds; 1,660,724,038-byte UNC file), before the
staged-output count. A focused follow-up separates finite complete-scan limits
(default 300 seconds) from metadata probes (30), adds cancellable scans and controlled
source/output diagnostics. See contract 16 and PR #8 for final-head verification.
This is not proof of an SMB fault; owner-reported original-file success is recorded in document 18. PR stays Draft.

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

## Approved delivery directions, not yet implemented

- MIT for application-owned source. Dependency redistribution notices still require review.
- FFmpeg/ffprobe are mandatory external dependencies. Future startup availability/version/capability verification; winget `Gyan.FFmpeg` installation guidance, optional nonblocking update notices; no forced/silent installation.
- Two portable PyInstaller artifacts: **single-file `onefile` `.exe`** and **versioned `onedir` ZIP**, no installer initially. Defer packaging until UX maturity, verify Windows 10/11, third-party notices and checksums before any Release.
- Owner-approved output writing to trusted SMB/UNC/mapped destinations, **not currently supported**. A separate ADR must determine private staging, independent validation, exclusive no-overwrite publication, disconnection/recovery and durability guarantees.
- Selective transcoding, GPU and batch automation remain later phases, without implementation authorization.

## Near-term sequence

Documentation PR → owner review → interactive [UX-01–UX-10](18-UX-VALIDATION.md) → approved GUI refinement specification/PR → independently gated safe NAS output design and implementation → portable Windows packaging → G4/G5 owner acceptance and separately authorized Release. Actual PR numbers are assigned by GitHub, not reserved by a roadmap.

## Source-of-truth map

Vision: [01](01-VISION-AND-SCOPE.md); roadmap/gates: [02](02-ROADMAP.md); requirements: [03](03-MVP-REQUIREMENTS.md); architecture/model/decisions: [04](04-ARCHITECTURE.md), [05](05-DOMAIN-MODEL.md), [06](06-ARCHITECTURE-DECISIONS.md); tests: [07](07-QUALITY-AND-TESTING.md); next work: [08](08-CODEX-IMPLEMENTATION-PLAN.md); risks: [10](10-RISKS-AND-OPEN-QUESTIONS.md); public contracts: [13](13-INSPECTION-CONTRACT.md)–[16](16-EXTERNAL-TRACKS-EXTRACTION-AND-CANCELLATION.md); GUI: [17](17-WINDOWS-DESKTOP-UI.md); UX evidence: [18](18-UX-VALIDATION.md). Historical PR notes remain traceability, not a live current-state statement.

## PR-08 final desktop wizard follow-up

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
