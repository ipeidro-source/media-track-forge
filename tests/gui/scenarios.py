"""Explicit native-display tests; never silently skipped when invoked."""

import gc
import hashlib
import json
import shutil
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from mediatrack_forge.application.control import CancellationToken, ExecutionControl
from mediatrack_forge.application.inspection import InvalidInputError, snapshot_source
from mediatrack_forge.build_identity import BuildIdentity
from mediatrack_forge.domain.execution import ExecutionRequest, ExecutionResult
from mediatrack_forge.domain.media import MediaAsset
from mediatrack_forge.domain.planning import MetadataIntent, StreamReference, TimestampPolicy
from mediatrack_forge.domain.timing import VideoClock
from mediatrack_forge.infrastructure.ffmpeg_diagnostics import diagnose_failure
from mediatrack_forge.infrastructure.ffprobe_json import parse_response
from mediatrack_forge.infrastructure.subprocess_options import quiet_creation_flags
from mediatrack_forge.infrastructure.tool_checks import ToolCheckError
from mediatrack_forge.ui.language_dialog import LanguageDialog
from mediatrack_forge.ui.presentation_model import DesktopBackend, DesktopController
from mediatrack_forge.ui.window import DesktopWindow
from mediatrack_forge.ui.wizard import Step


def test_native_application_icon(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from mediatrack_forge.ui.windows_icon import verify_native_identity

    monkeypatch.chdir(tmp_path)
    window = DesktopWindow()
    try:
        window.root.update()
        window.root.after(350, window.root.quit)
        window.root.mainloop()
        verify_native_identity(window.root)
    finally:
        window.destroy()


@pytest.mark.parametrize("state", ["clean", "dirty", "unknown"])
def test_native_build_identity(state: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from mediatrack_forge import __version__

    calls = []

    def git(root: Path, *args: str) -> bytes:
        calls.append(args[0])
        if state == "unknown":
            raise FileNotFoundError("private")
        if args[0] == "rev-parse":
            return b"abcdef12" * 5
        if args[0] == "status":
            return b" M private" if state == "dirty" else b""
        return b"pyproject.toml\0"

    monkeypatch.setattr("mediatrack_forge.build_identity._git", git)
    window = DesktopWindow()
    try:
        before = list(calls)
        window.root.update()
        window._refresh()
        window.root.update()
        source = "source unknown" if state == "unknown" else f"abcdef12 · {state}"
        assert window.build_label.winfo_viewable()
        assert window.build_label.cget("text") == f"v{__version__} · Development · {source}"
        assert before == calls and calls.count("rev-parse") == 1
    finally:
        window.destroy()


def test_native_frozen_smoke_initializes_before_arming_shutdown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import customtkinter as ctk

    from mediatrack_forge.ui.packaged_smoke import run_smoke

    original = ctk.CTk.mainloop

    def delayed_mainloop(root: Any) -> None:
        time.sleep(0.2)  # Make the shutdown timer due before CTk.mainloop initialization.
        original(root)

    monkeypatch.setattr(ctk.CTk, "mainloop", delayed_mainloop)
    build = BuildIdentity(True, "a" * 40, False, "b" * 12)
    monkeypatch.setattr("mediatrack_forge.ui.window.startup_identity", lambda: build)
    report = tmp_path / "report.json"
    request = tmp_path / "request.json"
    request.write_text(json.dumps({"mode": "startup", "report": str(report)}), encoding="utf-8")
    assert run_smoke(str(request)) == 0
    assert json.loads(report.read_text()) == {
        "status": "ok",
        "gui_event": True,
        "normal_shutdown": True,
        "mode": "startup",
        "build": build.details,
        "console_policy_verified": True,
        "console_subprocesses": 0,
    }


def spin_encoding(window: DesktopWindow, predicate: Callable[[], bool]) -> None:
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        window.root.update()
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError("Encoding dialog did not reach the expected controlled state.")


def test_native_automatic_srt_encodings(
    window: DesktopWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    open_fake(window, monkeypatch)
    advance_to_operation(window)
    text = "1\n00:00:00,000 --> 00:00:00,200\nSynthetic caf\u00e9\n"
    paths = []
    for number, encoding in enumerate(("utf-8-sig", "utf-16")):
        path = tmp_path / f"subtitle-{number}.srt"
        path.write_bytes(text.encode(encoding))
        paths.append(str(path))
    window.controller.add_subtitles(tuple(paths))
    pump(window)
    assert len(window.controller.intent.external_tracks) == 2
    assert window._encoding_dialog is None
    assert not window.controller.error


def test_native_encoding_preview_retry_and_cancel(
    window: DesktopWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    open_fake(window, monkeypatch)
    advance_to_operation(window)
    existing = tmp_path / "existing.srt"
    existing.write_text(
        "1\n00:00:00,000 --> 00:00:00,200\nExisting synthetic subtitle\n", encoding="utf-8"
    )
    window.controller.add_subtitles((str(existing),))
    pump(window)
    before = window.controller.intent
    path = tmp_path / "legacy.srt"
    path.write_bytes(
        "1\n00:00:00,000 --> 00:00:00,200\nSynthetic \u20ac caf\u00e9\n".encode("cp1252")
    )
    window.controller.add_subtitles((str(path),))
    spin_encoding(
        window, lambda: window._encoding_dialog is not None and window._encoding_dialog.valid
    )
    dialog = window._encoding_dialog
    assert dialog is not None
    assert "\u20ac caf\u00e9" in dialog.preview_box.get("1.0", "end")
    dialog.encoding.set("iso-8859-1")
    dialog.preview()
    spin_encoding(
        window,
        lambda: not window.controller.worker.busy and "SRT_CUE_INVALID" in dialog.message.get(),
    )
    assert not dialog.valid and dialog.import_button.cget("state") == "disabled"
    dialog.encoding.set("windows-1252")
    dialog.preview()
    spin_encoding(window, lambda: dialog.valid)
    dialog.cancel()
    spin_encoding(window, lambda: window._encoding_dialog is None)
    assert window.controller.intent == before and not window.controller.error


def test_native_per_file_encoding_choices_and_review_invalidation(
    window: DesktopWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    open_fake(window, monkeypatch)
    advance_to_operation(window)
    paths = []
    for number, content in enumerate(("Synthetic caf\u00e9", "Synthetic \u20ac caf\u00e9")):
        path = tmp_path / f"legacy-{number}.srt"
        path.write_bytes(("1\n00:00:00,000 --> 00:00:00,200\n" + content + "\n").encode("cp1252"))
        paths.append(str(path))
    window.controller.add_subtitles(tuple(paths))
    spin_encoding(
        window, lambda: window._encoding_dialog is not None and window._encoding_dialog.valid
    )
    dialog = window._encoding_dialog
    assert dialog is not None
    dialog.encoding.set("iso-8859-1")
    dialog.preview()
    first_dialog = dialog
    spin_encoding(window, lambda: first_dialog.valid)
    dialog.accept()

    def next_dialog() -> bool:
        current = window._encoding_dialog
        return current is not None and current is not dialog and current.valid

    spin_encoding(window, next_dialog)
    second = window._encoding_dialog
    assert second is not None and window.controller.encoding_request == 1
    second.accept()
    pump(window)
    assert [t.encoding for t in window.controller.intent.external_tracks] == [
        "iso-8859-1",
        "windows-1252",
    ]
    window.controller.change(destination=str(tmp_path / "output.mkv"))
    window.controller.generate_plan()
    pump(window)
    old = window.controller.plan
    assert old is not None
    track = window.controller.intent.external_tracks[0]
    window._select_reference(StreamReference(track.source, track.stream_index or 0))
    window.change_external_encoding()
    assert window.controller.plan is None and window.controller.reviewed_revision is None
    dialog = window._encoding_dialog
    assert dialog is not None
    spin_encoding(window, lambda: dialog.valid)
    dialog.accept()
    pump(window)
    window.controller.generate_plan()
    pump(window)
    assert window.controller.plan is not None and window.controller.plan.revision != old.revision


def test_native_startup_missing_tools_blocks_editing_with_one_controlled_dialog(
    window: DesktopWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    messages = []

    def unavailable() -> None:
        raise ToolCheckError("Required ffprobe executable is unavailable.")

    monkeypatch.setattr(window.controller.backend, "inspect_tools", unavailable)
    monkeypatch.setattr(
        "mediatrack_forge.ui.window.messagebox.showerror",
        lambda title, message, **kwargs: messages.append((title, message)),
    )
    window.controller.check_startup_tools()
    window._refresh()
    pump(window)
    window._poll()
    window._poll()
    assert not window.controller.tools_ready
    assert str(window.open_button.cget("state")) == "disabled"
    assert len(messages) == 1
    assert messages[0][0] == "Media tools unavailable"
    assert "winget install --id Gyan.FFmpeg --exact" in messages[0][1]


def pump(window: DesktopWindow, *, idle: bool = True) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        window.root.update()
        if not idle or not window.controller.worker.busy:
            window.root.update()
            return
        time.sleep(0.01)
    raise AssertionError("GUI worker did not finish within the smoke-test deadline")


class FakeBackend(DesktopBackend):
    def __init__(self, source: MediaAsset) -> None:
        super().__init__()
        self.source = source
        self.started = threading.Event()

    def inspect(self, path: str) -> MediaAsset:
        return self.source

    def execute(self, request: ExecutionRequest, control: ExecutionControl) -> ExecutionResult:
        control.expected_seconds = 1
        control.emit("running", 0.25)
        self.started.set()
        deadline = time.monotonic() + 5
        while not control.cancellation.requested and time.monotonic() < deadline:
            time.sleep(0.01)
        control.emit("cancelled")
        return ExecutionResult("cancelled", ("planned", "running", "cancelling", "cancelled"), ())


@pytest.fixture
def window(tmp_path: Path) -> Iterator[DesktopWindow]:
    path = tmp_path / "synthetic 日本語.mp4"
    path.write_bytes(b"synthetic fake inspection input")
    source = parse_response(
        json.dumps(
            {
                "format": {
                    "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
                    "tags": {"major_brand": "isom"},
                },
                "streams": [
                    {
                        "index": 3,
                        "codec_type": "video",
                        "codec_name": "h264",
                        "disposition": {"default": 0, "forced": 0},
                    },
                    {
                        "index": 17,
                        "codec_type": "audio",
                        "codec_name": "aac",
                        "profile": "LC",
                        "tags": {"language": "eng", "title": "Original audio"},
                        "disposition": {"default": 0, "forced": 0},
                    },
                ],
            }
        ).encode(),
        snapshot_source(path),
    )
    app = DesktopWindow(DesktopController(FakeBackend(source)))
    yield app
    if app.controller.worker.busy:
        app.controller.cancel()
        pump(app)
    if not app._destroyed:
        app.destroy()


def open_fake(window: DesktopWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "mediatrack_forge.ui.window.filedialog.askopenfilename", lambda **kwargs: "synthetic"
    )
    window.open_media()
    pump(window)
    assert len(window.table.get_children()) == 2


def advance_to_operation(window: DesktopWindow) -> None:
    if int(window.wizard.step) == Step.MEDIA:
        window.next()
    if int(window.wizard.step) == Step.METADATA:
        window.next()
    window.root.update()
    assert int(window.wizard.step) == Step.OPERATION


def enter_review(window: DesktopWindow) -> None:
    advance_to_operation(window)
    window.review()
    pump(window)
    assert int(window.wizard.step) == Step.REVIEW
    assert window.controller.plan is not None


@pytest.mark.parametrize("scenario", ["early", "late", "cancel", "unassessed", "inconclusive"])
def test_native_timestamp_review(
    window: DesktopWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, scenario: str
) -> None:
    """Drive the native controls with controlled late evidence and a delayed worker."""
    controller = window.controller
    backend = controller.backend
    assert isinstance(backend, FakeBackend)
    video, audio = backend.source.streams
    video = replace(
        video,
        codec="mpeg4",
        duration_seconds=16.0,
        properties=replace(video.properties, time_base="1/25", average_frame_rate="25/1"),
    )
    audio = replace(
        audio,
        codec="ac3",
        properties=replace(
            audio.properties,
            time_base="1/56000" if scenario in ("unassessed", "inconclusive") else "4/125",
            sample_rate_hz=48000,
            channels=6,
        ),
    )
    backend.source = replace(
        backend.source, format=replace(backend.source.format, name="avi"), streams=(video, audio)
    )
    started = threading.Event()
    release = threading.Event()
    calls: list[ExecutionRequest] = []

    def sample(
        ref: StreamReference,
        clock: VideoClock,
        executable: str | None,
        timeout: float,
        cancellation: CancellationToken | None,
        *,
        late: bool = False,
        slots: int | None = None,
    ) -> TimestampPolicy:
        """Simulate a bounded probe including a stale reply after cancellation."""
        assert threading.current_thread() != threading.main_thread()
        started.set()
        if scenario == "cancel":
            release.wait(5)
        if not calls and scenario == "unassessed":
            return TimestampPolicy(ref.source)
        if not calls and scenario == "inconclusive":
            return TimestampPolicy(ref.source, video_index=ref.index, sample="inconclusive")
        if scenario == "late" and not late:
            return TimestampPolicy(
                ref.source,
                video_index=ref.index,
                sample="clean",
                evidence_sha256="b" * 64,
                video_slots=400,
            )
        return TimestampPolicy(
            ref.source,
            "generate_missing_pts",
            "late_selection" if late else "early_detection",
            ref.index,
            "qualified",
            "a" * 64,
        )

    def fail(request: ExecutionRequest, control: ExecutionControl) -> ExecutionResult:
        """Simulate a verified terminal failure without automatic retry."""
        calls.append(request)
        detail = diagnose_failure(b"Can't write packet with unknown timestamp", -22)
        backend.timestamps.finish(request.plan, detail)
        return ExecutionResult(
            "failed", ("planned", "running", "failed"), (), ffmpeg_diagnostic=detail
        )

    monkeypatch.setattr("mediatrack_forge.application.timestamp_review.sample_video", sample)
    monkeypatch.setattr(backend, "execute", fail)
    open_fake(window, monkeypatch)
    advance_to_operation(window)
    sub = tmp_path / "captions.srt"
    sub.write_text("1\n00:00:00,150 --> 00:00:00,600\nExample\n", encoding="utf-8")
    controller.add_subtitles((str(sub),))
    pump(window)
    window.destination.set(str(tmp_path / "out.mkv"))
    window.review()
    assert started.wait(3)
    if scenario == "cancel":
        assert window.execute_button.cget("state") == "disabled"
        window.cancel()
        release.set()
        pump(window)
        assert not controller.plan and not controller.confirmed_revision and not calls
        window.back()
        release.clear()
        started.clear()
        window.review()
        assert started.wait(3)
        assert not controller.request_close(True)
        release.set()
        pump(window)
        assert not calls and not controller.plan
        return
    pump(window)
    initial = controller.plan
    assert initial and not calls and not controller.confirmed_revision
    intent = controller.intent
    assert intent.external_tracks
    if scenario in ("late", "unassessed", "inconclusive"):
        if scenario == "late":
            assert "Preserve timestamps" in window.review_text.get("1.0", "end")
            assert "Later errors remain possible" in window.technical_text.get("1.0", "end")
        elif scenario == "unassessed":
            assert "Not applicable" in window.technical_text.get("1.0", "end")
        else:
            assert "Inconclusive inspection" in window.technical_text.get("1.0", "end")
        assert not initial.recovering
        window.execute()
        pump(window)
        assert len(calls) == 1 and controller.can_return and window.return_button.winfo_ismapped()
        window.return_button.invoke()
        pump(window)
        assert controller.intent == intent and window.generate_button.winfo_ismapped()
        assert not controller.can_authorize and not controller.confirmed_revision
        window.generate_button.invoke()
        pump(window)
        assert controller.plan and controller.plan.revision != initial.revision
        assert replace(controller.intent, timestamp_selection=None) == intent
        assert len(calls) == 1
    assert controller.plan and "TIMESTAMP_RECOVERY_REQUESTED" in controller.plan.pending_warnings
    assert "-fflags +genpts" in window.review_text.get("1.0", "end")
    assert not controller.confirmed_revision and "Accept warnings" in window.execute_button.cget(
        "text"
    )
    window.execute()
    pump(window)
    assert len(calls) == (2 if scenario in ("late", "unassessed", "inconclusive") else 1)
    assert calls[-1].plan.recovering and calls[-1].confirmed_revision == calls[-1].plan.revision
    assert not controller.can_return
    window.start_over()
    assert not controller.plan and not controller.intent.timestamp_selection


def test_native_window_track_identity_metadata_review_and_cancel(
    window: DesktopWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.root.title() == "MediaTrack Forge"
    assert window.next_button.cget("state") == "disabled"
    assert int(window.wizard.step) == Step.MEDIA
    assert not hasattr(window, "tabs") and not hasattr(window, "review_button")
    open_fake(window, monkeypatch)
    assert not window.track_frame.winfo_viewable()
    window.next()
    assert int(window.wizard.step) == Step.METADATA
    reference = next(ref for ref in window._rows.values() if ref.index == 17)
    window._select_reference(reference)
    window.track_title.set("Edited audio")
    window.next()
    assert int(window.wizard.step) == Step.OPERATION
    window.back()
    assert window.track_title.get() == "Edited audio"
    window.next()
    window._select_reference(reference)
    window.toggle()
    window.destination.set(str(tmp_path / "output.mkv"))
    enter_review(window)
    assert window.controller.plan and window.controller.plan.pending_warnings
    assert "Accept warnings" in window.execute_button.cget("text")
    assert not window.controller.worker.busy
    assert not window.controller.confirmed_revision
    assert "original index 3" in window.review_text.get("1.0", "end")
    # Any extra confirmation popup is a regression.
    monkeypatch.setattr(
        "mediatrack_forge.ui.window.messagebox.askyesno",
        lambda *a, **kw: pytest.fail("Unexpected confirmation"),
    )
    window.execute()
    assert not window._guard(window.execute)  # A second decision cannot authorize twice.
    deadline = time.monotonic() + 5
    while window.controller.worker.control is None and time.monotonic() < deadline:
        window.root.update()
        time.sleep(0.01)
    assert int(window.wizard.step) == Step.EXECUTION
    assert not window.back_button.winfo_ismapped()
    window.cancel()
    pump(window)
    assert window.controller.result and window.controller.result.state == "cancelled"
    assert "Published: no" in window.result_text.get("1.0", "end")
    assert window.restart_button.cget("state") == "normal"


def test_native_review_invalidated_by_unapplied_metadata_and_destination(
    window: DesktopWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    open_fake(window, monkeypatch)
    window.next()
    reference = next(ref for ref in window._rows.values() if ref.index == 17)
    window._select_reference(reference)
    window.language.set("invalid-code")
    assert not window._guard(window.next)
    assert int(window.wizard.step) == Step.METADATA and window.metadata_error.get()
    window.reset_metadata()
    window.next()
    window.destination.set(str(tmp_path / "output.mkv"))
    enter_review(window)
    window.back()
    assert int(window.wizard.step) == Step.OPERATION
    window.destination.set(str(tmp_path / "different.mkv"))
    assert window.controller.plan is None and window.controller.reviewed_revision is None
    window.review()
    pump(window)
    assert (
        window.controller.plan
        and window.controller.plan.destination_path == tmp_path / "different.mkv"
    )


def test_native_close_waits_for_safe_cancellation(
    window: DesktopWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    open_fake(window, monkeypatch)
    window.destination.set(str(tmp_path / "output.mkv"))
    enter_review(window)
    window.execute()
    deadline = time.monotonic() + 5
    while window.controller.worker.control is None and time.monotonic() < deadline:
        window.root.update()
        time.sleep(0.01)
    monkeypatch.setattr("mediatrack_forge.ui.window.messagebox.askyesno", lambda *a, **kw: True)
    window.close()
    assert not window._destroyed
    deadline = time.monotonic() + 5
    while not window._destroyed and time.monotonic() < deadline:
        window.root.update()
        time.sleep(0.01)
    assert window._destroyed and window.controller.closed


def test_real_gui_to_backend_video_only_remux(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    assert ffmpeg and ffprobe, "Real GUI smoke requires installed FFmpeg/ffprobe; no skips"
    source = tmp_path / "synthetic source 日本語.mp4"
    subprocess.run(
        [
            ffmpeg,
            "-nostdin",
            "-v",
            "error",
            "-n",
            "-f",
            "lavfi",
            "-i",
            "color=s=64x48:r=10:d=0.4",
            "-f",
            "lavfi",
            "-i",
            "sine=duration=0.4:sample_rate=48000",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "libx264",
            "-threads",
            "1",
            "-c:a",
            "aac",
            str(source),
        ],
        check=True,
        capture_output=True,
        timeout=20,
        creationflags=quiet_creation_flags(),
    )
    original = hashlib.sha256(source.read_bytes()).hexdigest()
    window = DesktopWindow()
    try:
        monkeypatch.setattr(
            "mediatrack_forge.ui.window.filedialog.askopenfilename", lambda **kwargs: str(source)
        )
        window.open_media()
        pump(window)
        audio_row = next(
            row
            for row, ref in window._rows.items()
            if window.controller.stream(ref).kind == "audio"
        )
        window.table.selection_set(audio_row)
        window._select_row()
        window.toggle()
        output = tmp_path / "result 日本語.mp4"
        window.container.set("mp4")
        window.destination.set(str(output))
        enter_review(window)
        monkeypatch.setattr(
            "mediatrack_forge.ui.window.messagebox.askyesno", lambda *args, **kwargs: True
        )
        window.execute()
        pump(window)
        assert window.controller.result is not None and window.controller.result.published, (
            window.controller.status
        )
        actual = window.controller.backend.inspect(str(output))
        assert [s.kind for s in actual.streams] == ["video"]
        assert hashlib.sha256(source.read_bytes()).hexdigest() == original
        assert "Published: yes" in window.result_text.get("1.0", "end")
        assert not list(tmp_path.glob(".mediatrack-*"))
    finally:
        if window.controller.worker.busy:
            window.controller.cancel()
            pump(window)
        window.destroy()


@pytest.mark.parametrize("appearance,scale", [("Light", 1.0), ("Dark", 1.25), ("Light", 1.5)])
def test_native_theme_scaling_and_resize(
    window: DesktopWindow, appearance: str, scale: float, monkeypatch: pytest.MonkeyPatch
) -> None:
    import customtkinter as ctk

    try:
        window.root.update()
        assert window.root.winfo_width() >= min(1100, window._screen_bounds()[0])
        window.root.geometry("620x600" if scale == 1 else "900x700")
        window.root.update()
        size = window.root.geometry().split("+")[0]
        open_fake(window, monkeypatch)
        assert window.root.geometry().split("+")[0] == size
        window.next()
        ctk.set_appearance_mode(appearance)
        ctk.set_widget_scaling(scale)
        window._select_reference(next(ref for ref in window._rows.values() if ref.index == 17))
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            window.root.update()
            if window._appearance == appearance:
                break
            time.sleep(0.01)
        assert window._appearance == appearance
        assert window.build_label.winfo_viewable()
        assert (
            window.build_label.winfo_x()
            >= window.app_title.winfo_x() + window.app_title.winfo_reqwidth()
        )
        assert window.build_label.winfo_width() >= window.build_label.winfo_reqwidth() - 2
        assert (
            window.build_label.winfo_x() + window.build_label.winfo_width()
            <= window.build_label.master.winfo_width()
        )
        assert (
            window.reset_button.winfo_x() + window.reset_button.winfo_width()
            <= window.reset_button.master.winfo_width() + 2
        )
        window.reset_button._canvas.focus_force()
        window.root.update()
        assert (
            window.root.winfo_rooty()
            < window.reset_button.winfo_rooty()
            < window.root.winfo_rooty() + window.root.winfo_height()
        )
        window.next()
        window.root.update()
        assert window.table.winfo_viewable() and window.next_button.winfo_ismapped() == 0
        assert window.remux_button.winfo_viewable()
    finally:
        ctk.set_widget_scaling(1)
        ctk.set_appearance_mode("system")


def test_native_ffmpeg_report_copy_and_reset(
    window: DesktopWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exercise the real widgets while isolating the user's system clipboard."""
    from tkinter import TclError

    from mediatrack_forge.domain.execution import ExecutionDiagnostic
    from mediatrack_forge.infrastructure.ffmpeg_diagnostics import diagnose_failure

    copied: list[str] = []
    monkeypatch.setattr(window.root, "clipboard_clear", copied.clear)
    monkeypatch.setattr(window.root, "clipboard_append", copied.append)
    original = window.controller.backend.execute

    def fail(request: ExecutionRequest, control: ExecutionControl) -> ExecutionResult:
        """Complete a worker job with controlled missing timestamp evidence."""
        detail = diagnose_failure(
            b"Timestamps are unset in a packet for stream 0\n"
            b"Can't write packet with unknown timestamp\nprivate.mp4\nsubtitle contents",
            7,
            "7.0.2-local",
        )
        return ExecutionResult(
            "failed",
            ("planned", "running", "failed"),
            (ExecutionDiagnostic("FFMPEG_FAILED", "private"),),
            ffmpeg_diagnostic=detail,
        )

    monkeypatch.setattr(window.controller.backend, "execute", fail)
    open_fake(window, monkeypatch)
    window.controller.edit_track(
        window.controller.intent.selections[0].reference, metadata=MetadataIntent(title="private")
    )
    window.destination.set(str(tmp_path / "private.mkv"))
    enter_review(window)
    intent = window.controller.intent
    window.execute()
    pump(window)
    assert window.wizard.step == Step.EXECUTION and window.copy_button.winfo_ismapped()
    summary = window.result_text.get("1.0", "end-1c")
    assert "Missing packet timestamps" in summary and "video" not in summary.lower()
    assert "Stage: running" in summary and "Published: no" in summary
    assert "Temporary cleanup: complete" in summary and "Technical details" not in summary
    assert not copied and "private" not in window.phase.get()
    window.copy_button.invoke()
    assert len(copied) == 1 and window.status.get() == "Diagnostics copied."
    window.result_details.toggle()
    report = window.result_text.get("1.0", "end-1c")
    assert copied == [report] and report.startswith(summary)
    assert window.build_label.winfo_viewable()
    assert window.build_label.cget("text") == window.build.header
    assert report.endswith(window.build.details) and window.build.details not in summary
    for value in (
        "FFMPEG_FAILED",
        "MISSING_TIMESTAMPS",
        "Return code: 7",
        "FFmpeg version: 7.0.2",
        "Stream index: 0",
        "Packet timestamps were unset",
    ):
        assert value in report
    for value in ("private", "subtitle contents", "local", str(tmp_path)):
        assert value not in report

    def blocked() -> None:
        """Simulate a locked clipboard without exposing toolkit messages."""
        raise TclError("private clipboard error")

    monkeypatch.setattr(window.root, "clipboard_clear", blocked)
    window.copy_button.invoke()
    assert "Clipboard unavailable" in window.status.get() and "private" not in window.status.get()
    assert window.result_text.get("1.0", "end-1c") == report
    assert window.controller.intent == intent
    window.start_over()
    window.root.update()
    assert not window.copy_button.winfo_ismapped() and not window._show_result_details.get()
    assert "timestamp" not in window.result_text.get("1.0", "end")
    monkeypatch.setattr(window.controller.backend, "execute", original)
    open_fake(window, monkeypatch)
    window.destination.set(str(tmp_path / "second.mkv"))
    enter_review(window)
    window.execute()
    deadline = time.monotonic() + 5
    while window.controller.worker.control is None and time.monotonic() < deadline:
        pump(window, idle=False)
        time.sleep(0.01)
    assert window.controller.worker.control is not None
    assert not window.copy_button.winfo_ismapped()
    assert "timestamp" not in window.result_text.get("1.0", "end")
    window.cancel()
    pump(window)
    assert "cancelled" in window.result_text.get("1.0", "end")
    assert not window.copy_button.winfo_ismapped()
    window.close()
    assert window._destroyed


def test_native_failure_preserves_published_cleanup_evidence(window: DesktopWindow) -> None:
    from mediatrack_forge.ui.worker import WorkerReply

    result = ExecutionResult(
        "failed",
        (),
        (),
        destination=Path("synthetic-output.mkv"),
        published=True,
        cleanup_complete=False,
    )
    window.controller.apply(WorkerReply(window.controller.generation, "execute", result))
    window._refresh()
    assert int(window.wizard.step) == Step.EXECUTION
    assert "INCOMPLETE" in window.result_text.get("1.0", "end")
    assert window.restart_button.cget("state") == "disabled"
    assert window.close_button.cget("state") == "disabled"
    assert not window.controller.request_close(False)
    with pytest.raises(ValueError):
        window.start_over()
    assert "INCOMPLETE" in window.result_text.get("1.0", "end")


def test_refined_metadata_extraction_destination_and_recovery(
    window: DesktopWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    open_fake(window, monkeypatch)
    advance_to_operation(window)
    assert window.extract_button.cget("state") == "disabled"  # No implicit extraction target.
    reference = next(ref for ref in window._rows.values() if ref.index == 17)
    window._select_reference(reference)
    included = window.controller.intent.selections
    window.mode.set("Extract")
    assert window.controller.intent.extraction_target == reference
    assert window.format_menu.cget("values") == ["aac"]
    assert window.controller.intent.selections == included
    assert "original index 17" in window.extraction_description.get()
    existing = tmp_path / "occupied.aac"
    existing.write_bytes(b"untouched")
    options = {}

    def save_dialog(**kwargs: object) -> str:
        options.update(kwargs)
        return str(existing)

    monkeypatch.setattr("mediatrack_forge.ui.window.filedialog.asksaveasfilename", save_dialog)
    window.choose_destination()
    assert options["confirmoverwrite"] is False
    window._check_destination()
    pump(window)
    assert "exists" in window.destination_error.get()
    window.suggest_destination()
    pump(window)
    assert window.destination.get().endswith(".aac") and Path(window.destination.get()) != existing
    assert existing.read_bytes() == b"untouched" and not Path(window.destination.get()).exists()
    window.back()
    window.back()
    previous = window.controller.intent
    errors = []
    monkeypatch.setattr(
        "mediatrack_forge.ui.window.messagebox.showerror", lambda *a, **kw: errors.append(a)
    )

    def failed(path: str) -> MediaAsset:
        raise InvalidInputError("Source unavailable; choose a readable file.")

    monkeypatch.setattr(window.controller.backend, "inspect", failed)
    window.open_media()
    pump(window)
    window.root.update()
    assert window.controller.intent == previous and window._selected == reference
    assert len(errors) == 1 and errors[0][0] == "Unable to open media"
    assert "preserved" in errors[0][1] and "Source unavailable" not in errors[0][1]
    window.root.update()
    assert len(errors) == 1
    monkeypatch.setattr(window.controller.backend, "inspect", lambda path: previous.sources[0])
    window.open_media()
    pump(window)
    assert window._selected is None and window.controller.intent.mode == "Remux"


def test_refined_progress_repeated_execution_and_variable_teardown(
    window: DesktopWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mediatrack_forge.domain.execution import ProgressEvent
    from mediatrack_forge.ui.worker import WorkerReply

    open_fake(window, monkeypatch)
    window.destination.set(str(tmp_path / "output.mkv"))
    enter_review(window)
    window.controller.worker.start(
        window.controller.generation, "destination", lambda: (gc.collect(), "")[1]
    )
    pump(window)
    starts = []
    monkeypatch.setattr(window.progress_bar, "start", lambda: starts.append(True))
    release = threading.Event()
    window.controller.worker.start(
        window.controller.generation, "execute", lambda: release.wait(5), control=ExecutionControl()
    )
    window.controller.progress = ProgressEvent("running", False, processed_seconds=65)
    for _ in range(5):
        window._refresh()
    assert len(starts) == 1 and "Media position 00:01:05" in window.phase.get()
    release.set()
    deadline = time.monotonic() + 3
    while window.controller.worker.busy and time.monotonic() < deadline:
        window.controller.worker.poll()
        time.sleep(0.01)
    window.controller.apply(
        WorkerReply(window.controller.generation, "execute", ExecutionResult("cancelled", (), ()))
    )
    window._refresh()
    assert "Cancelled" in window.phase.get() and window.cancel_button.cget("state") == "disabled"
    size = window.root.geometry().split("+")[0]
    original = window.controller.intent.sources[0].source.path
    window.start_over()
    window.root.update()
    assert int(window.wizard.step) == Step.MEDIA and not window.controller.intent.sources
    assert window._selected is None and not window.destination.get() and not window.controller.plan
    assert window.root.geometry().split("+")[0] == size and original.exists()
    assert "cancelled" not in window.result_text.get("1.0", "end")
    open_fake(window, monkeypatch)
    window.destination.set(str(tmp_path / "second.mkv"))
    enter_review(window)
    window.execute()
    deadline = time.monotonic() + 5
    while window.controller.worker.control is None and time.monotonic() < deadline:
        window.root.update()
        time.sleep(0.01)
    window.cancel()
    pump(window)


def test_refined_external_subtitle_group_and_duplicate_feedback(
    window: DesktopWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mediatrack_forge.domain.planning import ExternalTrack

    open_fake(window, monkeypatch)
    advance_to_operation(window)
    path = tmp_path / "external.srt"
    path.write_text("1\n00:00:00,000 --> 00:00:01,000\nSynthetic\n", encoding="utf-8")
    source = parse_response(
        json.dumps(
            {
                "format": {"format_name": "srt"},
                "streams": [{"index": 0, "codec_type": "subtitle", "codec_name": "subrip"}],
            }
        ).encode(),
        snapshot_source(path),
    )
    external = ExternalTrack(source.source, "subtitle", 0, "subrip", "srt", validated=True)
    monkeypatch.setattr(
        window.controller.backend,
        "import_subtitles",
        lambda paths: ((source, external), (source, external)),
    )
    monkeypatch.setattr(
        "mediatrack_forge.ui.window.filedialog.askopenfilenames",
        lambda **kwargs: (str(path), str(path)),
    )
    window.add_subtitles()
    pump(window)
    assert window._selected and window._selected.source == source.source
    assert "Skipped 1" in window.status.get() and window.extract_button.cget("state") == "disabled"
    assert not window.metadata_area.winfo_viewable()
    window.edit_external_metadata()
    assert int(window.wizard.step) == Step.METADATA
    window.track_title.set("Imported title")
    window.next()
    assert window.controller.intent.external_tracks[0].metadata.title == "Imported title"
    window.remove_external()
    assert path.exists() and len(window.controller.intent.sources) == 1


def test_native_language_search_clear_unknown_and_keyboard(
    window: DesktopWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend = window.controller.backend
    assert isinstance(backend, FakeBackend)
    video, audio = backend.source.streams
    backend.source = replace(backend.source, streams=(video, replace(audio, language="zzz")))
    open_fake(window, monkeypatch)
    window.next()
    reference = next(ref for ref in window._rows.values() if ref.index == 17)
    window._select_reference(reference)
    assert window.language.get() == "zzz"
    window.track_title.set("Keep unknown language")
    window._save_metadata()
    assert window.controller.intent.selections[1].metadata.language is None
    window.language.set("")
    window._save_metadata()
    assert window.controller.intent.selections[1].metadata.language == ""
    window.reset_metadata()
    assert window.language.get() == "zzz"
    chosen: list[str] = []
    dialog = LanguageDialog(window.root, "zzz", "zzz", chosen.append)
    window.root.update()
    assert any(code == "zzz" for code, _ in dialog.choices)
    dialog.search.insert(0, "Japanese")
    dialog.refresh()
    assert dialog.choices == [("jpn", "Japanese (jpn)")]
    dialog.focus_list()
    dialog.accept()
    assert chosen == ["jpn"]
    dialog = LanguageDialog(window.root, "zzz", "zzz", chosen.append)
    dialog.search.insert(0, "Unspecified")
    dialog.refresh()
    dialog.accept()
    assert chosen[-1] == ""
    assert window.root.bind("<Alt-Left>") and window.root.bind("<Alt-Right>")


def test_native_keyboard_navigation_and_exact_selected_extraction(
    window: DesktopWindow,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    open_fake(window, monkeypatch)
    window.next_button._canvas.focus_force()
    window.next_button._canvas.event_generate("<Return>")
    window.root.update()
    assert int(window.wizard.step) == Step.METADATA
    reference = next(ref for ref in window._rows.values() if ref.index == 17)
    row = next(row for row, ref in window._rows.items() if ref == reference)
    window.metadata_table.selection_set(row)
    window.metadata_table.event_generate("<<TreeviewSelect>>")
    window.root.update()
    window.next_button.invoke()
    window.root.update()
    assert int(window.wizard.step) == Step.OPERATION
    included = window.controller.intent.selections
    window.mode.set("Extract")
    assert window.controller.intent.extraction_target == reference
    assert window.controller.intent.selections == included
    window.table.selection_set("group-audio")
    window.table.event_generate("<<TreeviewSelect>>")
    window.root.update()
    assert window._selected is None and window.controller.intent.extraction_target is None
    assert window.extract_button.cget("state") == "disabled"
    window._select_reference(reference)
    assert window.extract_button.cget("state") == "normal"
    window.destination.set(str(tmp_path / "selected.aac"))
    window.extract_button.invoke()
    assert "Preparing" in window.review_text.get("1.0", "end")
    pump(window)
    assert window.controller.plan and window.controller.plan.included[0].reference == reference
    assert len(window.controller.plan.included) == 1


def test_native_invalid_plan_blocks_explicit_execute(
    window: DesktopWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    open_fake(window, monkeypatch)
    advance_to_operation(window)
    # All-excluded intent must remain visible as a blocker, never auto-repaired.
    for ref in tuple(window._rows.values()):
        window.controller.edit_track(ref, include=False)
    window.review_mode("Remux")
    pump(window)
    assert int(window.wizard.step) == Step.REVIEW
    assert window.controller.plan and not window.controller.plan.intrinsically_valid
    assert window.execute_button.cget("state") == "disabled"
    assert not window._guard(window.execute)
    assert not window.controller.worker.busy


def test_native_metadata_immediacy_resets_and_operation_modes(
    window: DesktopWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend = window.controller.backend
    assert isinstance(backend, FakeBackend)
    video, audio = backend.source.streams
    backend.source = replace(
        backend.source, streams=(video, audio, replace(audio, index=18, title="Second audio"))
    )
    open_fake(window, monkeypatch)
    window.next()
    first = next(ref for ref in window._rows.values() if ref.index == 17)
    second = next(ref for ref in window._rows.values() if ref.index == 18)
    window._select_reference(first)
    window.track_title.set("Pending title")
    window.language.set("spa")
    window.default.set("Yes")
    window.forced.set("Yes")
    row = next(row for row, ref in window._rows.items() if ref == first)
    assert window.metadata_table.set(row, "language") == "* Spanish (spa)"
    assert window.metadata_table.set(row, "default") == "* Yes"
    assert window.metadata_table.set(row, "forced") == "* Yes"
    assert window.metadata_table.set(row, "title") == "Original audio"
    assert window.track_title.get() == "Pending title"
    window.title_apply.invoke()
    assert window.metadata_table.set(row, "title") == "* Pending title"
    assert not hasattr(window, "copy_path_button") and not hasattr(window, "metadata_help")
    window._select_reference(second)
    window.default.set("Yes")
    assert (
        next(
            s for s in window.controller.intent.selections if s.reference == first
        ).metadata.default
        is None
    )
    assert window.metadata_table.set(row, "default") == "No"
    window.reset_button.invoke()
    assert (
        next(s for s in window.controller.intent.selections if s.reference == second).metadata
        == MetadataIntent()
    )
    window.track_title.set("Unapplied text")
    before = window.controller.intent
    monkeypatch.setattr("mediatrack_forge.ui.window.messagebox.askyesno", lambda *a, **kw: False)
    window.reset_all_button.invoke()
    assert window.controller.intent == before and window.track_title.get() == "Unapplied text"
    monkeypatch.setattr("mediatrack_forge.ui.window.messagebox.askyesno", lambda *a, **kw: True)
    window.reset_all_button.invoke()
    assert all(s.metadata == MetadataIntent() for s in window.controller.intent.selections)
    window.next()
    window.root.update()
    assert window.import_actions.winfo_ismapped() and window.track_controls.winfo_ismapped()
    assert window.remux_button.winfo_ismapped() and not window.extract_button.winfo_ismapped()
    selections_before = window.controller.intent.selections
    window.mode.set("Extract")
    window.root.update()
    assert (
        not window.import_actions.winfo_ismapped() and not window.external_actions.winfo_ismapped()
    )
    assert (
        not window.track_controls.winfo_ismapped() and not window.chapter_control.winfo_ismapped()
    )
    assert window.extract_button.winfo_ismapped() and not window.remux_button.winfo_ismapped()
    assert "state" in window.table["columns"] and "order" in window.table["columns"]
    window.toggle()
    window.move(-1)
    assert window.controller.intent.selections == selections_before
    window.mode.set("Remux")
    window.root.update()
    assert window.import_actions.winfo_ismapped() and window.chapter_control.winfo_ismapped()
    assert window.controller.intent.selections == selections_before

    window.destination.set(str(backend.source.source.path.parent / "mode-review.mkv"))
    window.review()
    pump(window)
    assert window.controller.plan and window.controller.plan.intrinsically_valid
    reviewed = window.controller.plan.revision
    assert not backend.started.is_set()
    window.back()
    window.mode.set("Extract")
    assert window.controller.plan is None and window.controller.reviewed_revision is None
    window.destination.set(str(backend.source.source.path.parent / "mode-review.aac"))
    window.review()
    pump(window)
    assert window.controller.plan and window.controller.plan.revision != reviewed
    assert len(window.controller.plan.included) == 1
    assert window.controller.plan.included[0].reference == second
    assert not backend.started.is_set()


def test_native_shared_tables_flag_actions_and_stable_geometry(
    window: DesktopWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend = window.controller.backend
    assert isinstance(backend, FakeBackend)
    video, audio = backend.source.streams
    backend.source = replace(
        backend.source,
        streams=(video, *(replace(audio, index=i, title=f"Audio {i}") for i in range(17, 47))),
    )
    open_fake(window, monkeypatch)
    window.next()
    first = next(ref for ref in window._rows.values() if ref.index == 17)
    second = next(ref for ref in window._rows.values() if ref.index == 18)
    window._select_reference(first)
    window.track_title.set("Unapplied title")
    window.default_button.invoke()
    window.default_button.invoke()
    row = next(r for r, ref in window._rows.items() if ref == first)
    assert window.metadata_table.set(row, "default") == "* Yes"
    assert window.metadata_table.set(row, "title") == "Audio 17"
    assert window.track_title.get() == "Unapplied title"
    assert window.default_status.get() == "Default: Yes"
    window.forced.set("Yes")
    window._select_reference(second)
    window.default_button.invoke()
    window.forced.set("Yes")
    assert window.metadata_table.set(row, "default") == "No"
    assert window.metadata_table.set(row, "forced") == "No"
    window.forced.set("No")
    assert all(s.metadata.forced is None for s in window.controller.intent.selections)
    assert window.table["columns"] == window.metadata_table["columns"]
    assert window.table.cget("height") == window.metadata_table.cget("height") == 9
    for col in ("#0", *window.table["columns"]):
        assert window.table.column(col) == window.metadata_table.column(col)
        assert window.table.heading(col, "text") == window.metadata_table.heading(col, "text")
    for group in window.table.get_children():
        assert window.metadata_table.item(group, "text") == window.table.item(group, "text")
        assert window.metadata_table.get_children(group) == window.table.get_children(group)
        for item in window.table.get_children(group):
            assert window.metadata_table.item(item, "values") == window.table.item(item, "values")
            assert window.metadata_table.item(item, "tags") == window.table.item(item, "tags")
    window.metadata_table.yview_moveto(0.5)
    window.metadata_table.xview_moveto(0.2)
    window.root.update()
    yview = window.metadata_table.yview()
    window.forced.set("Yes")
    window.root.update()
    assert window.metadata_table.yview() == yview
    assert window._selected == second
    window.next()
    window.root.update()
    geometry = (
        window.table.winfo_rootx(),
        window.table.winfo_rooty(),
        window.table.winfo_width(),
        window.table.winfo_height(),
    )
    columns = [window.table.column(c) for c in window.table["columns"]]
    window.mode.set("Extract")
    window.root.update()
    assert (
        window.table.winfo_rootx(),
        window.table.winfo_rooty(),
        window.table.winfo_width(),
        window.table.winfo_height(),
    ) == geometry
    assert [window.table.column(c) for c in window.table["columns"]] == columns
    window.mode.set("Remux")
    window.root.update()
    assert (
        window.table.winfo_rootx(),
        window.table.winfo_rooty(),
        window.table.winfo_width(),
        window.table.winfo_height(),
    ) == geometry
    window.root.geometry("780x600")
    window.root.update()
    resized = window.table.winfo_width()
    window.mode.set("Extract")
    window.root.update()
    assert window.table.winfo_width() == resized
