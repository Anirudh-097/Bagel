"""Budgets screen placeholder."""

from textual.app import ComposeResult

from screens.base import BaseScreen
from widgets.placeholder_panel import PlaceholderPanel


class BudgetsScreen(BaseScreen):
    SCREEN_ID = "budgets"
    SCREEN_TITLE = "Budgets"

    def compose_content(self) -> ComposeResult:
        yield PlaceholderPanel(
            title="Budgets",
            description="Monthly category budgets and savings targets will be tracked here.",
            hint="Budget progress and overspending warnings are planned for later.",
        )
