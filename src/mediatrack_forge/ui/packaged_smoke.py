"""Explicit internal frozen-only harness; not a public media-writing command line."""

import json
import os
import sys
from pathlib import Path
from typing import Any


def internal_main(arguments: list[str]) -> int:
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
                {"status": "failed", "failure": "GUI_HARNESS", "error_type": type(error).__name__}
            ),
            encoding="utf-8",
        )
        return 1


def run_smoke(request_path: str) -> int:
    from mediatrack_forge.ui.window import DesktopWindow
    from mediatrack_forge.ui.wizard import Step

    request = json.loads(Path(request_path).read_text(encoding="utf-8"))
    if request.get("mode") not in ("startup", "operation", "compatibility"):
        return 2
    window = DesktopWindow()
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
    window.root.after(100, tick)
    window.root.mainloop()
    report = {
        "status": "ok" if successful else "failed",
        "gui_event": processed_event,
        "normal_shutdown": window._destroyed,
        "mode": request["mode"],
    }
    with Path(request["report"]).open("x", encoding="utf-8") as output:
        json.dump(report, output)
    return 0 if successful else 1
