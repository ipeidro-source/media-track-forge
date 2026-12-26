"""Small injectable boundaries for inspection, process, validation and owned storage."""

from pathlib import Path
from typing import Protocol

from mediatrack_forge.domain.execution import ProcessOutcome, ValidationReport
from mediatrack_forge.domain.media import MediaAsset
from mediatrack_forge.domain.planning import OperationPlan


class Inspector(Protocol):
    """Reads the streams and metadata of a media file."""

    def inspect(self, path: str | Path, *, timeout_seconds: float = 30.0) -> MediaAsset:
        """Return an immutable snapshot of a media file."""
        ...


class ProcessRunner(Protocol):
    """Runs FFmpeg with a time limit."""

    def run(self, arguments: tuple[str, ...], timeout_seconds: float) -> ProcessOutcome:
        """Run the argument array and return its outcome."""
        ...


class OwnedStage(Protocol):
    """Private temporary output that belongs to one operation."""

    @property
    def path(self) -> Path:
        """Return the path of the staged output."""
        ...

    def verify(self) -> None:
        """Raise an error if the staged files are no longer the ones created here."""
        ...

    def add_input(self, content: bytes) -> Path:
        """Store normalized subtitles as a private input and return their path."""
        ...

    def flush(self) -> None:
        """Write the staged output to disk."""
        ...

    def publish(self, destination: Path) -> None:
        """Publish the staged output without replacing an existing destination."""
        ...

    def cleanup(self) -> None:
        """Remove the staged files after checking that they are still owned."""
        ...

    def release(self) -> None:
        """Close the resources without removing the staged files."""
        ...


class StagingStore(Protocol):
    """Creates private stages."""

    def allocate(self, destination: Path) -> OwnedStage:
        """Create a private stage next to the destination."""
        ...


class OutputValidator(Protocol):
    """Compares a staged output with its plan."""

    def validate(
        self, plan: OperationPlan, path: Path, inspector: Inspector, timeout_seconds: float
    ) -> ValidationReport:
        """Return the checks of the staged output against the plan."""
        ...
