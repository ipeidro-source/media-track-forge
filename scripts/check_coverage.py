"""Summarize test coverage and reject a drop from the baseline of main."""

import argparse
import json
import os
from pathlib import Path

# Percentage points. Absorbs small differences between runs of the same code.
TOLERANCE = 0.1


def read_percentages(report: Path) -> dict[str, float]:
    """Return the line and branch percentages of a coverage.py JSON report."""
    totals = json.loads(report.read_text(encoding="utf-8"))["totals"]
    return {
        "line": 100 * totals["covered_lines"] / totals["num_statements"],
        "branch": 100 * totals["covered_branches"] / totals["num_branches"],
    }


def find_drops(current: dict[str, float], baseline: dict[str, float]) -> list[str]:
    """Return the kinds of coverage that fall by more than the tolerance."""
    # Rounding keeps a drop of exactly the tolerance acceptable in floating point.
    return [kind for kind in current if round(baseline[kind] - current[kind], 6) > TOLERANCE]


def format_summary(current: dict[str, float], baseline: dict[str, float] | None) -> str:
    """Return a Markdown table with the coverage and its change from the baseline."""
    lines = ["| Coverage | This run | main | Change |", "|---|---|---|---|"]
    for kind, value in current.items():
        if baseline is None:
            lines.append(f"| {kind} | {value:.2f}% | - | - |")
        else:
            change = value - baseline[kind]
            lines.append(f"| {kind} | {value:.2f}% | {baseline[kind]:.2f}% | {change:+.2f} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    """Write the summary, and exit with an error if coverage drops without approval."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="JSON report of this run")
    parser.add_argument("--baseline", type=Path, help="JSON report of main")
    parser.add_argument("--accept-drop", action="store_true", help="report a drop without failing")
    args = parser.parse_args()

    current = read_percentages(args.report)
    has_baseline = args.baseline is not None and args.baseline.is_file()
    baseline = read_percentages(args.baseline) if has_baseline else None
    summary = format_summary(current, baseline)
    print(summary)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(path).open("a", encoding="utf-8") as stream:
            stream.write(summary)

    if baseline is None:
        if args.baseline is not None:
            print("::warning::No coverage baseline from main; nothing to compare with.")
        return
    if drops := find_drops(current, baseline):
        message = f"Coverage drops by more than {TOLERANCE} points: {', '.join(drops)}"
        if not args.accept_drop:
            raise SystemExit(message)
        print(f"::warning::{message}. Accepted by the owner.")


if __name__ == "__main__":
    main()
