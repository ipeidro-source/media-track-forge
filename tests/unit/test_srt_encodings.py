"""Deterministic strict decoding, limits and controlled diagnostics use synthetic text."""

import codecs
import hashlib
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from mediatrack_forge.application.external_subtitles import ExternalSubtitleService
from mediatrack_forge.application.inspection import (
    InvalidInputError,
    ProbeTimeoutError,
    snapshot_source,
)
from mediatrack_forge.domain.execution import ExecutionFailure
from mediatrack_forge.domain.subtitle_import import SubtitleImportError
from mediatrack_forge.infrastructure import srt
from mediatrack_forge.infrastructure.staging import PrivateStagingStore

TEXT = "1\n00:00:00,000 --> 00:00:00,200\n\u00a1Qu\u00e9 caf\u00e9!\nSynthetic second line\n"
ENCODED = [
    ("utf-8", TEXT.encode(), None),
    ("utf-8-sig", TEXT.encode("utf-8-sig"), None),
    ("utf-16-le", codecs.BOM_UTF16_LE + TEXT.encode("utf-16-le"), None),
    ("utf-16-be", codecs.BOM_UTF16_BE + TEXT.encode("utf-16-be"), None),
    ("windows-1252", TEXT.encode("cp1252"), "windows-1252"),
    ("iso-8859-1", TEXT.encode("latin-1"), "iso-8859-1"),
]


@pytest.mark.parametrize("effective,data,selected", ENCODED)
@pytest.mark.parametrize("crlf", [False, True])
def test_supported_encodings_are_lossless_original_bound_and_immutable(
    tmp_path: Path, effective: str, data: bytes, selected: str | None, crlf: bool
) -> None:
    if crlf:
        value = TEXT.replace("\n", "\r\n")
        data = (
            codecs.BOM_UTF16_LE + value.encode(effective)
            if effective == "utf-16-le"
            else codecs.BOM_UTF16_BE + value.encode(effective)
            if effective == "utf-16-be"
            else value.encode(effective)
        )
    path = tmp_path / "synthetic.srt"
    path.write_bytes(data)
    document = srt.read_srt(path, selected)
    assert document.encoding == effective
    assert document.source == snapshot_source(path)
    assert document.source_sha256 == hashlib.sha256(data).hexdigest()
    assert document.normalized == TEXT.encode()
    assert document.cues[0].text == "\u00a1Qu\u00e9 caf\u00e9!\nSynthetic second line"
    assert (document.cues[0].start_ms, document.cues[0].end_ms) == (0, 200)
    assert path.read_bytes() == data


@pytest.mark.parametrize(
    "data,encoding,code",
    [
        (TEXT.encode("cp1252"), None, "SRT_ENCODING_REQUIRED"),
        (
            TEXT.replace("caf\u00e9", "\u20ac\u201ccafe\u201d").encode("cp1252"),
            "iso-8859-1",
            "SRT_CUE_INVALID",
        ),
        (b"\xff\xfe\0\0", None, "SRT_ENCODING_UNSUPPORTED"),
        (b"\0\0\xfe\xff", None, "SRT_ENCODING_UNSUPPORTED"),
        (b"+/v8synthetic", None, "SRT_ENCODING_UNSUPPORTED"),
        (b"\xff\xfe\x01", None, "SRT_ENCODING_INVALID"),
        (b"\xef\xbb\xbf\xff", None, "SRT_ENCODING_INVALID"),
        (b"\x81", "windows-1252", "SRT_ENCODING_INVALID"),
        (TEXT.encode(), "arbitrary", "SRT_ENCODING_UNSUPPORTED"),
        (b"empty structure", None, "SRT_STRUCTURE_INVALID"),
        (TEXT.replace("00:00:00,200", "00:70:00,200").encode(), None, "SRT_CUE_INVALID"),
        (TEXT.replace("Synthetic", "\0Synthetic").encode(), None, "SRT_CUE_INVALID"),
        (TEXT.replace("Synthetic", "\x0bSynthetic").encode(), None, "SRT_CUE_INVALID"),
    ],
)
def test_actionable_categories_without_private_text(
    tmp_path: Path, data: bytes, encoding: str | None, code: str
) -> None:
    path = tmp_path / "synthetic.srt"
    path.write_bytes(data)
    with pytest.raises(SubtitleImportError) as caught:
        srt.read_srt(path, encoding)
    assert caught.value.code == code
    assert str(path) not in caught.value.message and "caf" not in caught.value.message


def test_ascii_is_safe_utf8_text_resolution_not_encoding_identification(tmp_path: Path) -> None:
    path = tmp_path / "synthetic.srt"
    path.write_text(TEXT.replace("\u00a1Qu\u00e9 caf\u00e9!", "ASCII only"), encoding="ascii")
    auto = srt.read_srt(path)
    assert auto.encoding == "utf-8"
    assert srt.read_srt(path, "windows-1252").normalized == auto.normalized


def test_decoding_legacy_punctuation_requires_an_explicit_valid_choice(tmp_path: Path) -> None:
    path = tmp_path / "synthetic.srt"
    text = TEXT.replace("caf\u00e9", "\u20ac\u201ccaf\u00e9\u201d")
    path.write_bytes(text.encode("cp1252"))
    assert "\u20ac\u201c" in srt.read_srt(path, "windows-1252").cues[0].text


def test_limits_unreadable_source_and_change_diagnostics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "synthetic.srt"
    with pytest.raises(SubtitleImportError, match="SRT_UNREADABLE"):
        srt.read_srt(path)
    path.write_bytes(TEXT.replace("Synthetic second line", "\u00e9" * 40).encode("cp1252"))
    monkeypatch.setattr(srt, "MAX_SRT_BYTES", path.stat().st_size)
    with pytest.raises(SubtitleImportError, match="SRT_LIMIT_EXCEEDED"):
        srt.read_srt(path, "windows-1252")
    monkeypatch.setattr(srt, "MAX_SRT_BYTES", 8 * 1024 * 1024)
    path.write_bytes((TEXT + "\n" + TEXT).encode())
    monkeypatch.setattr(srt, "MAX_CUES", 1)
    with pytest.raises(SubtitleImportError, match="SRT_LIMIT_EXCEEDED"):
        srt.read_srt(path)
    monkeypatch.setattr(srt, "MAX_CUES", 100_000)
    before = snapshot_source(path)
    monkeypatch.setattr(
        srt,
        "snapshot_source",
        Mock(
            side_effect=[
                before,
                before,
                replace(before, modified_time_ns=before.modified_time_ns + 1),
            ]
        ),
    )
    with pytest.raises(SubtitleImportError, match="SRT_SOURCE_CHANGED"):
        srt.read_srt(path)


def test_owned_normalized_input_release_retains_recovery_until_safe_cleanup(tmp_path: Path) -> None:
    stage = PrivateStagingStore().allocate(tmp_path / "result.mkv")
    normalized = stage.add_input(TEXT.encode())
    assert normalized.parent == stage.path.parent
    assert normalized.read_bytes() == TEXT.encode()
    stage.release()
    assert normalized.exists() and stage.path.exists()
    stage.cleanup()
    assert not normalized.parent.exists()


@pytest.mark.parametrize(
    "error,code",
    [
        (InvalidInputError("private source details"), "SRT_UNREADABLE"),
        (ProbeTimeoutError("private vendor details"), "SRT_PROBE_FAILED"),
    ],
)
def test_probe_access_and_operational_failures_are_distinct(
    tmp_path: Path, error: Exception, code: str
) -> None:
    path = tmp_path / "synthetic.srt"
    path.write_bytes(TEXT.encode())
    inspector = Mock()
    inspector.inspect.side_effect = error
    with pytest.raises(SubtitleImportError) as caught:
        ExternalSubtitleService(inspector).import_srt(path)
    assert caught.value.code == code
    assert "private" not in caught.value.message


def test_normalized_input_tampering_blocks_publication_and_foreign_deletion(tmp_path: Path) -> None:
    stage = PrivateStagingStore().allocate(tmp_path / "result.mkv")
    normalized = stage.add_input(TEXT.encode())
    normalized.write_bytes(b"foreign replacement content")
    with pytest.raises(ExecutionFailure, match="STAGING_OWNERSHIP_LOST"):
        stage.publish(tmp_path / "result.mkv")
    with pytest.raises(ExecutionFailure):
        stage.cleanup()
    assert normalized.read_bytes() == b"foreign replacement content"
    assert not (tmp_path / "result.mkv").exists()
