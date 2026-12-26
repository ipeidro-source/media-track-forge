"""Shared grouped table presentation; selection and ordering intent stay in the controller."""

from tkinter import ttk
from typing import Any

COLUMNS = (
    "state",
    "index",
    "kind",
    "codec",
    "language",
    "title",
    "default",
    "forced",
    "order",
    "source",
)
HEADINGS = (
    "Included",
    "Original index",
    "Kind",
    "Codec",
    "Language",
    "Title",
    "Default",
    "Forced",
    "Order",
    "Source",
)


def sort_grouped(table: ttk.Treeview, column: str) -> None:
    """Sort the rows of a column inside each track group."""
    for group in table.get_children():
        rows = sorted(table.get_children(group), key=lambda row: table.set(row, column).casefold())
        for position, row in enumerate(rows):
            table.move(row, group, position)


def build_track_table(parent: Any) -> tuple[ttk.Frame, ttk.Treeview]:
    """Create the track table and the frame that contains it."""
    frame = ttk.Frame(parent)
    frame.columnconfigure(0, weight=1)
    frame.rowconfigure(0, weight=1)
    table = ttk.Treeview(
        frame, columns=COLUMNS, show="tree headings", selectmode="browse", height=9
    )
    table.heading("#0", text="Track group")
    table.column("#0", width=100, minwidth=80, stretch=False)
    table.tag_configure("changed", font=("Segoe UI", 9, "bold"))
    for column, heading in zip(COLUMNS, HEADINGS, strict=True):

        def sort(c: str = column) -> None:
            sort_grouped(table, c)

        table.heading(column, text=heading, command=sort)
        table.column(column, width=200 if column == "source" else 100, minwidth=60, stretch=False)
    table.grid(row=0, column=0, sticky="nsew")
    vertical = ttk.Scrollbar(frame, orient="vertical", command=table.yview)
    vertical.grid(row=0, column=1, sticky="ns")
    horizontal = ttk.Scrollbar(frame, orient="horizontal", command=table.xview)
    horizontal.grid(row=1, column=0, sticky="ew")
    table.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    return frame, table
