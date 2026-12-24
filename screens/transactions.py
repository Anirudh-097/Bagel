"""Transactions screen placeholder."""

from textual.app import ComposeResult
from textual.widgets import Static

from screens.base import BaseScreen


class TransactionsScreen(BaseScreen):
    SCREEN_ID = "transactions"
    SCREEN_TITLE = "Transactions"

    def compose_content(self) -> ComposeResult:
        yield Static("Transactions", classes="screen-heading")
