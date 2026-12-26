"""Explicit internal frozen-only harness; not a public media-writing command line."""

import json
import os
import subprocess
import sys
import traceback
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from mediatrack_forge.infrastructure.subprocess_options import NO_WINDOW

if TYPE_CHECKING:
    from mediatrack_forge.ui.window import DesktopWindow


@dataclass
class ConsoleAudit:
    """Count of observed child processes and whether all of them were hidden."""

    count: int = 0
    verified: bool = True


@contextmanager
def console_audit() -> Iterator[ConsoleAudit]:
    """Observe flags while delegating every real spawn unchanged; retain no arguments."""
    original = subprocess.Popen
    audit = ConsoleAudit()

    def observed(*args: Any, **kwargs: Any) -> Any:
        flags = int(kwargs.get("creationflags", 0))
        audit.count += 1
        if os.name == "nt" and (not flags & NO_WINDOW or flags & 0x10):
            audit.verified = False
        return original(*args, **kwargs)

    mutable_module = cast(Any, subprocess)
    mutable_module.Popen = observed
    try:
        yield audit
    finally:
        mutable_module.Popen = original


def failure_context(error: Exception) -> dict[str, object]:
    """Classify a failure without exposing its message."""
    message = str(error).lower()
    category = "GUI_HARNESS"
    for marker, code in (
        ("init.tcl", "TCL_RUNTIME_INITIALIZATION"),
        ("tk.tcl", "TK_RUNTIME_INITIALIZATION"),
        ("no such file", "TK_RESOURCE_ACCESS"),
        ("image", "TK_IMAGE_RESOURCE"),
        ("font", "TK_FONT_RESOURCE"),
        ("bad window path", "TK_WIDGET_LIFETIME"),
        ("invalid command name", "TK_COMMAND_LIFETIME"),
    ):
        if marker in message:
            category = code
            break
    functions = [
        frame.name[:64] if frame.name.isidentifier() else "internal"
        for frame in traceback.extract_tb(error.__traceback__)[-4:]
    ]
    return {"category": category, "functions": functions}


def internal_main(arguments: list[str]) -> int:
    """Run the internal check; it needs a packaged build and an explicit variable."""
    if not getattr(sys, "frozen", False) or os.environ.get("MTF_PACKAGED_SMOKE") != "1":
        return 2
    if len(arguments) != 2 or arguments[0] != "--internal-packaged-smoke":
        return 2
    try:
        return run_smoke(arguments[1])
    except Exception as error:
        request = json.loads(Path(arguments[1]).read_text(encoding="utf-8"))
        Path(request["report"]).write_text(
            json.dumps(
                {
                    "status": "failed",
                    "failure": "GUI_HARNESS",
                    "error_type": type(error).__name__,
                    **failure_context(error),
                }
            ),
            encoding="utf-8",
        )
        return 1


def run_smoke(request_path: str) -> int:
    """Run the requested check with a real window and return the exit code."""
    from mediatrack_forge.ui.window import DesktopWindow

    request = json.loads(Path(request_path).read_text(encoding="utf-8"))
    if request.get("mode") not in ("startup", "operation", "compatibility"):
        return 2
    # Import adapters before observing Popen; their runtime type annotations need its class.
    with console_audit() as audit:
        return _run_smoke(request, DesktopWindow(), audit)


def _run_smoke(request: dict[str, Any], window: "DesktopWindow", audit: ConsoleAudit) -> int:
    from mediatrack_forge.ui.windows_icon import verify_native_identity
    from mediatrack_forge.ui.wizard import Step

    window._internal_smoke = True
    phase = "startup" if request["mode"] == "startup" else "tools"
    processed_event = False
    successful = False
    if phase == "tools":
        window.controller.check_startup_tools()
        window._refresh()

    def finish(ok: bool) -> None:
        nonlocal successful
        successful = ok
        if window.controller.worker.busy:
            window.controller.cancel()
            window.root.after(25, lambda: finish(False))
            return
        if window.controller.recovery_required:
            window.root.quit()
            return
        window.destroy()

    def tick() -> None:
        nonlocal phase, processed_event
        processed_event = True
        model = window.controller
        if model.worker.busy:
            window.root.after(25, tick)
            return
        if model.error or model.recovery_required:
            finish(False)
            return
        if phase == "startup":
            finish(window.root.winfo_exists() == 1)
        elif phase == "tools":
            if not model.tools_ready:
                finish(False)
                return
            model.open_media(request["source"])
            phase = "inspect"
        elif phase == "inspect":
            window.next()
            window.next()
            if request["mode"] == "compatibility":
                model.add_subtitles((request["subtitle"],))
                phase = "subtitle"
            else:
                for selection in model.intent.selections:
                    if model.stream(selection.reference).kind == "audio":
                        model.edit_track(selection.reference, include=False)
                phase = "subtitle"
        elif phase == "subtitle":
            window.container.set("mkv" if request["mode"] == "compatibility" else "mp4")
            window.destination.set(request["destination"])
            window.review_mode("Remux")
            phase = "plan"
        elif phase == "plan":
            if not model.can_authorize or window.wizard.step != Step.REVIEW:
                finish(False)
                return
            window.execute()
            phase = "execute"
        elif phase == "execute":
            result = model.result
            if result is None:
                finish(False)
                return
            finish(
                bool(
                    result.published
                    and result.cleanup_complete
                    and result.validation
                    and result.validation.passed
                )
            )
        if not window._destroyed:
            window.root.after(25, tick)

    def failed_callback(*args: Any) -> None:
        finish(False)

    window.root.report_callback_exception = failed_callback
    # CTk.mainloop performs a native titlebar update which can pump pending timers.
    # Complete CTk's public initialization before arming a timer that may destroy it.
    window.root.update()
    verify_native_identity(window.root)
    if (
        window.build_label.cget("text") != window.build.header
        or not window.build_label.winfo_ismapped()
    ):
        raise ValueError("Missing build identification.")
    # This internal harness never tests focus/keyboard; those native scenarios stay visible.
    window.root.withdraw()
    window.root.after(100, tick)
    window.root.mainloop()
    successful = successful and audit.verified and (request["mode"] == "startup" or audit.count > 0)
    report = {
        "status": "ok" if successful else "failed",
        "gui_event": processed_event,
        "normal_shutdown": window._destroyed,
        "mode": request["mode"],
        "build": window.build.details,
        "console_policy_verified": audit.verified,
        "console_subprocesses": audit.count,
    }
    with Path(request["report"]).open("x", encoding="utf-8") as output:
        json.dump(report, output)
    return 0 if successful else 1
