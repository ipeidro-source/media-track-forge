"""Desktop entry point; GUI dependencies are imported only when launching it."""

import sys


def main() -> int:
    """Start the desktop application, or the internal check of a packaged build."""
    if len(sys.argv) > 1:
        from mediatrack_forge.ui.packaged_smoke import internal_main

        return internal_main(sys.argv[1:])
    try:
        from mediatrack_forge.ui.window import DesktopWindow

        window = DesktopWindow()
        window.controller.check_startup_tools()
        window._refresh()
        window.root.mainloop()
        return 0
    except ImportError:
        print(
            "Desktop dependencies are unavailable. Install the project requirements.",
            file=sys.stderr,
        )
        return 1
    except Exception:
        print(
            "The desktop could not start. Check the native Tk installation and display.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
