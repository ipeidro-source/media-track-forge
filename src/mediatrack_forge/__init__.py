"""MediaTrack Forge package and application version."""

from importlib.metadata import version

# pyproject.toml is the only place that declares the version.
__version__ = version("mediatrack-forge")
