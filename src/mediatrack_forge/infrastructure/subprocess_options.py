"""Shared flags for non-interactive children; preserve containment and caller flags."""

import os
import subprocess

WINDOWS = os.name == "nt"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)


def quiet_creation_flags(existing: int = 0) -> int:
    """Add the flag that hides console windows on Windows."""
    return existing | NO_WINDOW if WINDOWS else existing
