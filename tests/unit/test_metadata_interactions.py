"""Atomic presentation intent updates retain backend authority and source snapshots."""

from dataclasses import replace
from pathlib import Path

from test_desktop_controller import model as model
from test_desktop_controller import settle
from test_planning import asset, stream

from mediatrack_forge.domain.planning import (
    ExternalTrack,
    MetadataIntent,
    StreamReference,
    TrackSelection,
)
from mediatrack_forge.ui.presentation_model import DesktopController


def test_discrete_updates_displace_only_same_kind_defaults(model: DesktopController) -> None:
    original = model.intent.sources
    first, second = [
        s.reference for s in model.intent.selections if model.stream(s.reference).kind == "audio"
    ]
    video = model.intent.selections[0].reference
    model.edit_track(
        first, include=False, metadata=MetadataIntent(title="Retain title", forced=True)
    )
    model.set_discrete_metadata(video, "default", True)
    model.set_discrete_metadata(first, "default", True)
    generation = model.generation
    model.set_discrete_metadata(second, "default", True)
    assert model.generation == generation + 1
    selected = {s.reference: s for s in model.intent.selections}
    assert selected[second].metadata.default is True
    assert selected[first].metadata.default is None  # Original value was false.
    assert selected[video].metadata.default is True
    assert selected[first].metadata.title == "Retain title"
    assert selected[first].metadata.forced is True and not selected[first].include
    model.set_discrete_metadata(second, "language", "spa")
    model.set_discrete_metadata(second, "forced", True)
    assert model.intent.sources == original


def test_reset_scopes_preserve_inclusion_order_and_invalidate_review(
    model: DesktopController,
) -> None:
    first, second = [
        s.reference for s in model.intent.selections if model.stream(s.reference).kind == "audio"
    ]
    model.edit_track(first, include=False, metadata=MetadataIntent(title="First"))
    model.edit_track(second, metadata=MetadataIntent(title="Second", forced=True))
    model.move(second, -1)
    original = model.intent.sources
    model.reset_track_metadata(first)
    metadata = {s.reference: s.metadata for s in model.intent.selections}
    assert metadata[first] == MetadataIntent() and metadata[second].title == "Second"
    model.generate_plan()
    settle(model)
    before = [(s.reference, s.include) for s in model.intent.selections]
    model.reset_all_metadata()
    assert [(s.reference, s.include) for s in model.intent.selections] == before
    assert all(s.metadata == MetadataIntent() for s in model.intent.selections)
    assert model.plan is None and model.reviewed_revision is None
    assert model.intent.sources == original


def test_restoring_original_default_displaces_peer_but_reset_all_is_exact(
    model: DesktopController,
) -> None:
    source = model.intent.sources[0]
    source = replace(
        source,
        streams=tuple(
            replace(s, disposition=(("default", 1),)) if s.kind == "audio" else s
            for s in source.streams
        ),
    )
    model.change(sources=(source,))
    first, second = [
        s.reference for s in model.intent.selections if model.stream(s.reference).kind == "audio"
    ]
    model.set_discrete_metadata(first, "default", True)
    assert (
        next(s for s in model.intent.selections if s.reference == second).metadata.default is False
    )
    model.reset_track_metadata(second)
    assert (
        next(s for s in model.intent.selections if s.reference == first).metadata.default is False
    )
    model.reset_all_metadata()
    assert all(s.metadata.default is None for s in model.intent.selections)
    # Exact restoration can expose a pre-existing conflict; the real planner still blocks it.
    model.generate_plan()
    settle(model)
    assert model.plan and any(i.code == "CONFLICTING_DEFAULT_FLAGS" for i in model.plan.issues)


def test_imported_srt_metadata_stays_bound_to_selections(
    model: DesktopController, tmp_path: Path
) -> None:
    first = asset(tmp_path, [stream(0, "subtitle", "subrip")], name="first.srt")
    second = asset(tmp_path, [stream(0, "subtitle", "subrip")], name="second.srt")
    refs = tuple(StreamReference(a.source, 0) for a in (first, second))
    model.change(
        sources=model.intent.sources + (first, second),
        selections=model.intent.selections + tuple(TrackSelection(r) for r in refs),
        external_tracks=tuple(
            ExternalTrack(a.source, "subtitle", 0, "subrip", "srt") for a in (first, second)
        ),
    )
    model.set_discrete_metadata(refs[0], "default", True)
    model.set_discrete_metadata(refs[1], "default", True)
    model.set_discrete_metadata(refs[1], "language", "fra")
    selected = {s.reference.source: s.metadata for s in model.intent.selections}
    assert all(t.metadata == selected[t.source] for t in model.intent.external_tracks)
    assert model.intent.external_tracks[0].metadata.default is None
    assert model.intent.external_tracks[1].metadata == MetadataIntent(language="fra", default=True)
    model.reset_all_metadata()
    assert all(t.metadata == MetadataIntent() for t in model.intent.external_tracks)


def test_forced_transfer_zero_state_and_other_kind_retention(model: DesktopController) -> None:
    original = model.intent.sources
    first, second = [
        s.reference for s in model.intent.selections if model.stream(s.reference).kind == "audio"
    ]
    video = model.intent.selections[0].reference
    model.set_discrete_metadata(video, "forced", True)
    model.set_discrete_metadata(first, "forced", True)
    model.edit_track(first, include=False)
    model.set_discrete_metadata(second, "forced", True)
    by_ref = {s.reference: s for s in model.intent.selections}
    assert by_ref[first].metadata.forced is None and not by_ref[first].include
    assert by_ref[second].metadata.forced is True and by_ref[video].metadata.forced is True
    model.set_discrete_metadata(second, "forced", False)
    assert all(
        s.metadata.forced is None
        for s in model.intent.selections
        if model.stream(s.reference).kind == "audio"
    )
    assert model.intent.sources == original and model.plan is None


def test_planner_rejects_forced_conflicts_without_normalizing_source(
    model: DesktopController,
) -> None:
    audio = [
        s.reference for s in model.intent.selections if model.stream(s.reference).kind == "audio"
    ]
    model.edit_track(model.intent.selections[-1].reference, include=False)
    source = model.intent.sources[0]
    source = replace(
        source,
        streams=tuple(
            replace(s, disposition=(("default", 0), ("forced", 1))) if s.kind == "audio" else s
            for s in source.streams
        ),
    )
    model.change(sources=(source,))
    model.generate_plan()
    settle(model)
    assert model.plan and any(i.code == "CONFLICTING_FORCED_FLAGS" for i in model.plan.issues)
    assert not model.can_authorize and not model.can_execute
    model.set_discrete_metadata(audio[0], "forced", True)
    model.generate_plan()
    settle(model)
    assert model.plan and model.plan.intrinsically_valid
    assert (
        sum(
            dict(s.output_disposition).get("forced", 0)
            for s in model.plan.included
            if s.source_stream.kind == "audio"
        )
        == 1
    )
    model.reset_track_metadata(audio[1])
    assert (
        next(s for s in model.intent.selections if s.reference == audio[0]).metadata.forced is False
    )
    model.reset_all_metadata()
    model.generate_plan()
    settle(model)
    assert model.plan and any(i.code == "CONFLICTING_FORCED_FLAGS" for i in model.plan.issues)
    assert model.intent.sources == (source,)


def test_defaults_are_optional_and_reselecting_one_never_clears_it(
    model: DesktopController,
) -> None:
    audio = [
        s.reference for s in model.intent.selections if model.stream(s.reference).kind == "audio"
    ]
    model.edit_track(model.intent.selections[-1].reference, include=False)
    model.generate_plan()
    settle(model)
    assert model.plan and model.plan.intrinsically_valid
    assert not any(dict(s.output_disposition).get("default", 0) for s in model.plan.included)
    for _ in range(2):
        model.set_discrete_metadata(audio[0], "default", True)
    assert (
        next(s for s in model.intent.selections if s.reference == audio[0]).metadata.default is True
    )
    assert (
        next(s for s in model.intent.selections if s.reference == audio[1]).metadata.default is None
    )
