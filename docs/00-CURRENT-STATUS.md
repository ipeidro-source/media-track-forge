# 00 — Current Project Status

Reviewed 2026-12-19 at [b1a976b](https://github.com/ipeidro-source/media-track-forge/commit/b1a976b9bebd4c2b9e5fdcbd83e79bbaffcdbd5c). PRs #22, #24, #31 and #16 are merged. [Main CI](https://github.com/ipeidro-source/media-track-forge/actions/runs/50473334261) passed. [v0.1.0](https://github.com/ipeidro-source/media-track-forge/releases/tag/v0.1.0) is published as a Windows pre-release at eb7632e. Consumer Windows 10/11 acceptance remains pending.

The merged remux baseline uses v3. #18, #19, #20 and #23 are closed. The owner confirmed additional SRT encoding interpretation and accepted the first AVI on the earlier local Block B implementation. See the [UX record](18-UX-VALIDATION.md) for the remaining acceptance boundary.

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

## Near-term sequence

**Block A accepted by the owner.** [#28](https://github.com/ipeidro-source/media-track-forge/issues/28)
adds private FFmpeg failure reports for remux and extraction in
[Draft PR #33](https://github.com/ipeidro-source/media-track-forge/pull/33).
[Hosted Block A CI](https://github.com/ipeidro-source/media-track-forge/actions/runs/50477662059)
passed at 1ce0b759. The owner reproduced the original missing-timestamp failure in the desktop app.

**Block B functionally accepted by the owner.** [#27](https://github.com/ipeidro-source/media-track-forge/issues/27)
adds Review sampling, remux v4 and independent packet and timing checks for a narrow
XviD AVI profile. The generalized implementation uses rational clocks and checks
indexed empty video slots. The second owner AVI passed both local desktop backend
runs with stereo AC3, with and without a synthetic UTF-16 SRT. The source hash
matched after independent validation and exclusive temporary local publication.
The owner confirmed subtitle integration, playback and synchronization,
including playback around the empty slot. Review detected the risk on a
third independent AVI and recovery succeeded. The first AVI passed before
generalization and is unavailable for another run. Dual-AC3 synthetic
regressions passed on the generalized code. See [owner evidence](18-UX-VALIDATION.md).
The [Block B matrix](https://github.com/ipeidro-source/media-track-forge/actions/runs/50622080747)
passed at d9a23c8a. Keep #27 open and PR #33 in draft for technical review.

**Block C functionally accepted.** [#30](https://github.com/ipeidro-source/media-track-forge/issues/30)
adds the approved anvil to the desktop and both Windows distributions.
The owner accepted the icon and visual integration in the local standalone
executable. Broader Windows and DPI qualification remains open. The published
v0.1.0 is unchanged.

**Block D functionally accepted.** [#34](https://github.com/ipeidro-source/media-track-forge/issues/34)
adds a persistent version, build kind, short checkout revision and source state.
Technical details and Copy diagnostics include the same identity and a short source
fingerprint. The owner accepted header readability, build identification and
normal operation in the local standalone executable. See the [UX record](18-UX-VALIDATION.md)
for the observed identity and verification limits. Keep PR #33 in draft and
all four issues open through final technical review and hosted verification.

Initial Block A Windows x64 verification on Python 3.12.2 passed 496 unit and CI policy
tests, 126 real-media integration tests and 22 native GUI scenarios. See the
[test strategy](07-QUALITY-AND-TESTING.md) for the invalid-input fixture and
clipboard test boundary. Local review builds passed startup and two real media
operations each in onedir, onefile and the extracted ZIP. Provenance records
uncommitted sources. These local runs do not establish hosted matrix results.

One Draft PR covers #28, #27, #30 and #34 in order. Follow the [implementation brief](21-EXECUTION-RECOVERY-AND-ICON.md). Keep #25, #26, #32 and network output separate. No release changes.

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
