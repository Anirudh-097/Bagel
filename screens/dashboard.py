"""Dashboard screen placeholder."""

from textual.app import ComposeResult

from screens.base import BaseScreen
from widgets.placeholder_panel import PlaceholderPanel


class DashboardScreen(BaseScreen):
    SCREEN_ID = "dashboard"
    SCREEN_TITLE = "Dashboard"

    def compose_content(self) -> ComposeResult:
        yield PlaceholderPanel(
            title="Dashboard",
            description="Monthly income, spending and balance summaries will appear here.",
            hint="Charts, budget progress and recent transactions are planned for later.",
        )
