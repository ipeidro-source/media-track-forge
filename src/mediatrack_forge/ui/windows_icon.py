"""Process and native window identity for the Windows desktop."""

import ctypes
import sys
import tkinter as tk
from ctypes import wintypes
from pathlib import Path

APP_ID = "MediaTrackForge.Desktop"
ICON = Path(__file__).resolve().parents[1] / "app.ico"


def set_application_id() -> None:
    """Group source and frozen windows under the same ID before creating Tk."""
    if sys.platform == "win32":
        try:
            setter = ctypes.WinDLL("shell32").SetCurrentProcessExplicitAppUserModelID
            setter.argtypes = (wintypes.LPCWSTR,)
            setter.restype = ctypes.c_long
            setter(APP_ID)
        except (AttributeError, OSError):
            pass  # Shell integration is optional at startup.


def set_window_icon(root: tk.Tk) -> None:
    """Set the application icon on Windows; a missing icon does not prevent startup."""
    if sys.platform == "win32":
        try:
            root.iconbitmap(default=str(ICON))  # type: ignore[no-untyped-call]
            # The Tk default alone leaves the root's WM_GETICON handles unset.
            root.iconbitmap(str(ICON))  # type: ignore[no-untyped-call]
        except tk.TclError:
            pass  # Allow startup if the installation is incomplete.


def verify_native_identity(root: tk.Tk) -> None:
    """Check shell identity and both live icon handles in native and frozen tests."""
    if sys.platform != "win32":
        raise RuntimeError("Native identity verification requires Windows.")
    getter = ctypes.WinDLL("shell32").GetCurrentProcessExplicitAppUserModelID
    getter.argtypes = (ctypes.POINTER(wintypes.LPWSTR),)
    getter.restype = ctypes.c_long
    value = wintypes.LPWSTR()
    if getter(ctypes.byref(value)) != 0:
        raise ValueError("Missing application identity.")
    try:
        if value.value != APP_ID:
            raise ValueError("Unexpected application identity.")
    finally:
        free = ctypes.WinDLL("ole32").CoTaskMemFree
        free.argtypes = (ctypes.c_void_p,)
        free.restype = None
        free(value)
    user = ctypes.WinDLL("user32")
    ancestor = user.GetAncestor
    ancestor.argtypes = (wintypes.HWND, wintypes.UINT)
    ancestor.restype = wintypes.HWND
    wrapper = ancestor(root.winfo_id(), 2)  # GA_ROOT, including Tk's native wrapper
    send = user.SendMessageW
    send.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    send.restype = wintypes.HICON
    if not wrapper or not all(send(wrapper, 0x007F, kind, 0) for kind in (0, 1)):  # WM_GETICON
        raise ValueError("Missing native application icons.")
    if not ICON.is_file():
        raise ValueError("Unexpected native icon resource.")
