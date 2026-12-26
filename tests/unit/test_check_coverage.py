import json
import runpy
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/check_coverage.py"


def write_report(path: Path, lines: int, branches: int) -> Path:
    totals = {
        "covered_lines": lines,
        "num_statements": 1000,
        "covered_branches": branches,
        "num_branches": 1000,
    }
    path.write_text(json.dumps({"totals": totals}), encoding="utf-8")
    return path


def check(monkeypatch: pytest.MonkeyPatch, *args: object) -> None:
    monkeypatch.setattr(sys, "argv", ["check_coverage.py", *map(str, args)])
    runpy.run_path(str(SCRIPT), run_name="__main__")


@pytest.fixture(autouse=True)
def summary(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    path = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(path))
    return path


@pytest.mark.parametrize(("lines", "branches"), [(800, 700), (799, 699), (900, 700)])
def test_accepts_coverage_within_the_tolerance(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, summary: Path, lines: int, branches: int
) -> None:
    current = write_report(tmp_path / "current.json", lines, branches)
    baseline = write_report(tmp_path / "baseline.json", 800, 700)

    check(monkeypatch, current, "--baseline", baseline)

    assert f"| line | {lines / 10:.2f}% | 80.00% |" in summary.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("lines", "branches", "kinds"),
    [(798, 700, "line"), (900, 698, "branch"), (798, 698, "line, branch")],
)
def test_rejects_a_drop_unless_the_owner_accepts_it(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    lines: int,
    branches: int,
    kinds: str,
) -> None:
    current = write_report(tmp_path / "current.json", lines, branches)
    baseline = write_report(tmp_path / "baseline.json", 800, 700)

    with pytest.raises(SystemExit, match=f"points: {kinds}$"):
        check(monkeypatch, current, "--baseline", baseline)

    check(monkeypatch, current, "--baseline", baseline, "--accept-drop")
    assert "::warning::Coverage drops" in capsys.readouterr().out


def test_missing_baseline_passes_with_a_warning(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    current = write_report(tmp_path / "current.json", 800, 700)

    check(monkeypatch, current, "--baseline", tmp_path / "missing.json")
    assert "::warning::No coverage baseline" in capsys.readouterr().out

    check(monkeypatch, current)
    assert "::warning::" not in capsys.readouterr().out
