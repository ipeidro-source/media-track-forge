"""Local source snapshot for the desktop and Windows distribution tools."""

import hashlib
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from mediatrack_forge import __version__
from mediatrack_forge.infrastructure.subprocess_options import quiet_creation_flags

PACKAGE = Path(__file__).resolve().parent
RESOURCE = "build-identity.json"
INPUTS = (
    "src/mediatrack_forge/*.py",
    "src/mediatrack_forge/app.ico",
    "pyproject.toml",
    "uv.lock",
    ".python-version",
    "scripts/build_windows.py",
    "scripts/desktop_entry.py",
    "scripts/windows_licenses.py",
)


@dataclass(frozen=True)
class BuildIdentity:
    """Commit, state and fingerprint of the sources of the running build."""

    packaged: bool
    commit: str | None = None
    dirty: bool | None = None
    fingerprint: str | None = None

    def __post_init__(self) -> None:
        if self.commit is None and self.dirty is None and self.fingerprint is None:
            return
        if (
            not isinstance(self.commit, str)
            or not re.fullmatch("[0-9a-f]{40}", self.commit)
            or type(self.dirty) is not bool
            or not isinstance(self.fingerprint, str)
            or not re.fullmatch("[0-9a-f]{12}", self.fingerprint)
        ):
            raise ValueError("Invalid source identity.")

    @property
    def header(self) -> str:
        """Return the short identity shown in the window."""
        kind = "Packaged" if self.packaged else "Development"
        if self.commit is None:
            return f"v{__version__} · {kind} · source unknown"
        state = "dirty" if self.dirty else "clean"
        return f"v{__version__} · {kind} · {self.commit[:8]} · {state}"

    @property
    def details(self) -> str:
        """Return the identity and fingerprint used in technical reports."""
        return f"Build: {self.header}\nSource fingerprint: {self.fingerprint or 'unknown'}"

    def metadata(self) -> dict[str, object]:
        """Return the identity as provenance fields."""
        return {
            "version": __version__,
            "source_commit": self.commit,
            "source_dirty": self.dirty,
            "source_fingerprint": self.fingerprint,
        }

    def encoded(self) -> bytes:
        """Return the identity as the JSON resource of the executable."""
        return json.dumps(self.metadata(), sort_keys=True).encode("ascii")


def _git(root: Path, *args: str) -> bytes:
    # Do not let an unrelated launch directory or parent Git process select the checkout.
    env = os.environ.copy()
    for key in (
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_INDEX_FILE",
        "GIT_COMMON_DIR",
        "GIT_OBJECT_DIRECTORY",
    ):
        env.pop(key, None)
    env.update(GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0")
    executable = "git"
    if sys.platform == "win32":
        for folder in os.get_exec_path():
            candidate = Path(folder) / "git.exe"
            if candidate.is_absolute() and candidate.is_file():
                executable = str(candidate)
                break
        else:
            raise FileNotFoundError("Git unavailable.")
    return subprocess.check_output(
        [executable, "--no-optional-locks", "-c", "core.fsmonitor=false", *args],
        cwd=root,
        stdin=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=quiet_creation_flags(),
        timeout=2,
        env=env,
    )


def _fingerprint(root: Path) -> str:
    names = _git(
        root, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *INPUTS
    )
    if not names.endswith(b"\0") or len(names) > 256 * 1024:
        raise ValueError("Source inventory unavailable.")
    digest = hashlib.sha256()
    remaining = 16 * 1024 * 1024
    for name in sorted(set(names[:-1].split(b"\0"))):
        path = root / name.decode("utf-8")
        if not path.resolve().is_relative_to(root) or path.is_symlink():
            raise ValueError("Unexpected source location.")
        if not path.exists():  # Unstaged deletion of a tracked file.
            continue
        size = path.stat().st_size
        if not path.is_file() or size > remaining:
            raise ValueError("Source exceeds fingerprint budget.")
        with path.open("rb") as stream:
            content = stream.read(size + 1)
        if len(content) != size:
            raise ValueError("Source changed during fingerprinting.")
        remaining -= size
        digest.update(name + b"\0" + hashlib.sha256(content).digest())
    return digest.hexdigest()[:12]


def checkout_identity(root: Path, *, packaged: bool) -> BuildIdentity:
    """Strict for construction and verification. Only the desktop may fall back."""
    if not (root / ".git").exists():
        raise ValueError("No project checkout.")
    commit = _git(root, "rev-parse", "--verify", "HEAD").decode("ascii").strip()
    dirty = bool(_git(root, "status", "--porcelain", "--untracked-files=normal"))
    return BuildIdentity(packaged, commit, dirty, _fingerprint(root))


def startup_identity() -> BuildIdentity:
    """Read once when the desktop starts. Frozen applications never consult Git."""
    packaged = bool(getattr(sys, "frozen", False))
    try:
        if not packaged:
            return checkout_identity(PACKAGE.parents[1], packaged=False)
        with (PACKAGE / RESOURCE).open("rb") as stream:
            raw = stream.read(512)
        data = json.loads(raw)
        identity = BuildIdentity(
            True, data["source_commit"], data["source_dirty"], data["source_fingerprint"]
        )
        if identity.encoded() == raw:
            return identity
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError):
        pass
    return BuildIdentity(packaged)
