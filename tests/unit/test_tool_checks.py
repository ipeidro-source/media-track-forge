"""Offline compatibility gates use controlled discovery/results, never package managers."""

from dataclasses import replace
from unittest.mock import Mock

import pytest
from test_desktop_controller import model as model
from test_desktop_controller import settle

from mediatrack_forge.application.inspection import ProbeTimeoutError
from mediatrack_forge.infrastructure import tool_checks
from mediatrack_forge.infrastructure.tool_checks import ToolCheckError, check_operation, check_tools
from mediatrack_forge.ui.presentation_model import DesktopController


def fake_probe(arguments: list[str], timeout: float) -> bytes:
    assert timeout == 5
    assert all("winget" not in part for part in arguments)
    name = "ffprobe" if "ffprobe" in arguments[0] else "ffmpeg"
    return {
        "-version": (name + " version 4.4.0 verified\n").encode(),
        "-protocols": b"Supported protocols:\nInput:\nfile\nOutput:\nfile\n",
        "-muxers": b" E matroska Matroska\n E mp4 MP4\n E srt SRT\n",
        "-encoders": b" S..... srt SubRip\n S..... mov_text MP4 text\n",
        "-decoders": b" S..... srt SubRip\n S..... mov_text MP4 text\n",
        "-bsfs": b"h264_mp4toannexb\nhevc_mp4toannexb\n",
    }[arguments[-1]]


def configure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("shutil.which", lambda value: str(value) + ".exe")
    monkeypatch.setattr(tool_checks, "run_bounded", fake_probe)


def test_capability_based_version_policy_does_not_require_latest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure(monkeypatch)
    result = check_tools()
    assert result.versions == ("4.4.0", "4.4.0")
    assert "srt" in result.encoders and "matroska" in result.muxers


@pytest.mark.parametrize("missing", ["ffmpeg", "ffprobe"])
def test_missing_tools_are_controlled_and_never_installed(
    monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    configure(monkeypatch)
    monkeypatch.setattr(
        "shutil.which", lambda value: None if value == missing else str(value) + ".exe"
    )
    with pytest.raises(ToolCheckError, match="Gyan.FFmpeg"):
        check_tools()


@pytest.mark.parametrize("option", ["-version", "-protocols", "-muxers"])
def test_incompatible_probe_results_are_controlled(
    monkeypatch: pytest.MonkeyPatch, option: str
) -> None:
    configure(monkeypatch)

    def probe(args: list[str], timeout: float) -> bytes:
        return (
            b"private vendor details are not user diagnostics"
            if args[-1] == option
            else fake_probe(args, timeout)
        )

    monkeypatch.setattr(tool_checks, "run_bounded", probe)
    with pytest.raises(ToolCheckError) as caught:
        check_tools()
    assert "private vendor" not in str(caught.value)


def test_timeout_details_are_not_exposed(monkeypatch: pytest.MonkeyPatch) -> None:
    configure(monkeypatch)
    monkeypatch.setattr(
        tool_checks, "run_bounded", Mock(side_effect=ProbeTimeoutError("private path"))
    )
    with pytest.raises(ToolCheckError) as caught:
        check_tools()
    assert "private path" not in str(caught.value)


def test_startup_error_blocks_editing_and_success_uses_verified_paths(
    model: DesktopController, monkeypatch: pytest.MonkeyPatch
) -> None:
    configure(monkeypatch)
    model.check_startup_tools()
    settle(model)
    assert model.tools_ready and model.backend.configuration.ffmpeg == "ffmpeg.exe"
    monkeypatch.setattr(
        model.backend,
        "inspect_tools",
        Mock(side_effect=ToolCheckError("Controlled missing tool. " + tool_checks.GUIDANCE)),
    )
    model.check_startup_tools()
    settle(model)
    assert model.error and model.startup_error_pending
    assert not model.tools_ready
    with pytest.raises(ValueError):
        model.change(container="mp4")


def test_operation_preflight_failure_is_safe_and_does_not_allocate_staging(
    model: DesktopController, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mediatrack_forge.application.control import ExecutionControl
    from mediatrack_forge.domain.execution import ExecutionRequest

    configure(monkeypatch)
    model.edit_track(model.intent.selections[-1].reference, include=False)
    model.generate_plan()
    settle(model)
    assert model.plan
    report = check_tools()
    check_operation(model.plan, report)
    model.backend.tools = report
    monkeypatch.setattr(model.backend, "inspect_tools", lambda: replace(report, muxers=frozenset()))
    result = model.backend.execute(
        ExecutionRequest(model.plan, model.plan.revision, model.plan.revision), ExecutionControl()
    )
    assert result.cleanup_complete and not result.published and result.state == "failed"
    assert result.diagnostics[0].code == "TOOL_CAPABILITY_MISSING"
