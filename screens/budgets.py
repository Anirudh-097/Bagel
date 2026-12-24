"""Budgets screen placeholder."""

from textual.app import ComposeResult
from textual.widgets import Static

from screens.base import BaseScreen


class BudgetsScreen(BaseScreen):
    SCREEN_ID = "budgets"
    SCREEN_TITLE = "Budgets"

    def compose_content(self) -> ComposeResult:
        yield Static("Budgets", classes="screen-heading")
