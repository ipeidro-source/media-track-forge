"""Per-source encoding decision with bounded worker-backed preview."""

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

import customtkinter as ctk

from mediatrack_forge.domain.subtitle_import import ENCODINGS
from mediatrack_forge.ui.presentation_model import DesktopController


class EncodingDialog:
    """Dialog to preview and choose the encoding of an SRT file."""

    def __init__(
        self, parent: tk.Tk, controller: DesktopController, closed: Callable[[], None]
    ) -> None:
        self.controller = controller
        self._closed = closed
        self.window = ctk.CTkToplevel(parent)
        self.window.title("Select subtitle encoding")
        self.window.geometry("620x420")
        self.window.transient(parent)
        self.window.grab_set()
        self.window.protocol("WM_DELETE_WINDOW", self.cancel)
        self._cancel = False
        self._destroyed = False
        self._waiting = False
        self.valid = False
        self.encoding = tk.StringVar(master=self.window, value="windows-1252")
        ctk.CTkLabel(
            self.window,
            text=f"Subtitle {(controller.encoding_request or 0) + 1}: "
            "choose its character encoding. Language metadata is separate.",
            wraplength=560,
        ).pack(padx=16, pady=12)
        self.choice = ttk.Combobox(
            self.window,
            textvariable=self.encoding,
            values=ENCODINGS,
            state="readonly",
        )
        self.choice.pack(padx=16, fill="x")
        self.choice.bind("<<ComboboxSelected>>", lambda event: self.preview())
        self.preview_box = ctk.CTkTextbox(self.window, height=210, wrap="word")
        self.preview_box.pack(padx=16, pady=12, fill="both", expand=True)
        self.message = tk.StringVar(master=self.window)
        ctk.CTkLabel(self.window, textvariable=self.message, wraplength=560).pack(padx=16)
        buttons = ctk.CTkFrame(self.window, fg_color="transparent")
        buttons.pack(pady=12)
        self.import_button = ctk.CTkButton(buttons, text="Import", command=self.accept)
        self.import_button.pack(side="left", padx=8)
        ctk.CTkButton(buttons, text="Cancel", command=self.cancel).pack(side="left", padx=8)
        self._poll_id: str | None = None
        self.preview()
        self._poll()

    def preview(self) -> None:
        """Request a preview with the selected encoding."""
        if self.controller.worker.busy:
            return
        self.valid = False
        self._waiting = True
        self.import_button.configure(state="disabled")
        self.choice.configure(state="disabled")
        self.message.set("Validating the selected encoding...")
        self.controller.preview_encoding(self.encoding.get())

    def _poll(self) -> None:
        if self._destroyed:
            return
        if self.controller.closed:
            self._finish()
            return
        if not self.controller.worker.busy:
            if self._cancel:
                self.controller.cancel_encoding()
                self._finish()
                return
            if not self._waiting:
                self._poll_id = self.window.after(60, self._poll)
                return
            self._waiting = False
            self.valid = self.controller.error is None and bool(self.controller.subtitle_preview)
            self.choice.configure(state="readonly")
            self.import_button.configure(state="normal" if self.valid else "disabled")
            self.preview_box.configure(state="normal")
            self.preview_box.delete("1.0", "end")
            self.preview_box.insert("1.0", self.controller.subtitle_preview)
            self.preview_box.configure(state="disabled")
            self.message.set(
                "Encoding and SRT structure are valid."
                if self.valid
                else self.controller.error or "The selected encoding is invalid."
            )
        self._poll_id = self.window.after(60, self._poll)

    def accept(self) -> None:
        """Import the file with the previewed encoding and close the dialog."""
        if self.valid and not self.controller.worker.busy:
            self.controller.retry_encoding(self.encoding.get())
            self._finish()

    def cancel(self) -> None:
        """Request the cancellation of the import."""
        self._cancel = True

    def _finish(self) -> None:
        self._destroyed = True
        if self._poll_id is not None:
            self.window.after_cancel(self._poll_id)
        self.window.grab_release()
        self.window.destroy()
        self._closed()
