"""Qualify a pure remux plan against fresh media evidence before confirmation."""

import hashlib
from dataclasses import replace

from mediatrack_forge.application.control import CancellationToken
from mediatrack_forge.application.inspection import InspectionError, snapshot_source
from mediatrack_forge.domain.execution import (
    ExecutionFailure,
    FFmpegCategory,
    FFmpegDiagnostic,
    ProcessConfiguration,
)
from mediatrack_forge.domain.planning import (
    CompatibilityIssue,
    OperationPlan,
    StreamReference,
    TimestampPolicy,
)
from mediatrack_forge.domain.timing import VideoClock, rational
from mediatrack_forge.infrastructure.avi_timestamps import sample_video, window_size
from mediatrack_forge.infrastructure.ffmpeg_arguments import build_arguments


def relevant(plan: OperationPlan) -> bool:
    """Identify an AVI remux where a timing failure warrants another Review."""
    return bool(
        plan.plan_version == 4
        and plan.sources
        and plan.sources[0].format.name == "avi"
        and plan.output.container == "mkv"
        and any(
            item.input_index == 0 and item.source_stream.kind == "video" for item in plan.included
        )
    )


def candidate(plan: OperationPlan) -> tuple[StreamReference, VideoClock] | None:
    """Find a single original video suited to the bounded clock probe."""
    if (
        not relevant(plan)
        or not plan.intrinsically_valid
        or len(plan.timestamp_policies) != 1
        or plan.timestamp_policies[0].source != plan.sources[0].source
    ):
        return None
    videos = [s for s in plan.sources[0].streams if s.kind == "video"]
    if len(videos) != 1:
        return None
    video = videos[0]
    if video.codec != "mpeg4":
        return None
    try:
        clock = VideoClock.parse(video.properties.average_frame_rate, video.properties.time_base)
    except ValueError:
        return None
    ref = StreamReference(plan.sources[0].source, video.index)
    if not any(item.reference == ref for item in plan.included):
        return None
    return ref, clock


def supported_tracks(plan: OperationPlan, ref: StreamReference) -> bool:
    """Limit generation to independently tested A/V clocks and external SRT."""
    audio = 0
    for item in plan.included:
        stream = item.source_stream
        if item.input_index != 0:
            if stream.kind != "subtitle" or not any(
                t.source == item.reference.source for t in plan.external_tracks
            ):
                return False
        elif stream.kind == "audio":
            audio += 1
            props = stream.properties
            if (
                stream.codec != "ac3"
                or not props.channels
                or props.channels < 1
                or not props.sample_rate_hz
                or props.sample_rate_hz < 1
            ):
                return False
            try:
                tick = rational(props.time_base)
            except ValueError:
                return False
            if (1536 / (props.sample_rate_hz * tick)).denominator != 1:
                return False
        elif item.reference != ref:
            return False
    return audio <= 2


def _intent_revision(plan: OperationPlan) -> str:
    """Bind edits and snapshots independently of the assessment being refreshed."""
    return replace(
        plan,
        timestamp_policies=tuple(TimestampPolicy(p.source) for p in plan.timestamp_policies),
        issues=tuple(
            i
            for i in plan.issues
            if i.code not in ("TIMESTAMP_SAMPLE_INCONCLUSIVE", "TIMESTAMP_RISK_UNVERIFIED")
        ),
        arguments=None,
    ).revision


class TimestampReview:
    """Remember only the last safely terminated matching job in this application session."""

    def __init__(self) -> None:
        """Start without authority for a late selection."""
        self._failed: str | None = None
        self._intent: str | None = None
        self._fatal = False
        self._prefix: str | None = None

    def finish(self, plan: OperationPlan, failure: FFmpegDiagnostic | None) -> None:
        """Remember a cleaned failure for navigation. Only a fatal write can support selection."""
        self._failed = self._intent = self._prefix = None
        self._fatal = False
        if (
            failure
            and failure.category == FFmpegCategory.MISSING_TIMESTAMPS
            and failure.return_code not in (0, None)
            and not plan.recovering
            and relevant(plan)
        ):
            self._failed = plan.revision
            self._intent = _intent_revision(plan)
            self._fatal = failure.unknown_timestamp_write
            if plan.timestamp_policies and plan.timestamp_policies[0].sample == "clean":
                self._prefix = plan.timestamp_policies[0].evidence_sha256

    def can_return(self, plan: OperationPlan) -> bool:
        """Permit navigation for this exact failed preserve job regardless of sample status."""
        return self._failed is not None and self._failed == plan.revision

    def matches(self, plan: OperationPlan) -> bool:
        """Require fatal write evidence and unchanged intent before a later-window probe."""
        return (
            self._fatal
            and self._intent == _intent_revision(plan)
            and (self._prefix is None or self._prefix == plan.timestamp_policies[0].evidence_sha256)
        )

    def review(
        self,
        plan: OperationPlan,
        config: ProcessConfiguration,
        cancellation: CancellationToken | None = None,
        *,
        selection: StreamReference | None = None,
    ) -> OperationPlan:
        """Recreate policy and warning from source evidence, never proposed arguments."""
        target = candidate(plan)
        retry = self._intent is not None and self._intent == _intent_revision(plan)
        if target is None:
            if selection is not None:
                raise ExecutionFailure("INVALID_PLAN")
            if retry:
                return self._blocked(plan)
            return plan
        ref, clock = target
        policy = sample_video(
            ref, clock, config.ffprobe, config.probe_timeout_seconds, cancellation
        )
        if policy.sample != "inconclusive" and not supported_tracks(plan, ref):
            policy = replace(policy, policy="preserve", reason=None, sample="unsupported")
        baseline = replace(plan, timestamp_policies=(policy,), arguments=None)
        issues = list(plan.issues)
        if retry:
            qualified = self._reassess(baseline, ref, clock, config, cancellation)
            if qualified is None:
                if selection is not None:
                    raise ExecutionFailure("INVALID_PLAN")
                return self._blocked(baseline)
            if selection == ref:
                policy = replace(qualified, reason="late_selection")
            else:
                policy = replace(qualified, policy="preserve", reason=None)
                issues.append(
                    CompatibilityIssue(
                        "TIMESTAMP_RECOVERY_AVAILABLE",
                        "error",
                        "Fresh inspection confirmed missing video timestamps. "
                        "Choose Generate missing timestamps to review recovery.",
                        reference=ref,
                    )
                )
        if selection is not None and policy.reason != "late_selection":
            raise ExecutionFailure("INVALID_PLAN")
        try:
            if snapshot_source(ref.source.path) != ref.source:
                raise ExecutionFailure("CHANGED_INPUT")
        except InspectionError as exc:
            raise ExecutionFailure("CHANGED_INPUT") from exc
        if policy.missing_pts and policy.sample in ("unsupported", "inconclusive"):
            issues.append(
                CompatibilityIssue(
                    "TIMESTAMP_RISK_UNVERIFIED",
                    "warning",
                    "Missing video timestamps detected. Recovery cannot be verified for this "
                    "selection. Preserving timestamps may cause remux to fail.",
                    reference=ref,
                )
            )
        elif policy.sample == "inconclusive":
            issues.append(
                CompatibilityIssue(
                    "TIMESTAMP_SAMPLE_INCONCLUSIVE",
                    "warning",
                    "Video timing inspection was inconclusive. Timestamps will be preserved. "
                    "Remux may fail.",
                    reference=ref,
                )
            )
        if policy.policy == "generate_missing_pts":
            issues.append(
                CompatibilityIssue(
                    "TIMESTAMP_RECOVERY_REQUESTED",
                    "warning",
                    "Some video timestamps are missing. FFmpeg will reconstruct them "
                    "where possible. Timing may change. The output must pass independent "
                    "validation before publication.",
                    reference=ref,
                )
            )
        result = replace(baseline, timestamp_policies=(policy,), issues=tuple(issues))
        if result.intrinsically_valid and not result.pending_warnings:
            result = replace(result, arguments=build_arguments(result))
        return result

    def _reassess(
        self,
        baseline: OperationPlan,
        ref: StreamReference,
        clock: VideoClock,
        config: ProcessConfiguration,
        cancellation: CancellationToken | None,
    ) -> TimestampPolicy | None:
        """Prefer new direct proof. A later seek also needs the trusted fatal write."""
        prefix = baseline.timestamp_policies[0]
        if prefix.sample == "qualified":
            return prefix
        if (
            prefix.sample != "clean"
            or not prefix.evidence_sha256
            or not self.matches(baseline)
            or prefix.video_slots is None
            or prefix.video_slots < 2 * window_size(clock)
        ):
            return None
        later = sample_video(
            ref,
            clock,
            config.ffprobe,
            config.probe_timeout_seconds,
            cancellation,
            late=True,
            slots=prefix.video_slots,
        )
        if later.sample != "qualified" or not later.evidence_sha256:
            return None
        evidence = hashlib.sha256((prefix.evidence_sha256 + later.evidence_sha256).encode("ascii"))
        return replace(later, evidence_sha256=evidence.hexdigest())

    @staticmethod
    def _blocked(plan: OperationPlan) -> OperationPlan:
        """Explain an unavailable recovery without authorizing the failed operation again."""
        issue = CompatibilityIssue(
            "TIMESTAMP_RECOVERY_UNVERIFIED",
            "error",
            "Recovery could not be verified. Check timing details or choose another source.",
        )
        return replace(plan, issues=(*plan.issues, issue), arguments=None)
