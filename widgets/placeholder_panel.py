"""Reusable placeholder panel for screens awaiting implementation."""

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.widgets import Static


class PlaceholderPanel(Vertical):
    """A consistent panel showing a screen title and short description."""

    def __init__(self, title: str, description: str, hint: str = "") -> None:
        super().__init__(classes="panel placeholder-panel")
        self._title = title
        self._description = description
        self._hint = hint

    def compose(self) -> ComposeResult:
        yield Static(self._title, classes="panel-title")
        yield Static(self._description, classes="panel-description")
        if self._hint:
            yield Static(self._hint, classes="panel-hint")
