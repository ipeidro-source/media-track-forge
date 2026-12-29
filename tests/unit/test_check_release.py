"""Check what the release workflow accepts before and after it publishes."""

import json
import runpy
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MAIN = runpy.run_path(str(ROOT / "scripts/check_release.py"))["main"]
SCRIPT = MAIN.__globals__
VERSION = SCRIPT["project_version"]()
TAG = f"v{VERSION}"
OLD = "v0.0.1"


def git(*arguments: str) -> str:
    """Run Git in the current directory with a synthetic identity."""
    identity = ("-c", "user.name=test", "-c", "user.email=test@example.invalid")
    settings = ("-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false")
    return subprocess.check_output(["git", *identity, *settings, *arguments], text=True).strip()


class GitHub:
    """Answers of the GitHub API, and the files that the workflow gives to the script."""

    def __init__(self, directory: Path) -> None:
        self.published = [OLD]
        self.tags = {OLD: "0" * 40}
        self.hidden_reads = 0
        self.output = directory / "output.txt"
        self.summary = directory / "summary.md"

    def api(self, path: str, *options: str) -> str:
        if path.startswith("releases"):
            return "".join(f"{tag}\n" for tag in self.published)
        if self.hidden_reads:
            self.hidden_reads -= 1
            return "[]"
        prefix = path.removeprefix("git/matching-refs/tags/")
        found = [(tag, sha) for tag, sha in self.tags.items() if tag.startswith(prefix)]
        return json.dumps([{"ref": f"refs/tags/{t}", "object": {"sha": s}} for t, s in found])


@pytest.fixture
def github(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> GitHub:
    """Simulate "Run workflow" on main, two commits after the last release."""
    monkeypatch.chdir(tmp_path)
    git("init", "--quiet")
    git("commit", "--quiet", "--allow-empty", "--message", "old change")
    git("tag", OLD)
    git("commit", "--quiet", "--allow-empty", "--message", "feat: first")
    git("commit", "--quiet", "--allow-empty", "--message", "fix: second")
    fake = GitHub(tmp_path)
    monkeypatch.setenv("GITHUB_OUTPUT", str(fake.output))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(fake.summary))
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setenv("GITHUB_SHA", git("rev-parse", "HEAD"))
    monkeypatch.setenv("RELEASE_VERSION", VERSION)
    monkeypatch.setitem(SCRIPT, "gh_api", fake.api)
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    return fake


def test_validation_gives_the_tag_and_shows_what_will_be_published(github: GitHub) -> None:
    MAIN(["validate"])
    assert github.output.read_text(encoding="utf-8") == f"tag={TAG}\n"
    summary = github.summary.read_text(encoding="utf-8")
    assert TAG in summary and git("rev-parse", "HEAD") in summary
    assert f"Changes since {OLD}:\n\n- fix: second\n- feat: first\n" in summary
    assert "old change" not in summary


def test_the_first_release_has_no_previous_one(github: GitHub) -> None:
    github.published.clear()
    MAIN(["validate"])
    assert "It is the first release." in github.summary.read_text(encoding="utf-8")


def test_the_second_check_writes_nothing(github: GitHub) -> None:
    MAIN(["recheck"])
    assert not github.output.exists() and not github.summary.exists()


@pytest.mark.parametrize("requested", ["", "0.0.0", TAG, f"{VERSION}\n", f"{VERSION}; exit 0"])
def test_another_version_is_rejected(
    github: GitHub, monkeypatch: pytest.MonkeyPatch, requested: str
) -> None:
    monkeypatch.setenv("RELEASE_VERSION", requested)
    with pytest.raises(SystemExit, match="is not the project one"):
        MAIN(["validate"])
    assert not github.output.exists()


def test_a_project_version_with_another_format_is_rejected(
    github: GitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(SCRIPT, "project_version", lambda: "1.2.3rc1")
    monkeypatch.setenv("RELEASE_VERSION", "1.2.3rc1")
    with pytest.raises(SystemExit, match="is not like"):
        MAIN(["validate"])


@pytest.mark.parametrize("ref", ["", "refs/heads/other", "refs/heads/main2", f"refs/tags/{TAG}"])
def test_only_main_is_accepted(github: GitHub, monkeypatch: pytest.MonkeyPatch, ref: str) -> None:
    monkeypatch.setenv("GITHUB_REF", ref)
    with pytest.raises(SystemExit, match="must run on main"):
        MAIN(["validate"])
    assert not github.output.exists()


@pytest.mark.parametrize("step", ["validate", "recheck"])
def test_a_published_version_is_rejected(github: GitHub, step: str) -> None:
    github.published.append(TAG)
    with pytest.raises(SystemExit, match=f"The release {TAG} already exists"):
        MAIN([step])
    assert not github.output.exists()


@pytest.mark.parametrize("step", ["validate", "recheck"])
def test_a_tag_without_a_release_is_rejected(github: GitHub, step: str) -> None:
    github.tags[TAG] = git("rev-parse", "HEAD")
    with pytest.raises(SystemExit, match=f"The tag {TAG} already exists"):
        MAIN([step])
    assert not github.output.exists()


def test_a_tag_that_only_starts_with_the_same_text_is_ignored(github: GitHub) -> None:
    github.tags[f"{TAG}0"] = "0" * 40
    MAIN(["validate"])
    assert github.output.is_file()


@pytest.mark.parametrize("hidden", [0, 3])
def test_the_tag_must_point_to_the_published_commit(github: GitHub, hidden: int) -> None:
    github.tags[TAG] = git("rev-parse", "HEAD")
    github.hidden_reads = hidden
    MAIN(["verify-tag"])


@pytest.mark.parametrize("target", [None, "0" * 40])
def test_a_missing_or_different_tag_is_an_error(github: GitHub, target: str | None) -> None:
    if target:
        github.tags[TAG] = target
    with pytest.raises(SystemExit, match="check the release"):
        MAIN(["verify-tag"])
