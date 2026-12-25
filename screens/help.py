"""Keyboard shortcut help screen."""

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.widgets import Static

from screens.base import BaseScreen
from widgets.navigation import NAV_ITEMS

SHORTCUTS: tuple[tuple[str, str], ...] = (
    *((item.shortcut, f"Open {item.label}") for item in NAV_ITEMS),
    ("A", "Add transaction, category or budget (Transactions / Categories / Budgets)"),
    ("E", "Edit selected transaction, category or budget"),
    ("D", "Delete selected transaction, category or budget"),
    ("S / X", "Set or edit / clear the savings target on the Budgets screen"),
    ("P / N", "Previous / next month on the Dashboard and Budgets screens"),
    ("?", "Open or close this help view"),
    ("Esc", "Close this help view"),
    ("q", "Quit Bagel"),
)


class HelpScreen(BaseScreen):
    SCREEN_ID = "help"
    SCREEN_TITLE = "Help"

    BINDINGS = [
        Binding("escape", "close_help", "Close help"),
        Binding("question_mark", "close_help", "Close help", key_display="?"),
    ]

    def compose_content(self) -> ComposeResult:
        shortcut_lines = "\n".join(
            f"[bold]{key:<4}[/bold] {description}"
            for key, description in SHORTCUTS
        )
        with Vertical(classes="panel help-panel"):
            yield Static("Keyboard shortcuts", classes="panel-title")
            yield Static(
                "Use these keys to move around Bagel.",
                classes="panel-description",
            )
            yield Static(shortcut_lines, classes="shortcut-list")
            yield Static(
                "Press Esc or ? to close this help view.",
                classes="panel-hint",
            )

    def action_close_help(self) -> None:
        self.app.action_dismiss_help()
