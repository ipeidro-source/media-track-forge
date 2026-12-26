"""Confirmed remux orchestration: regenerate, stage, run, validate, recheck, publish."""

import math
import os
from pathlib import Path

from mediatrack_forge.application.control import ExecutionControl
from mediatrack_forge.application.execution_ports import (
    Inspector,
    OutputValidator,
    OwnedStage,
    ProcessRunner,
    StagingStore,
)
from mediatrack_forge.application.external_subtitles import ExternalSubtitleService
from mediatrack_forge.application.inspection import (
    ExecutableError,
    InspectionError,
    InspectionService,
)
from mediatrack_forge.application.planning import OperationPlanningService
from mediatrack_forge.application.timestamp_review import TimestampReview
from mediatrack_forge.domain.execution import (
    ExecutionDiagnostic,
    ExecutionFailure,
    ExecutionRequest,
    ExecutionResult,
    ExecutionState,
    FFmpegDiagnostic,
    ValidationReport,
)
from mediatrack_forge.domain.planning import OperationPlan, StreamReference
from mediatrack_forge.domain.subtitle_import import SRT_MESSAGES, SubtitleImportError
from mediatrack_forge.infrastructure.ffmpeg_arguments import build_arguments
from mediatrack_forge.infrastructure.ffmpeg_process import FFmpegProcessRunner, discover_ffmpeg
from mediatrack_forge.infrastructure.ffprobe import FFprobeAdapter
from mediatrack_forge.infrastructure.output_validation import (
    FFprobeOutputValidator,
    stream_duration,
)
from mediatrack_forge.infrastructure.srt import read_srt
from mediatrack_forge.infrastructure.staging import PrivateStagingStore

MESSAGES = {
    **SRT_MESSAGES,
    "INVALID_PLAN": "The plan is stale or invalid; regenerate, review and confirm it again.",
    "UNCONFIRMED_PLAN": "Explicit confirmation must match the exact reviewed plan revision.",
    "CHANGED_INPUT": "An input changed or is unavailable; inspect and review it again.",
    "INVALID_TIMEOUT": "Execution and probe timeouts must be finite positive seconds.",
    "EXTERNAL_IMPORT_DEFERRED": "External track execution/import is not available yet.",
    "INVALID_DESTINATION": "Choose a free local destination in an existing directory.",
    "MISSING_EXECUTABLE": "Install trusted FFmpeg/ffprobe executables or select their paths.",
    "PROCESS_LAUNCH_FAILED": "FFmpeg could not be launched; check the executable configuration.",
    "PROCESS_CONTAINMENT_FAILED": "Process containment failed; safe cleanup is unverified.",
    "PROCESS_TIMEOUT": "FFmpeg exceeded its timeout and the managed process was stopped.",
    "PROCESS_TERMINATION_FAILED": "Termination is unverified; output was not published.",
    "PROCESS_OUTPUT_LIMIT": "FFmpeg diagnostics exceeded the capture safety limit.",
    "FFMPEG_FAILED": "FFmpeg processing failed; no output was published.",
    "PROCESS_FAILED": "Managed processing failed; no output was published.",
    "OUTPUT_VALIDATION_FAILED": "The staged output did not pass independent validation.",
    "DESTINATION_COLLISION": "The destination already exists; it was not overwritten.",
    "PUBLICATION_UNSUPPORTED": "This filesystem does not support exclusive hard-link publication.",
    "PUBLICATION_FAILED": "Exclusive publication failed; no unsafe fallback was attempted.",
    "STAGING_FAILED": "Private staging could not be allocated in the destination directory.",
    "STAGING_OWNERSHIP_LOST": "Staging ownership changed; foreign artifacts will not be deleted.",
    "TEMPORARY_CLEANUP_FAILED": "Temporary cleanup is incomplete; inspect staging privately.",
    "CLEANUP_UNSAFE": "Process termination is unverified; active staging was retained for safety.",
    "EXECUTION_FAILED": "Execution failed unexpectedly; no unvalidated output was published.",
    "PROCESS_CANCELLED": "Cancellation stopped this operation before publication.",
    "INVALID_EXTERNAL_SRT": "External subtitles require valid UTF-8 SRT and valid cue timing.",
}


class RemuxExecutionService:
    """Run a confirmed plan: stage, process, validate, publish and clean up."""

    def __init__(
        self,
        *,
        inspector: Inspector | None = None,
        runner: ProcessRunner | None = None,
        staging: StagingStore | None = None,
        validator: OutputValidator | None = None,
        timestamps: TimestampReview | None = None,
    ) -> None:
        self._inspector = inspector
        self._runner = runner if runner is not None else FFmpegProcessRunner()
        self._staging = staging if staging is not None else PrivateStagingStore()
        self._validator = validator
        self._timestamps = timestamps or TimestampReview()

    def _regenerate(
        self, request: ExecutionRequest, inspector: Inspector, control: ExecutionControl
    ) -> OperationPlan:
        """Reinspect source snapshots and rebuild all material policy evidence."""
        supplied = request.plan
        if (
            request.confirmed_revision is None
            or request.confirmed_revision != request.reviewed_revision
        ):
            raise ExecutionFailure("UNCONFIRMED_PLAN")
        if supplied.plan_version != 4 or supplied.revision != request.reviewed_revision:
            raise ExecutionFailure("INVALID_PLAN")
        try:
            fresh = tuple(
                inspector.inspect(
                    asset.source.path, timeout_seconds=request.configuration.probe_timeout_seconds
                )
                for asset in supplied.sources
            )
        except ExecutableError as exc:
            raise ExecutionFailure("MISSING_EXECUTABLE") from exc
        except InspectionError as exc:
            raise ExecutionFailure("CHANGED_INPUT") from exc
        if fresh != supplied.sources:
            raise ExecutionFailure("CHANGED_INPUT")
        external_sources = {track.source for track in supplied.external_tracks}
        for track in supplied.external_tracks:
            read_srt(track.source.path, track.encoding, expected_sha256=track.source_sha256)
            imported, validated = ExternalSubtitleService(inspector).import_srt(
                track.source.path,
                track.metadata,
                timeout_seconds=request.configuration.probe_timeout_seconds,
                encoding=track.encoding,
            )
            if validated != track or imported not in fresh or imported == fresh[0]:
                raise SubtitleImportError("SRT_SOURCE_CHANGED")
        for asset in fresh:
            if asset.source not in external_sources and not any(
                stream.kind == "video" for stream in asset.streams
            ):
                raise ExecutionFailure("EXTERNAL_IMPORT_DEFERRED")
        if not fresh or not any(
            item.include
            and item.reference.source == fresh[0].source
            and any(s.index == item.reference.index and s.kind == "video" for s in fresh[0].streams)
            for item in supplied.selections
        ):
            raise ExecutionFailure("INVALID_PLAN")
        regenerated = OperationPlanningService().plan(
            fresh,
            supplied.selections,
            supplied.output,
            external_tracks=supplied.external_tracks,
            preserve_chapters=supplied.preserve_chapters,
            acknowledged_warnings=supplied.acknowledged_warnings,
            acknowledged_revision=supplied.acknowledged_revision,
        )
        selection = next(
            (
                StreamReference(p.source, p.video_index)
                for p in supplied.timestamp_policies
                if p.reason == "late_selection" and p.video_index is not None
            ),
            None,
        )
        regenerated = self._timestamps.review(
            regenerated, request.configuration, control.cancellation, selection=selection
        )
        if (
            (
                (
                    regenerated.recovering
                    or any(
                        arg.startswith("-fflags") or "genpts" in arg
                        for arg in supplied.arguments or ()
                    )
                )
                and supplied.arguments != regenerated.arguments
            )
            or regenerated.revision != request.reviewed_revision
            or not regenerated.intrinsically_valid
            or regenerated.pending_warnings
        ):
            if any(issue.code == "DESTINATION_EXISTS" for issue in regenerated.issues):
                raise ExecutionFailure("DESTINATION_COLLISION")
            if any(
                issue.code in ("SOURCE_CHANGED", "INVALID_SOURCE") for issue in regenerated.issues
            ):
                raise ExecutionFailure("CHANGED_INPUT")
            raise ExecutionFailure("INVALID_PLAN")
        return regenerated

    @staticmethod
    def _arguments(plan: OperationPlan) -> tuple[str, ...]:
        return build_arguments(plan)

    def _validator_for(
        self, request: ExecutionRequest, control: ExecutionControl | None = None
    ) -> OutputValidator:
        return (
            self._validator
            if self._validator is not None
            else FFprobeOutputValidator(
                request.configuration.ffprobe,
                request.configuration.packet_scan_timeout_seconds,
                control.cancellation if control is not None else None,
            )
        )

    def execute(
        self, request: ExecutionRequest, *, control: ExecutionControl | None = None
    ) -> ExecutionResult:
        """Execute the exact reviewed revision and return its final state.

        Controlled failures are part of the result, including the state of the cleanup.
        """
        control = control if control is not None else ExecutionControl()
        history: list[ExecutionState] = ["planned"]
        diagnostics: list[ExecutionDiagnostic] = []
        ffmpeg_diagnostic: FFmpegDiagnostic | None = None
        stage: OwnedStage | None = None
        validation: ValidationReport | None = None
        destination: Path | None = None
        published = False
        safe_cleanup = True
        cleanup_complete = True
        try:
            control.emit("preparing")
            control.cancellation.check()
            config = request.configuration
            if any(
                not math.isfinite(value) or value <= 0
                for value in (
                    config.timeout_seconds,
                    config.probe_timeout_seconds,
                    config.packet_scan_timeout_seconds,
                )
            ):
                raise ExecutionFailure("INVALID_TIMEOUT")
            inspector = (
                self._inspector
                if self._inspector is not None
                else InspectionService(FFprobeAdapter(config.ffprobe))
            )
            plan = self._regenerate(request, inspector, control)
            durations = [
                stream_duration(s.source_stream)
                for s in plan.included
                if s.source_stream.kind in ("video", "audio")
            ]
            control.expected_seconds = (
                max(d for d in durations if d is not None)
                if durations and all(d is not None for d in durations)
                else None
            )
            destination = plan.destination_path
            if destination is None or not destination.parent.is_dir():
                raise ExecutionFailure("INVALID_DESTINATION")
            executable = discover_ffmpeg(config.ffmpeg)
            control.cancellation.check()
            stage = self._staging.allocate(destination)
            stage.verify()
            # Regenerate fresh arguments; never consume supplied plan.arguments.
            arguments = list(self._arguments(plan))
            # Only original input slots generated by the trusted planner can be replaced.
            for track in plan.external_tracks:
                document = read_srt(track.source.path, track.encoding)
                if (
                    document.source != track.source
                    or document.source_sha256 != track.source_sha256
                    or document.normalized_sha256 != track.normalized_sha256
                ):
                    raise SubtitleImportError("SRT_SOURCE_CHANGED")
                normalized = stage.add_input(document.normalized)
                for position, argument in enumerate(arguments[:-1]):
                    if argument == "-i" and arguments[position + 1] == str(track.source.path):
                        arguments[position + 1] = str(normalized)
            if arguments[-1] != str(destination) or arguments[4] != "-n":
                raise ExecutionFailure("INVALID_PLAN")
            arguments[0] = executable
            arguments[-1] = str(stage.path)
            # Only our exclusively reserved private staging file may be truncated.
            arguments[4] = "-y"
            control.cancellation.check()
            history.append("running")
            control.emit("running")
            safe_cleanup = False  # An adapter must prove the process can no longer write.
            if isinstance(self._runner, FFmpegProcessRunner):
                arguments[5:5] = ["-progress", "pipe:1", "-nostats"]
                outcome = self._runner.run_controlled(
                    tuple(arguments), config.timeout_seconds, control
                )
            else:
                outcome = self._runner.run(tuple(arguments), config.timeout_seconds)
            safe_cleanup = outcome.safe_to_cleanup
            if not safe_cleanup:
                raise ExecutionFailure("PROCESS_TERMINATION_FAILED")
            control.cancellation.check()
            if outcome.error_code is not None or outcome.return_code != 0:
                code = outcome.error_code or "FFMPEG_FAILED"
                if code == "FFMPEG_FAILED":
                    ffmpeg_diagnostic = outcome.ffmpeg_diagnostic or FFmpegDiagnostic(
                        outcome.return_code
                    )
                raise ExecutionFailure(code)
            stage.verify()
            history.append("validating")
            control.emit("validating")
            control.cancellation.check()
            validation = self._validator_for(request, control).validate(
                plan, stage.path, inspector, config.probe_timeout_seconds
            )
            control.cancellation.check()
            if not validation.passed:
                raise ExecutionFailure("OUTPUT_VALIDATION_FAILED")
            stage.verify()
            stage.flush()
            # Reinspect/rebuild again after output validation, before the final link.
            self._regenerate(request, inspector, control)
            if os.path.lexists(destination):
                raise ExecutionFailure("DESTINATION_COLLISION")
            history.append("publishing")
            control.emit("publishing")
            control.cancellation.publish(lambda: stage.publish(destination))
            published = True
        except ExecutionFailure as exc:
            diagnostics.append(
                ExecutionDiagnostic(exc.code, MESSAGES.get(exc.code, MESSAGES["EXECUTION_FAILED"]))
            )
        except Exception:
            diagnostics.append(
                ExecutionDiagnostic("EXECUTION_FAILED", MESSAGES["EXECUTION_FAILED"])
            )
        finally:
            if stage is not None:
                if safe_cleanup:
                    try:
                        stage.cleanup()
                    except Exception:
                        cleanup_complete = False
                        diagnostics.append(
                            ExecutionDiagnostic(
                                "TEMPORARY_CLEANUP_FAILED", MESSAGES["TEMPORARY_CLEANUP_FAILED"]
                            )
                        )
                else:
                    cleanup_complete = False
                    try:
                        stage.release()
                    except Exception:
                        pass  # CLEANUP_UNSAFE already reports incomplete resource/artifact cleanup.
                    diagnostics.append(
                        ExecutionDiagnostic("CLEANUP_UNSAFE", MESSAGES["CLEANUP_UNSAFE"])
                    )
        if published and not diagnostics:
            history.append("completed")
        elif any(item.code == "PROCESS_TIMEOUT" for item in diagnostics):
            history.append("timed_out")
        elif safe_cleanup and any(item.code == "PROCESS_CANCELLED" for item in diagnostics):
            history.extend(("cancelling", "cancelled"))
            control.emit("cancelling")
        else:
            history.append("failed")
        self._timestamps.finish(
            request.plan, ffmpeg_diagnostic if cleanup_complete and not published else None
        )
        control.emit(history[-1])
        if control.callback_failed:
            diagnostics.append(
                ExecutionDiagnostic(
                    "PROGRESS_LISTENER_FAILED",
                    "Progress listener failed and was disabled; safety checks continued.",
                )
            )
        return ExecutionResult(
            history[-1],
            tuple(history),
            tuple(diagnostics),
            validation,
            destination if published else None,
            published,
            cleanup_complete,
            ffmpeg_diagnostic,
        )
