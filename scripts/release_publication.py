"""Verify and publish exact CI artifacts; never rebuild, retag or replace release assets."""

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.check_windows_exe import check_payload
from scripts.package_release import sha256, validate_zip, verify_checksums

TAG_PATTERN = r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
SHA_PATTERN = r"[0-9a-f]{40}"
DIGEST_PATTERN = r"sha256:[0-9a-f]{64}"
NOTICES = {
    "LICENSE.txt",
    "THIRD_PARTY_NOTICES.txt",
    "THIRD_PARTY_COMPONENTS.json",
    "PORTABLE-USAGE.md",
}
ONEFILE = {"MediaTrackForge.exe", *NOTICES}
MANIFESTS = {"SHA256SUMS.txt", "PROVENANCE.json"}
RELEASE_METADATA = {"CI-SHA256SUMS.txt", "RELEASE-PROVENANCE.json", *MANIFESTS}
CI_JOBS = {
    "changes",
    "Workflow validation",
    "OpenSpec",
    "Test (windows-2025, Python 3.11)",
    "Test (windows-2025, Python 3.12)",
    "Test (windows-2025, Python 3.13)",
    "Test (ubuntu-24.04, Python 3.12)",
    "Coverage",
    "Windows distributions",
    "CI result",
}

# GitHub can take a few seconds to list what was just created (Issue #39).
VISIBILITY_DELAYS = (1, 2, 4, 8, 15)


class ReleaseError(ValueError):
    """Controlled release-policy failure safe for workflow logs."""


def require(condition: bool, message: str) -> None:
    """Raise ``ReleaseError`` with a safe message unless the condition holds."""
    if not condition:
        raise ReleaseError(message)


def positive_id(value: str) -> int:
    """Parse a positive decimal identity."""
    require(re.fullmatch(r"[1-9][0-9]*", value) is not None, "Invalid numeric identity")
    return int(value)


def version_from_tag(tag: str) -> str:
    """Return the version of a strict ``vX.Y.Z`` tag."""
    match = re.fullmatch(TAG_PATTERN, tag)
    if match is None or any(int(part) > 65535 for part in match.groups()):
        raise ReleaseError("Invalid version tag")
    return tag[1:]


def git(*args: str) -> str:
    """Run Git and return its trimmed standard output."""
    from mediatrack_forge.infrastructure.subprocess_options import quiet_creation_flags

    return subprocess.check_output(
        ["git", *args], text=True, stderr=subprocess.PIPE, creationflags=quiet_creation_flags()
    ).strip()


def gh(*args: str, payload: dict[str, Any] | None = None) -> str:
    """Run the GitHub CLI, with an optional JSON body, and return its standard output."""
    from mediatrack_forge.infrastructure.subprocess_options import quiet_creation_flags

    command = ["gh", *args]
    if payload is not None:
        command += ["--input", "-"]
    result = subprocess.run(
        command,
        input=json.dumps(payload) if payload is not None else None,
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
        creationflags=quiet_creation_flags(),
    )
    return result.stdout


def api(endpoint: str, method: str = "GET", payload: dict[str, Any] | None = None) -> Any:
    """Call a GitHub REST endpoint and return the decoded response."""
    return json.loads(gh("api", "--method", method, endpoint, payload=payload))


def pages(endpoint: str) -> list[dict[str, Any]]:
    """Return the items of every page of a GitHub list endpoint."""
    result: list[list[dict[str, Any]]] = json.loads(
        gh("api", "--paginate", "--slurp", endpoint + "?per_page=100")
    )
    return [item for page in result for item in page]


def repo() -> str:
    """Return the validated ``owner/name`` of the current repository."""
    name = os.environ["GITHUB_REPOSITORY"]
    require(re.fullmatch(r"[\w.-]+/[\w.-]+", name) is not None, "Invalid repository")
    return name


def output(**values: str) -> None:
    """Write single-line values to the GitHub Actions step output."""
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as file:
        for key, value in values.items():
            require("\n" not in value and "\r" not in value, "Invalid workflow output")
            file.write(f"{key}={value}\n")


@dataclass(frozen=True)
class Target:
    """Exact tag, version, commit and CI run that a release publishes."""

    tag: str
    version: str
    commit: str
    run_id: int

    @property
    def portable(self) -> str:
        """Return the file name of the portable ZIP."""
        return f"MediaTrackForge-{self.version}-Windows-x64-portable.zip"


def target_from_env() -> Target:
    """Build the target that an earlier job validated from the environment."""
    tag = os.environ["TAG"]
    version = version_from_tag(tag)
    commit = os.environ["TARGET_COMMIT"]
    require(version == os.environ["VERSION"], "Version mismatch")
    require(re.fullmatch(SHA_PATTERN, commit) is not None, "Invalid target commit")
    return Target(tag, version, commit, positive_id(os.environ["SOURCE_RUN_ID"]))


def require_live_tag(target: Target) -> None:
    """Check that the remote tag still points to the target commit."""
    obj = api(f"repos/{repo()}/git/ref/tags/{target.tag}")["object"]
    for _ in range(8):
        if obj["type"] == "commit":
            require(obj["sha"] == target.commit, "Remote tag moved")
            return
        require(obj["type"] == "tag", "Invalid tag object")
        require(re.fullmatch(SHA_PATTERN, obj["sha"]) is not None, "Invalid tag identity")
        obj = api(f"repos/{repo()}/git/tags/{obj['sha']}")["object"]
    raise ReleaseError("Unsupported tag nesting")


def resolve_target() -> None:
    """Validate the tag, version and ancestry, and write the target as step output."""
    tag = os.environ["TAG"]
    version = version_from_tag(tag)
    event = os.environ["GITHUB_EVENT_NAME"]
    ref = os.environ["GITHUB_REF"]
    require(
        (event == "workflow_dispatch" and ref == "refs/heads/main")
        or (event == "push" and ref == f"refs/tags/{tag}"),
        "Release must originate from main dispatch or the exact tag",
    )
    commit = git("rev-parse", f"refs/tags/{tag}^{{commit}}")
    require(re.fullmatch(SHA_PATTERN, commit) is not None, "Invalid target commit")
    git("merge-base", "--is-ancestor", commit, "refs/remotes/origin/main")
    source = git("show", f"{commit}:src/mediatrack_forge/__init__.py")
    versions = re.findall(r"^__version__\s*=\s*['\"]([^'\"]+)['\"]\s*$", source, re.M)
    require(versions == [version], "Tag does not match the canonical version")
    run_id = positive_id(os.environ["SOURCE_RUN_ID"])
    if event == "push":
        require(git("rev-parse", "HEAD") == commit, "Tag checkout mismatch")
        require(run_id == positive_id(os.environ["GITHUB_RUN_ID"]), "Run mismatch")
    require_live_tag(Target(tag, version, commit, run_id))
    output(tag=tag, version=version, commit=commit, run_id=str(run_id))


def require_full_jobs(jobs: list[dict[str, Any]]) -> None:
    """Require that every CI job, and each mandatory step, ran and succeeded."""
    by_name = {job["name"]: job for job in jobs}
    require(len(jobs) == len(by_name), "Duplicate CI jobs")
    require(set(by_name) == CI_JOBS, "Unexpected CI graph")
    require(all(job["conclusion"] == "success" for job in jobs), "CI did not succeed")
    required_steps = {
        "Test (windows-2025, Python 3.12)": {
            "Mandatory real media integration",
            "Native Windows GUI smoke and interaction",
        },
        "Test (ubuntu-24.04, Python 3.12)": {"Mandatory real media integration"},
        "Windows distributions": {
            "Verify onedir PE, resources and privacy",
            "Test relocated onedir GUI and real operation",
            "Verify onefile PE, resources and privacy",
            "Test relocated onefile GUI and real operation",
            "Package, extract and test the actual ZIP; verify final checksums",
            "Require both artifact identities",
        },
        "CI result": {"Require every planned validation"},
    }
    for job, expected in required_steps.items():
        passed = {s["name"] for s in by_name[job]["steps"] if s["conclusion"] == "success"}
        require(expected <= passed, "Mandatory full CI step did not run successfully")


def check_run(run: dict[str, Any], target: Target, recovery: bool) -> None:
    """Check that a workflow run belongs to the target and is a trusted source."""
    require(run["id"] == target.run_id, "CI run identity mismatch")
    require(run["head_sha"] == target.commit, "CI run is for another commit")
    if recovery:
        require(
            run["path"] == ".github/workflows/ci.yml"
            and run["head_branch"] == "main"
            and run["event"] in {"push", "workflow_dispatch"}
            and run["status"] == "completed"
            and run["conclusion"] == "success",
            "Recovery requires a successful full main CI run",
        )
    else:
        require(
            run["path"] == ".github/workflows/release.yml" and run["event"] == "push",
            "Unexpected reusable CI run",
        )


def select_artifact(
    artifacts: list[dict[str, Any]], target: Target, kind: str, built_id: str
) -> tuple[str, str]:
    """Return the ID and digest of the only trusted artifact of a kind."""
    name = f"MediaTrackForge-{target.version}-Windows-x64-{kind}"
    matches = [item for item in artifacts if item["name"] == name]
    require(len(matches) == 1, "Missing or ambiguous source artifact")
    item = matches[0]
    identifier = str(positive_id(str(item["id"])))
    digest = str(item.get("digest", ""))
    require(not built_id or identifier == built_id, "Artifact does not match CI output")
    require(item["expired"] is False, "Source artifact has expired")
    require(re.fullmatch(DIGEST_PATTERN, digest) is not None, "Missing artifact digest")
    require(0 < item["size_in_bytes"] <= 512 * 1024 * 1024, "Invalid artifact size")
    run = item["workflow_run"]
    require(
        run["id"] == target.run_id
        and run["head_sha"] == target.commit
        and run["repository_id"] == run["head_repository_id"],
        "Artifact source identity mismatch",
    )
    return identifier, digest


def select() -> None:
    """Select the tested artifacts of the source run and write them as step output."""
    target = target_from_env()
    recovery = os.environ["GITHUB_EVENT_NAME"] == "workflow_dispatch"
    endpoint = f"repos/{repo()}/actions/runs/{target.run_id}"
    run = api(endpoint)
    check_run(run, target, recovery)
    if recovery:
        attempt = positive_id(str(run["run_attempt"]))
        response = api(f"{endpoint}/attempts/{attempt}/jobs?per_page=100")
        require(response["total_count"] == len(response["jobs"]), "Incomplete CI evidence")
        require_full_jobs(response["jobs"])
    else:
        require(target.run_id == positive_id(os.environ["GITHUB_RUN_ID"]), "Wrong run")
    response = api(f"{endpoint}/artifacts?per_page=100")
    artifacts = response["artifacts"]
    require(response["total_count"] == len(artifacts), "Incomplete artifact inventory")
    for kind in ("onefile", "portable"):
        built = os.environ[f"BUILT_{kind.upper()}"]
        require(recovery or bool(built), "Missing reusable CI artifact output")
        identifier, digest = select_artifact(artifacts, target, kind, built)
        output(**{f"{kind}_id": identifier, f"{kind}_digest": digest})


def inventory(directory: Path) -> set[str]:
    """List the relative paths of the files in a directory; reject links and special files."""
    result: set[str] = set()
    for path in directory.rglob("*"):
        require(not path.is_symlink(), "Unexpected symbolic link")
        if path.is_file():
            result.add(path.relative_to(directory).as_posix())
        else:
            require(path.is_dir(), "Unexpected filesystem entry")
    return result


def require_provenance(data: dict[str, Any], target: Target) -> None:
    """Check that the CI provenance matches the target and passed every validation."""
    require(
        data["schema_version"] == 1
        and data["version"] == target.version
        and data["source_commit"] == target.commit
        and data["source_head_commit"] == target.commit
        and data["source_dirty"] is False,
        "Source provenance mismatch",
    )
    validation = data["validation"]
    require(
        all(validation[key] == "passed" for key in ("onedir", "onefile", "extracted_zip"))
        and type(validation["real_packaged_operations"]) is int
        and validation["real_packaged_operations"] >= 6,
        "Missing packaged validation evidence",
    )


def prepare_files(source: Path, destination: Path, target: Target, lineage: dict[str, str]) -> None:
    """Verify the CI artifacts and copy them, with lineage and checksums, for publication."""
    onefile = source / "onefile"
    portable = source / "portable"
    expected_onefile = {"onefile/" + name for name in ONEFILE}
    require(inventory(onefile) == expected_onefile | MANIFESTS, "Unexpected onefile inventory")
    require(inventory(portable) == {target.portable} | MANIFESTS, "Unexpected portable inventory")
    for name in MANIFESTS:
        require(
            (onefile / name).read_bytes() == (portable / name).read_bytes(),
            "Artifacts have different manifests",
        )
    require(not destination.exists(), "Release preparation directory must be new")
    with tempfile.TemporaryDirectory(prefix="mtf-release-") as directory:
        combined = Path(directory) / "combined"
        shutil.copytree(onefile, combined)
        shutil.copyfile(portable / target.portable, combined / target.portable)
        verify_checksums(combined)
        provenance = json.loads((combined / "PROVENANCE.json").read_text(encoding="utf-8"))
        require_provenance(provenance, target)
        require(
            provenance["artifacts"]
            == {
                "onefile/MediaTrackForge.exe": sha256(combined / "onefile/MediaTrackForge.exe"),
                target.portable: sha256(combined / target.portable),
            },
            "Payload provenance mismatch",
        )
        validate_zip(combined / target.portable, Path(directory) / "extracted")
        destination.mkdir()
        for name in ONEFILE:
            shutil.copyfile(combined / "onefile" / name, destination / name)
        for name in (target.portable, "PROVENANCE.json"):
            shutil.copyfile(combined / name, destination / name)
        shutil.copyfile(combined / "SHA256SUMS.txt", destination / "CI-SHA256SUMS.txt")
    for kind in ("onefile", "portable"):
        positive_id(lineage[f"{kind}_id"])
        require(
            re.fullmatch(DIGEST_PATTERN, lineage[f"{kind}_digest"]) is not None,
            "Missing artifact digest",
        )
    evidence = {
        "schema_version": 1,
        "tag": target.tag,
        "version": target.version,
        "source_commit": target.commit,
        "source_run_id": target.run_id,
        "source_artifacts": lineage,
        "signature": "unsigned",
        "qualification": "Automated CI; consumer Windows manual acceptance pending",
    }
    (destination / "RELEASE-PROVENANCE.json").write_text(
        json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    files = sorted(destination.iterdir())
    for file in files:
        check_payload(file.read_bytes())
    (destination / "SHA256SUMS.txt").write_text(
        "".join(f"{sha256(file)}  {file.name}\n" for file in files), encoding="utf-8"
    )
    verify_checksums(destination)


def release_by_tag(tag: str) -> dict[str, Any] | None:
    """Return the only listed release of a tag, or ``None``."""
    releases = [item for item in pages(f"repos/{repo()}/releases") if item["tag_name"] == tag]
    require(len(releases) <= 1, "Ambiguous release")
    return releases[0] if releases else None


def create_draft(target: Target, notes: str) -> dict[str, Any]:
    """Create the draft pre-release once and return it when the release list shows it.

    The identity comes from the creation response, so a delayed list is never read as a
    failed creation, and creation is never repeated. Uploads find a draft through the list.
    """
    payload = {
        "tag_name": target.tag,
        "name": f"MediaTrack Forge {target.tag}",
        "body": notes,
        "draft": True,
        "prerelease": True,
        "generate_release_notes": True,
    }
    try:
        created = api(f"repos/{repo()}/releases", "POST", payload)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        status = re.search(r"HTTP (\d{3})", str(exc.stderr))
        detail = f"HTTP {status[1]}" if status else "no HTTP status"
        raise ReleaseError(
            f"GitHub did not confirm the release creation ({detail}). Check whether a draft "
            "exists before running this job again"
        ) from None
    identifier = positive_id(str(created["id"]))
    require(
        created["tag_name"] == target.tag
        and created["draft"] is True
        and created["prerelease"] is True,
        "Unexpected identity of the created release",
    )
    for delay in (*VISIBILITY_DELAYS, None):
        listed = release_by_tag(target.tag)
        if listed is not None:
            require(listed["id"] == identifier, "Ambiguous release")
            return listed
        if delay is not None:
            time.sleep(delay)
    raise ReleaseError(
        f"Draft release {identifier} was created, but GitHub does not list it yet. "
        "Run only this failed job again; it continues with the same draft"
    )


def uploaded_assets(endpoint: str, directory: Path, expected: set[str]) -> set[str]:
    """Return the verified remote assets, waiting for recent uploads to be listed.

    An asset that differs is an error at once. Only a missing one is worth waiting for.
    """
    for delay in VISIBILITY_DELAYS:
        found = matching_assets(pages(endpoint + "/assets"), directory)
        if found == expected:
            return found
        time.sleep(delay)
    return matching_assets(pages(endpoint + "/assets"), directory)


def matching_assets(assets: list[dict[str, Any]], directory: Path) -> set[str]:
    """Return the names of the remote assets, requiring each one to equal the local file."""
    names: set[str] = set()
    expected = inventory(directory)
    for asset in assets:
        name = asset["name"]
        require(isinstance(name, str) and name not in names, "Invalid release asset name")
        require(name in expected, "Unexpected release asset")
        file = directory / name
        require(
            asset["state"] == "uploaded"
            and asset["size"] == file.stat().st_size
            and asset.get("digest") == "sha256:" + sha256(file),
            "Existing release asset differs; refusing replacement",
        )
        names.add(name)
    return names


def publish(directory: Path, target: Target) -> None:
    """Create or resume the draft, attach the missing files and publish the pre-release."""
    expected = ONEFILE | RELEASE_METADATA | {target.portable}
    require(inventory(directory) == expected, "Unexpected final release inventory")
    verify_checksums(directory)
    provenance = json.loads((directory / "PROVENANCE.json").read_text(encoding="utf-8"))
    require_provenance(provenance, target)
    lineage = json.loads((directory / "RELEASE-PROVENANCE.json").read_text(encoding="utf-8"))
    require(
        lineage["tag"] == target.tag
        and lineage["version"] == target.version
        and lineage["source_commit"] == target.commit
        and lineage["source_run_id"] == target.run_id,
        "Prepared release target mismatch",
    )
    require_live_tag(target)
    git("merge-base", "--is-ancestor", target.commit, "refs/remotes/origin/main")
    notes = (
        "Windows x64 development preview. Download the standalone EXE with its companion "
        "notices, or extract the complete portable ZIP. Python is bundled; FFmpeg and "
        "ffprobe are external requirements on PATH.\n\n"
        "The executable is unsigned; Windows SmartScreen may display a warning. Verify "
        "SHA256SUMS.txt and the download origin. Consumer Windows manual acceptance is "
        "pending. Legacy AVI timestamp and duration limitations remain tracked in Issues.\n\n"
        f"Source commit: {target.commit}\n"
        f"Validated workflow run: https://github.com/{repo()}/actions/runs/{target.run_id}\n"
        "See RELEASE-PROVENANCE.json for exact artifact identities."
    )
    release = release_by_tag(target.tag)
    if release is None:
        release = create_draft(target, notes)
    require(release["prerelease"] is True, "Stable release publication is not authorized")
    identifier = positive_id(str(release["id"]))
    endpoint = f"repos/{repo()}/releases/{identifier}"
    existing = matching_assets(pages(endpoint + "/assets"), directory)
    for name in sorted(expected - existing):
        gh("release", "upload", target.tag, str(directory / name), "--repo", repo())
    require(
        uploaded_assets(endpoint, directory, expected) == expected,
        "Release upload incomplete",
    )
    require_live_tag(target)
    changes: dict[str, Any] = {}
    if not release.get("body"):
        changes["body"] = notes
    if release["draft"]:
        changes.update(draft=False, prerelease=True, make_latest="false")
    if changes:
        api(endpoint, "PATCH", changes)
    final = api(endpoint)
    require(
        final["draft"] is False and final["prerelease"] is True and final["tag_name"] == target.tag,
        "Publication status could not be verified",
    )
    print(f"Verified pre-release: https://github.com/{repo()}/releases/tag/{target.tag}")


def main() -> None:
    """Run one step of the release workflow."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("target", "select", "prepare", "publish"))
    args = parser.parse_args()
    if args.command == "target":
        resolve_target()
    elif args.command == "select":
        select()
    elif args.command == "prepare":
        lineage = {
            f"{kind}_{field}": os.environ[f"{kind.upper()}_{field.upper()}"]
            for kind in ("onefile", "portable")
            for field in ("id", "digest")
        }
        prepare_files(Path("release-input"), Path("release-ready"), target_from_env(), lineage)
    else:
        publish(Path("release-ready"), target_from_env())


if __name__ == "__main__":
    try:
        main()
    except ReleaseError as exc:
        raise SystemExit(str(exc)) from None
    except Exception:
        raise SystemExit("Release verification or publication failed; inspect privately.") from None
