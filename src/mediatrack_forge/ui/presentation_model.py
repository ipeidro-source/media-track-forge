"""Display-independent immutable editing intent and generation-safe UI orchestration."""

import os
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal, TypedDict, Unpack, cast

from mediatrack_forge.application.control import CancellationToken, ExecutionControl
from mediatrack_forge.application.execution import RemuxExecutionService
from mediatrack_forge.application.external_subtitles import ExternalSubtitleService
from mediatrack_forge.application.extraction import (
    ExtractionExecutionService,
    ExtractionPlanningService,
)
from mediatrack_forge.application.inspection import InspectionError, InspectionService
from mediatrack_forge.application.planning import OperationPlanningService
from mediatrack_forge.application.timestamp_review import TimestampReview
from mediatrack_forge.domain.execution import (
    ExecutionDiagnostic,
    ExecutionFailure,
    ExecutionRequest,
    ExecutionResult,
    ProcessConfiguration,
    ProgressEvent,
)
from mediatrack_forge.domain.extraction import ExtractionPlan
from mediatrack_forge.domain.media import MediaAsset, Stream
from mediatrack_forge.domain.planning import (
    ExternalTrack,
    MetadataIntent,
    OperationPlan,
    OutputProfile,
    StreamReference,
    TrackSelection,
)
from mediatrack_forge.domain.subtitle_import import SubtitleImportError
from mediatrack_forge.infrastructure.ffmpeg_process import FFmpegProcessRunner
from mediatrack_forge.infrastructure.ffprobe import FFprobeAdapter
from mediatrack_forge.infrastructure.planning_paths import destination_path
from mediatrack_forge.infrastructure.srt import read_srt
from mediatrack_forge.infrastructure.tool_checks import ToolReport, check_operation, check_tools
from mediatrack_forge.ui.display import timing_text
from mediatrack_forge.ui.failure_report import failure_report
from mediatrack_forge.ui.worker import Worker, WorkerReply


@dataclass(frozen=True)
class EditingIntent:
    """Immutable choices of the user before planning."""

    sources: tuple[MediaAsset, ...] = ()
    selections: tuple[TrackSelection, ...] = ()
    external_tracks: tuple[ExternalTrack, ...] = ()
    mode: Literal["Remux", "Extract"] = "Remux"
    container: str = "mkv"
    destination: str = ""
    preserve_chapters: bool = True
    extraction_target: StreamReference | None = None
    timestamp_selection: StreamReference | None = None


class IntentChanges(TypedDict, total=False):
    """Fields of ``EditingIntent`` that a change can replace."""

    sources: tuple[MediaAsset, ...]
    selections: tuple[TrackSelection, ...]
    external_tracks: tuple[ExternalTrack, ...]
    mode: Literal["Remux", "Extract"]
    container: str
    destination: str
    preserve_chapters: bool
    extraction_target: StreamReference | None


class DesktopBackend:
    """Compose existing application APIs; no window or display initialization."""

    def __init__(self, configuration: ProcessConfiguration | None = None) -> None:
        self.configuration = configuration if configuration is not None else ProcessConfiguration()
        self.tools: ToolReport | None = None
        self.timestamps = TimestampReview()
        self.inspector = InspectionService(FFprobeAdapter(self.configuration.ffprobe))

    def inspect(self, path: str) -> MediaAsset:
        """Inspect a media file with the configured time limit."""
        return self.inspector.inspect(
            path, timeout_seconds=self.configuration.probe_timeout_seconds
        )

    @staticmethod
    def destination_feedback(intent: EditingIntent, extension: str) -> str:
        """Return why a destination is not usable, or an empty text if it is."""
        try:
            path = destination_path(intent.destination)
            if path.suffix.lower() != "." + extension:
                return "The filename extension must match the selected output format."
            if os.path.lexists(path):
                return "Destination exists. Choose a new filename; overwriting is unavailable."
            if any(path == asset.source.path for asset in intent.sources):
                return "Choose a filename different from every source."
            if not path.parent.is_dir():
                return "Choose an existing local output folder."
            return ""
        except (OSError, ValueError, RuntimeError):
            return "Choose a supported local output path. Network destinations are unavailable."

    @staticmethod
    def suggest_destination(intent: EditingIntent, filename: str) -> str:
        """Return a free local path based on a file name."""
        parent = Path(intent.destination).parent if intent.destination else Path.home()
        name = Path(filename)
        for number in range(1, 101):
            candidate = parent / f"{name.stem}{'' if number == 1 else f'-{number}'}{name.suffix}"
            try:
                path = destination_path(str(candidate))
                if not os.path.lexists(path) and path.parent.is_dir():
                    return str(path)
            except (OSError, ValueError, RuntimeError):
                break
        return ""

    def import_subtitles(
        self,
        paths: tuple[str, ...],
        encodings: tuple[str | None, ...] = (),
        hashes: tuple[str | None, ...] = (),
    ) -> tuple[tuple[MediaAsset, ExternalTrack], ...]:
        """Import SRT files; an error keeps the index of the affected file."""
        imported = []
        for index, path in enumerate(paths):
            try:
                if hashes and hashes[index] is not None:
                    read_srt(Path(path), encodings[index], expected_sha256=hashes[index])
                imported.append(
                    ExternalSubtitleService(self.inspector).import_srt(
                        path,
                        timeout_seconds=self.configuration.probe_timeout_seconds,
                        encoding=encodings[index] if encodings else None,
                    )
                )
            except SubtitleImportError as error:
                error.file_index = index
                raise
        return tuple(imported)

    def plan(
        self,
        intent: EditingIntent,
        *,
        codes: frozenset[str] = frozenset(),
        revision: str | None = None,
        cancellation: CancellationToken | None = None,
    ) -> OperationPlan:
        """Return the remux or extraction plan of the current choices."""
        if not intent.sources:
            raise ValueError("Open media first.")
        if intent.mode == "Extract":
            if intent.extraction_target is None:
                raise ValueError("Select exactly one extraction target.")
            source = next(a for a in intent.sources if a.source == intent.extraction_target.source)
            return ExtractionPlanningService().plan(
                source,
                intent.extraction_target,
                intent.destination,
                acknowledged_warnings=codes,
                acknowledged_revision=revision,
            )
        plan = OperationPlanningService().plan(
            intent.sources,
            intent.selections,
            OutputProfile(intent.container, intent.destination),
            external_tracks=intent.external_tracks,
            preserve_chapters=intent.preserve_chapters,
            acknowledged_warnings=codes,
            acknowledged_revision=revision,
        )

        return self.timestamps.review(
            plan, self.configuration, cancellation, selection=intent.timestamp_selection
        )

    def inspect_tools(self) -> ToolReport:
        """Check the configured FFmpeg and ffprobe."""
        return check_tools(self.configuration.ffmpeg, self.configuration.ffprobe)

    def execute(self, request: ExecutionRequest, control: ExecutionControl) -> ExecutionResult:
        """Check the tools again and execute the confirmed request."""
        runner = None
        if self.tools is not None:
            try:
                report = self.inspect_tools()
                check_operation(request.plan, report)
                if report.ffmpeg == request.configuration.ffmpeg:
                    runner = FFmpegProcessRunner(version=report.versions[0])
            except (InspectionError, ExecutionFailure):
                return ExecutionResult(
                    "failed",
                    ("planned", "preparing", "failed"),
                    (
                        ExecutionDiagnostic(
                            "TOOL_CAPABILITY_MISSING",
                            "The required media tools or operation-specific capabilities "
                            "are unavailable. Install a compatible trusted tool build "
                            "and review again.",
                        ),
                    ),
                )
        service = (
            ExtractionExecutionService(runner=runner)
            if isinstance(request.plan, ExtractionPlan)
            else RemuxExecutionService(runner=runner, timestamps=self.timestamps)
        )
        return service.execute(request, control=control)


class DesktopController:
    """State and actions of the desktop application, independent of its widgets."""

    def __init__(self, backend: DesktopBackend | None = None, worker: Worker | None = None) -> None:
        self.backend = backend if backend is not None else DesktopBackend()
        self.worker = worker if worker is not None else Worker()
        self.intent = EditingIntent()
        self.generation = 0
        self.plan: OperationPlan | None = None
        self.reviewed_revision: str | None = None
        self.confirmed_revision: str | None = None
        self.result: ExecutionResult | None = None
        self.progress: ProgressEvent | None = None
        self.error: str | None = None
        self.status = "Open a media file to begin."
        self.close_pending = False
        self.closed = False
        self.recovery_required = False
        self.destination_feedback = ""
        self.inspection_revision = 0
        self.tools_required = False
        self.tools_ready = False
        self.startup_error_pending = False
        self.encoding_request: int | None = None
        self._subtitle_paths: tuple[str, ...] = ()
        self._subtitle_encodings: tuple[str | None, ...] = ()
        self.subtitle_preview = ""
        self._encoding_replacement: StreamReference | None = None
        self._subtitle_hashes: tuple[str | None, ...] = ()
        self._preview_encoding: str | None = None
        self._preview_hash: str | None = None
        self.review_cancellation: CancellationToken | None = None
        self._authorization: tuple[int, EditingIntent, OperationPlan, frozenset[str]] | None = None

    def invalidate(self) -> None:
        """Discard the plan, review and confirmation after a change."""
        if self.review_cancellation is not None:
            self.review_cancellation.cancel()
        if self.intent.timestamp_selection is not None:
            self.intent = replace(self.intent, timestamp_selection=None)
        self._authorization = None
        self.generation += 1
        self.plan = None
        self.reviewed_revision = None
        self.confirmed_revision = None
        self.error = None
        self.result = None
        self.progress = None
        self.destination_feedback = ""

    def _editable(self) -> None:
        if (
            self.worker.busy
            or self.closed
            or self.recovery_required
            or (self.tools_required and not self.tools_ready)
        ):
            raise ValueError("Wait for the active operation before editing.")

    def change(self, **values: Unpack[IntentChanges]) -> None:
        """Replace editing choices and discard the current review."""
        self._editable()
        self.intent = replace(self.intent, **values)
        self.invalidate()

    def _start(
        self, kind: str, task: Callable[[], object], *, control: ExecutionControl | None = None
    ) -> None:
        self.error = None
        self.progress = ProgressEvent("preparing", False)
        self.status = f"{kind.capitalize()} in progress..."
        self.worker.start(self.generation, kind, task, control=control)

    def check_startup_tools(self) -> None:
        """Check FFmpeg and ffprobe in the background; editing waits for them."""
        self._editable()
        self.tools_required = True
        self.tools_ready = False
        self._start("tools", self.backend.inspect_tools)

    def open_media(self, path: str) -> None:
        """Inspect a file in the background as the new primary source."""
        self._editable()
        self.invalidate()
        self._start("inspect", lambda: self.backend.inspect(path))

    def add_subtitles(self, paths: tuple[str, ...]) -> None:
        """Import SRT files in the background."""
        self._editable()
        if not self.intent.sources:
            raise ValueError("Open primary media before adding SRT files.")
        self.invalidate()
        self._subtitle_paths = paths
        self._subtitle_encodings = (None,) * len(paths)
        self._subtitle_hashes = (None,) * len(paths)
        self.encoding_request = None
        self._encoding_replacement = None
        self._start("subtitles", lambda: self.backend.import_subtitles(paths))

    def change_external_encoding(self, reference: StreamReference) -> None:
        """Ask again for the encoding of an imported SRT track."""
        self._editable()
        if not any(t.source == reference.source for t in self.intent.external_tracks):
            raise ValueError("Select an imported SRT track.")
        self.invalidate()
        self._encoding_replacement = reference
        self._subtitle_paths = (str(reference.source.path),)
        self._subtitle_encodings = (None,)
        self._subtitle_hashes = (None,)
        self.encoding_request = 0

    def preview_encoding(self, encoding: str) -> None:
        """Decode the pending SRT file with an encoding to show a preview."""
        self._editable()
        index = self.encoding_request
        if index is None:
            raise ValueError("No subtitle encoding decision is pending.")
        self.subtitle_preview = ""
        path = self._subtitle_paths[index]
        self._preview_encoding = encoding
        self._preview_hash = None

        def preview() -> tuple[str, str]:
            document = read_srt(Path(path), encoding)
            return (
                "\n\n".join(cue.text for cue in document.cues[:8])[:1200],
                document.source_sha256,
            )

        self._start("subtitle_preview", preview)

    def retry_encoding(self, encoding: str) -> None:
        """Import the pending SRT file with the encoding that was previewed."""
        self._editable()
        index = self.encoding_request
        if index is None:
            raise ValueError("No subtitle encoding decision is pending.")
        if self._preview_hash is None or self._preview_encoding != encoding:
            raise ValueError("Preview the selected encoding before importing.")
        choices = list(self._subtitle_encodings)
        choices[index] = encoding
        self._subtitle_encodings = tuple(choices)
        hashes = list(self._subtitle_hashes)
        hashes[index] = self._preview_hash
        self._subtitle_hashes = tuple(hashes)
        self.encoding_request = None
        self.invalidate()
        self._start(
            "subtitles",
            lambda: self.backend.import_subtitles(
                self._subtitle_paths, self._subtitle_encodings, self._subtitle_hashes
            ),
        )

    def cancel_encoding(self) -> None:
        """Cancel the pending SRT import and keep the current tracks."""
        self._editable()
        self.encoding_request = None
        self._subtitle_paths = ()
        self._subtitle_encodings = ()
        self._encoding_replacement = None
        self.error = None
        self.status = "Subtitle import cancelled; existing tracks and edits were preserved."

    def check_destination(self, extension: str) -> None:
        """Check the destination in the background."""
        self._editable()
        intent = self.intent
        self._start("destination", lambda: self.backend.destination_feedback(intent, extension))

    def suggest_destination(self, filename: str) -> None:
        """Look for a free destination in the background."""
        self._editable()
        self.invalidate()
        intent = self.intent
        self._start("suggest", lambda: self.backend.suggest_destination(intent, filename))

    def stream(self, reference: StreamReference) -> Stream:
        """Return the inspected stream of a reference."""
        return next(
            s
            for a in self.intent.sources
            if a.source == reference.source
            for s in a.streams
            if s.index == reference.index
        )

    def edit_track(
        self,
        reference: StreamReference,
        *,
        include: bool | None = None,
        metadata: MetadataIntent | None = None,
    ) -> None:
        """Change the inclusion or metadata of a track."""
        selections = tuple(
            replace(
                s,
                include=s.include if include is None else include,
                metadata=s.metadata if metadata is None else metadata,
            )
            if s.reference == reference
            else s
            for s in self.intent.selections
        )
        tracks = tuple(
            replace(t, metadata=metadata)
            if t.source == reference.source and metadata is not None
            else t
            for t in self.intent.external_tracks
        )
        self.change(selections=selections, external_tracks=tracks)

    def move(self, reference: StreamReference, direction: int) -> None:
        """Move a track one position among those of its kind."""
        self._editable()
        if direction not in (-1, 1):
            raise ValueError("Move one position within the same track kind.")
        selected = list(self.intent.selections)
        peers = [
            i
            for i, s in enumerate(selected)
            if self.stream(s.reference).kind == self.stream(reference).kind
        ]
        index = next(i for i, s in enumerate(selected) if s.reference == reference)
        target = peers.index(index) + direction
        if not 0 <= target < len(peers):
            return
        other = peers[target]
        selected[index], selected[other] = selected[other], selected[index]
        self.change(selections=tuple(selected))

    def set_discrete_metadata(
        self,
        reference: StreamReference,
        field: Literal["language", "default", "forced"],
        value: str | bool,
    ) -> None:
        """Apply one field atomically; a new default displaces same-kind peers."""
        source = self.stream(reference)
        original = (
            source.language or ""
            if field == "language"
            else bool(dict(source.disposition).get(field, 0))
        )
        selected = next(s for s in self.intent.selections if s.reference == reference)
        if field == "language":
            if not isinstance(value, str):
                raise ValueError("Language must be a code or an explicit empty value.")
            metadata = replace(selected.metadata, language=None if value == original else value)
        else:
            if not isinstance(value, bool):
                raise ValueError("Default and Forced must be Yes or No.")
            flag = None if value == original else value
            metadata = (
                replace(selected.metadata, default=flag)
                if field == "default"
                else replace(selected.metadata, forced=flag)
            )
        self._replace_metadata(
            reference,
            metadata,
            exclusive_flags=(field,) if field in ("default", "forced") and value is True else (),
        )

    def _replace_metadata(
        self,
        reference: StreamReference,
        metadata: MetadataIntent,
        *,
        exclusive_flags: tuple[str, ...],
    ) -> None:
        kind = self.stream(reference).kind
        selections = []
        for selection in self.intent.selections:
            current = selection.metadata
            if selection.reference == reference:
                current = metadata
            elif self.stream(selection.reference).kind == kind:
                for flag in exclusive_flags:
                    original = bool(dict(self.stream(selection.reference).disposition).get(flag, 0))
                    effective = getattr(current, flag)
                    if effective is True or effective is None and original:
                        value = False if original else None
                        current = (
                            replace(current, default=value)
                            if flag == "default"
                            else replace(current, forced=value)
                        )
            selections.append(replace(selection, metadata=current))
        by_source = {s.reference.source: s.metadata for s in selections}
        self.change(
            selections=tuple(selections),
            external_tracks=tuple(
                replace(t, metadata=by_source[t.source]) for t in self.intent.external_tracks
            ),
        )

    def reset_track_metadata(self, reference: StreamReference) -> None:
        """Restore the source metadata of a track."""
        self._replace_metadata(
            reference,
            MetadataIntent(),
            exclusive_flags=tuple(
                flag
                for flag in ("default", "forced")
                if dict(self.stream(reference).disposition).get(flag, 0)
            ),
        )

    def reset_all_metadata(self) -> None:
        """Restore the source metadata of every track."""
        self.change(
            selections=tuple(replace(s, metadata=MetadataIntent()) for s in self.intent.selections),
            external_tracks=tuple(
                replace(t, metadata=MetadataIntent()) for t in self.intent.external_tracks
            ),
        )

    def remove_external(self, reference: StreamReference) -> None:
        """Remove an external SRT source from the session."""
        if not any(t.source == reference.source for t in self.intent.external_tracks):
            raise ValueError("Only external SRT sources can be removed from the session.")
        self.change(
            sources=tuple(a for a in self.intent.sources if a.source != reference.source),
            selections=tuple(
                s for s in self.intent.selections if s.reference.source != reference.source
            ),
            external_tracks=tuple(
                t for t in self.intent.external_tracks if t.source != reference.source
            ),
            extraction_target=None,
        )

    @property
    def can_return(self) -> bool:
        """Expose a fresh review only after a safely cleaned matching failure."""
        return bool(
            self.result
            and self.result.state == "failed"
            and self.result.cleanup_complete
            and not self.result.published
            and self.plan
            and self.backend.timestamps.can_return(self.plan)
        )

    @property
    def recovery_offer(self) -> StreamReference | None:
        """Expose selection only after a fresh prefix or later window qualifies."""
        if self.plan is None or self.plan.revision != self.reviewed_revision:
            return None
        return next(
            (i.reference for i in self.plan.issues if i.code == "TIMESTAMP_RECOVERY_AVAILABLE"),
            None,
        )

    def return_to_review(self) -> None:
        """Discard the old decision, retaining all track and output edits."""
        if not self.can_return:
            raise ValueError("No matching failure to review.")
        self.generate_plan()

    def select_recovery(self) -> None:
        """Require a new review after the dedicated user selection."""
        self._editable()
        ref = self.recovery_offer
        if ref is None:
            raise ValueError("Timestamp recovery is unavailable.")
        self.invalidate()
        self.intent = replace(self.intent, timestamp_selection=ref)
        self._review("plan")

    def _review(
        self, kind: str, codes: frozenset[str] = frozenset(), revision: str | None = None
    ) -> None:
        """Capture immutable intent and cancel only this generation's AVI probe."""
        intent = self.intent
        if (
            intent.mode == "Remux"
            and intent.sources[0].format.name == "avi"
            and intent.container == "mkv"
        ):
            token = CancellationToken()
            self.review_cancellation = token
            self._start(
                kind,
                lambda: self.backend.plan(
                    intent, codes=codes, revision=revision, cancellation=token
                ),
            )
        elif revision is None:
            self._start(kind, lambda: self.backend.plan(intent))
        else:
            self._start(kind, lambda: self.backend.plan(intent, codes=codes, revision=revision))

    def generate_plan(self) -> None:
        """Create the plan to review in the background."""
        self._editable()
        if not self.intent.sources:
            raise ValueError("Open media before reviewing an operation.")
        if self.intent.mode == "Extract" and self.intent.extraction_target is None:
            raise ValueError("Choose one extraction target in the Media area.")
        self.invalidate()
        self._review("plan")

    def acknowledge(self, codes: frozenset[str], revision: str) -> None:
        """Accept warnings of the exact revision that was reviewed."""
        self._editable()
        if (
            self.plan is None
            or revision != self.plan.revision
            or revision != self.reviewed_revision
        ):
            raise ValueError("Review the current plan before acknowledging warnings.")
        self._review("acknowledge", codes, revision)

    @property
    def can_authorize(self) -> bool:
        """Return whether the reviewed plan can be accepted now."""
        return (
            not self.worker.busy
            and not self.closed
            and not self.recovery_required
            and self.plan is not None
            and self.plan.intrinsically_valid
            and (bool(self.plan.pending_warnings) or self.plan.execution_allowed)
            and self.reviewed_revision == self.plan.revision
            and self._authorization is None
        )

    def accept_and_execute(self) -> None:
        """One explicit user decision; acknowledgement and confirmation stay separate."""
        if not self.can_authorize or self.plan is None:
            raise ValueError("Review the current valid plan before executing.")
        plan = self.plan
        if not plan.pending_warnings:
            self.execute(plan.revision)
            return
        codes = frozenset(plan.pending_warnings)
        self._authorization = (self.generation, self.intent, plan, codes)
        try:
            self.acknowledge(plan.effective_acknowledged_warnings | codes, plan.revision)
        except Exception:
            self._authorization = None
            raise

    def start_over(self) -> None:
        """Clear the session after a finished operation with verified cleanup."""
        self._editable()
        if (
            self.result is None
            or not self.result.cleanup_complete
            or self.result.state not in ("completed", "cancelled", "failed", "timed_out")
        ):
            raise ValueError("Wait for a verified terminal result before starting over.")
        self.invalidate()
        self.backend.timestamps = TimestampReview()
        self.intent = EditingIntent()
        self.close_pending = False
        self.status = "Open a media file to begin."

    @property
    def can_execute(self) -> bool:
        """Return whether the reviewed plan can be executed now."""
        return (
            not self.worker.busy
            and not self.closed
            and not self.recovery_required
            and self.plan is not None
            and self.plan.intrinsically_valid
            and not self.plan.pending_warnings
            and self.reviewed_revision == self.plan.revision
        )

    def execute(self, confirmed_revision: str) -> None:
        """Execute the confirmed revision in the background."""
        if not self.can_execute or self.plan is None or confirmed_revision != self.plan.revision:
            raise ValueError(
                "Review the current plan, acknowledge warnings, then confirm execution."
            )
        self.confirmed_revision = confirmed_revision
        request = ExecutionRequest(
            self.plan,
            cast(str, self.reviewed_revision),
            confirmed_revision,
            self.backend.configuration,
        )
        self.result = None
        control = ExecutionControl(listener=self.worker.progress)
        self._start("execute", lambda: self.backend.execute(request, control), control=control)

    def cancel(self) -> None:
        """Cancel the review or request the cancellation of the active operation."""
        self._authorization = None
        if self.review_cancellation is not None:
            self.invalidate()
            self.status = "Review cancelled. Return to Operation to review again."
        elif self.worker.cancel():
            self.status = "Cancelling; waiting for safe backend termination..."
        elif self.worker.busy:
            self.status = "Waiting for the current step; publication may already be committed."

    def apply(self, reply: WorkerReply) -> None:
        """Apply a background reply; replies of an older state are ignored."""
        if self.closed or reply.generation != self.generation:
            return
        if reply.error is not None:
            if reply.kind == "subtitles" and reply.error_code == "SRT_ENCODING_REQUIRED":
                self.encoding_request = reply.error_index
            if reply.kind == "tools":
                self.startup_error_pending = True
            self._authorization = None
            if reply.kind == "execute":
                self.recovery_required = True
            self.error = reply.error
            self.progress = ProgressEvent("failed", False, terminal=True)
            self.status = reply.error
            if self.recovery_required:
                self.status += " Termination/cleanup is unverified; keep recovery details visible."
            return
        if reply.kind == "tools":
            report = cast(ToolReport, reply.value)
            self.backend.tools = report
            self.backend.configuration = replace(
                self.backend.configuration, ffmpeg=report.ffmpeg, ffprobe=report.ffprobe
            )
            self.backend.inspector = InspectionService(FFprobeAdapter(report.ffprobe))
            self.tools_ready = True
            self.status = "Media tools verified locally. Open media to begin."
        elif reply.kind == "subtitle_preview":
            self.subtitle_preview, self._preview_hash = cast(tuple[str, str], reply.value)
        elif reply.kind == "inspect":
            self.inspection_revision += 1
            asset = cast(MediaAsset, reply.value)
            self.intent = EditingIntent(
                sources=(asset,),
                selections=tuple(
                    TrackSelection(StreamReference(asset.source, s.index)) for s in asset.streams
                ),
            )
            self.status = "Inspected. All streams initially included; review output compatibility."
        elif reply.kind == "destination":
            self.destination_feedback = cast(str, reply.value)
            self.status = (
                self.destination_feedback
                or "New local destination available; execution will recheck it."
            )
        elif reply.kind == "suggest":
            path = cast(str, reply.value)
            if path:
                self.intent = replace(self.intent, destination=path)
                self.status = (
                    "Suggested a free filename. Review before execution; availability is rechecked."
                )
            else:
                self.status = (
                    "Choose an existing supported local output folder, then try a new filename."
                )
        elif reply.kind == "subtitles":
            imported = cast(tuple[tuple[MediaAsset, ExternalTrack], ...], reply.value)
            if self._encoding_replacement is not None:
                reference, self._encoding_replacement = self._encoding_replacement, None
                if len(imported) != 1 or imported[0][0].source != reference.source:
                    self.error = "SRT_SOURCE_CHANGED: Import the changed source again."
                    self.status = self.error
                    return
                metadata = next(
                    t.metadata for t in self.intent.external_tracks if t.source == reference.source
                )
                self.intent = replace(
                    self.intent,
                    external_tracks=tuple(
                        replace(imported[0][1], metadata=metadata)
                        if t.source == reference.source
                        else t
                        for t in self.intent.external_tracks
                    ),
                )
                self.status = "Subtitle encoding updated. Review the operation again."
                return
            known = {a.source for a in self.intent.sources}
            unique = []
            for asset, track in imported:
                if asset.source not in known:
                    unique.append((asset, track))
                    known.add(asset.source)
            skipped = len(imported) - len(unique)
            imported = tuple(unique)
            self.intent = replace(
                self.intent,
                sources=self.intent.sources + tuple(a for a, _ in imported),
                external_tracks=self.intent.external_tracks + tuple(t for _, t in imported),
                selections=self.intent.selections
                + tuple(
                    TrackSelection(StreamReference(a.source, a.streams[0].index))
                    for a, _ in imported
                ),
            )
            self.status = f"Added {len(imported)} SRT source(s)."
            if skipped:
                self.status += (
                    f" Skipped {skipped} already-present source(s); files remain untouched."
                )
        elif reply.kind in ("plan", "acknowledge"):
            plan = cast(OperationPlan, reply.value)
            authorization, self._authorization = self._authorization, None
            if reply.kind == "acknowledge" and authorization is not None:
                generation, intent, reviewed, codes = authorization
                if (
                    generation != self.generation
                    or intent != self.intent
                    or self.plan != reviewed
                    or self.reviewed_revision != reviewed.revision
                    or plan.revision != reviewed.revision
                    or plan.issues != reviewed.issues
                    or not plan.intrinsically_valid
                    or not plan.execution_allowed
                    or plan.pending_warnings
                    or plan.effective_acknowledged_warnings
                    != reviewed.effective_acknowledged_warnings | codes
                ):
                    self.invalidate()
                    self.plan = plan
                    self.reviewed_revision = plan.revision
                    self.error = (
                        "The reviewed plan or warnings changed. Review and choose Execute again."
                    )
                    self.status = self.error
                    return
                self.plan = plan
                self.reviewed_revision = plan.revision
                self.execute(reviewed.revision)
                return
            if reply.kind == "acknowledge" and self.reviewed_revision != plan.revision:
                self.invalidate()
                self.error = (
                    "The plan changed during acknowledgement. Generate and review it again."
                )
                self.status = self.error
                return
            self.plan = plan
            self.reviewed_revision = plan.revision
            self.status = (
                "Review the complete plan and its diagnostics before acknowledging or executing."
            )
        elif reply.kind == "execute":
            self.result = cast(ExecutionResult, reply.value)
            self.progress = ProgressEvent(
                self.result.state,
                self.result.state == "completed",
                100.0 if self.result.state == "completed" else None,
                terminal=True,
            )
            self.recovery_required = not self.result.cleanup_complete
            self.status = (
                f"{self.result.state.replace('_', ' ').capitalize()}. See Execution for results."
            )
            if self.can_return:
                self.status = (
                    "Return to Review to check whether missing timestamps can be generated."
                )
            self.confirmed_revision = None
            self.reviewed_revision = None
        else:
            self.error = "Unknown background operation result."
        if reply.kind != "execute":
            self.progress = None

    def poll(self) -> bool:
        """Apply pending progress and replies. Return whether something changed."""
        if self.closed:
            return False
        progress, reply = self.worker.poll()
        if progress is not None:
            self.progress = progress
        if reply is not None:
            self.review_cancellation = None
            self.apply(reply)
        return progress is not None or reply is not None

    def request_close(self, cancel_and_close: bool) -> bool:
        """Return whether the window can close now, optionally cancelling first."""
        if not cancel_and_close:
            self.close_pending = False
        if not self.worker.busy:
            if self.recovery_required:
                self.status = "Cleanup incomplete. Keep recovery details visible; inspect staging."
                return False
            self.closed = True
            return True
        if cancel_and_close:
            self.close_pending = True
            self.cancel()
        return False

    @property
    def safe_to_close(self) -> bool:
        """Return whether a pending close can finish."""
        return (
            self.close_pending
            and not self.worker.busy
            and self.error is None
            and not self.recovery_required
            and (self.result is None or self.result.cleanup_complete)
        )


def result_text(result: ExecutionResult, *, technical: bool = True) -> str:
    """Render a terminal result, keeping cleanup guidance visible in either view."""
    if result.ffmpeg_diagnostic is not None:
        return failure_report(result, technical=technical)
    lines = [
        f"Result: {result.state.replace('_', ' ')}",
        f"Published: {'yes' if result.published else 'no'}",
        f"Output: {result.destination or 'None'}",
        "Temporary cleanup: "
        + ("complete" if result.cleanup_complete else "INCOMPLETE — inspect recovery details"),
    ]
    lines.extend(f"{d.code}: {d.message}" for d in result.diagnostics)
    if not technical:
        if result.validation:
            lines.extend(
                f"{c.code}: {c.detail}" for c in result.validation.checks if c.status == "error"
            )
        if not result.cleanup_complete:
            lines.append(
                "Recovery required: inspect retained staging and verify process termination "
                "before cleanup. Do not delete unknown files."
            )
        return "\n".join(lines)
    if result.validation is not None:
        lines.append("Validation: " + ("passed" if result.validation.passed else "failed"))
        lines.extend(f"{c.status.upper()} {c.code}: {c.detail}" for c in result.validation.checks)
        lines.append(
            "Resulting streams: "
            + ", ".join(f"{k}/{c or 'unknown'}" for k, c in result.validation.expected_streams)
        )
    return "\n".join(lines)


def plan_text(plan: OperationPlan) -> str:
    """Return the technical text of a plan."""
    lines = [
        "REVIEW OPERATION",
        f"Revision: {plan.revision}",
        f"Output: {plan.destination_path or plan.output.path}",
        f"Format: {plan.output.container}",
    ]
    lines.extend(
        f"Input timing {i} ({p.policy}). {timing_text(p)}"
        + (f" Original video index {p.video_index}." if p.video_index is not None else "")
        for i, asset in enumerate(plan.sources)
        for p in plan.timestamp_policies
        if p.source == asset.source
    )
    if isinstance(plan, ExtractionPlan):
        lines.append("Input timing. Not applicable to extraction.")
    lines.extend(f"Source {i}: {a.source.path}" for i, a in enumerate(plan.sources))
    for selection in plan.selections:
        lines.append(
            f"Intent: {selection.reference.source.path.name}, "
            f"index {selection.reference.index}, "
            f"{'include' if selection.include else 'exclude'}, "
            f"metadata {selection.metadata} (None = keep original; empty text = clear)"
        )
    for s in plan.included:
        lines.append(
            f"Output {s.output_index}: input {s.input_index}, original index {s.reference.index}, "
            f"{s.source_stream.kind}/{s.source_stream.codec} → {s.target_codec} ({s.action})"
        )
        lines.append(f"  Metadata: {dict(s.output_tags)}; flags: {dict(s.output_disposition)}")
    lines.extend(
        f"Excluded: {s.reference.source.path.name}, index {s.reference.index} "
        f"({'explicit' if s.explicit else 'implicit'})"
        for s in plan.excluded
    )
    lines.extend(f"{p.category}: {p.status} — {p.detail}" for p in plan.preservation)
    if isinstance(plan, ExtractionPlan):
        lines.append("Bitstream filters: " + (", ".join(plan.bitstream_filters) or "None"))
    lines.extend(
        f"{i.severity.upper()} {i.code}: {i.message}"
        + (f" [{i.reference.source.path.name}, index {i.reference.index}]" if i.reference else "")
        + (f" Suggestion: {i.suggestion}" if i.suggestion else "")
        for i in plan.issues
    )
    return "\n".join(lines)
