"""Run each native GUI case in a fresh process, matching the single-root application."""

import subprocess
import sys

import pytest

from mediatrack_forge.infrastructure.subprocess_options import quiet_creation_flags


@pytest.mark.parametrize(
    "case",
    [
        "test_native_application_icon",
        "test_native_build_identity[clean]",
        "test_native_build_identity[dirty]",
        "test_native_build_identity[unknown]",
        "test_native_window_track_identity_metadata_review_and_cancel",
        "test_native_review_invalidated_by_unapplied_metadata_and_destination",
        "test_native_close_waits_for_safe_cancellation",
        "test_real_gui_to_backend_video_only_remux",
        "test_native_theme_scaling_and_resize[Light-1.0]",
        "test_native_theme_scaling_and_resize[Dark-1.25]",
        "test_native_theme_scaling_and_resize[Light-1.5]",
        "test_native_failure_preserves_published_cleanup_evidence",
        "test_native_ffmpeg_report_copy_and_reset",
        "test_native_timestamp_review[early]",
        "test_native_timestamp_review[late]",
        "test_native_timestamp_review[unassessed]",
        "test_native_timestamp_review[inconclusive]",
        "test_native_timestamp_review[cancel]",
        "test_refined_metadata_extraction_destination_and_recovery",
        "test_refined_progress_repeated_execution_and_variable_teardown",
        "test_refined_external_subtitle_group_and_duplicate_feedback",
        "test_native_language_search_clear_unknown_and_keyboard",
        "test_native_invalid_plan_blocks_explicit_execute",
        "test_native_shared_tables_flag_actions_and_stable_geometry",
        "test_native_metadata_immediacy_resets_and_operation_modes",
        "test_native_keyboard_navigation_and_exact_selected_extraction",
        "test_native_startup_missing_tools_blocks_editing_with_one_controlled_dialog",
        "test_native_automatic_srt_encodings",
        "test_native_encoding_preview_retry_and_cancel",
        "test_native_per_file_encoding_choices_and_review_invalidation",
        "test_native_frozen_smoke_initializes_before_arming_shutdown",
    ],
)
def test_native_desktop_smoke(case: str) -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            f"tests/gui/scenarios.py::{case}",
            "-v",
            "-s",
            "-W",
            "error",
        ],
        capture_output=True,
        timeout=60,
        creationflags=quiet_creation_flags(),
    )
    assert result.returncode == 0, (result.stdout + result.stderr).decode("utf-8", errors="replace")
    print(result.stdout.decode("utf-8", errors="replace"))
    assert not result.stderr.strip(), result.stderr.decode("utf-8", errors="replace")
