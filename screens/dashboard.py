"""Dashboard screen placeholder."""

from textual.app import ComposeResult
from textual.widgets import Static

from screens.base import BaseScreen


class DashboardScreen(BaseScreen):
    SCREEN_ID = "dashboard"
    SCREEN_TITLE = "Dashboard"

    def compose_content(self) -> ComposeResult:
        yield Static("Dashboard", classes="screen-heading")
