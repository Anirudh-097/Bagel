"""Transactions screen placeholder."""

from textual.app import ComposeResult

from screens.base import BaseScreen
from widgets.placeholder_panel import PlaceholderPanel


class TransactionsScreen(BaseScreen):
    SCREEN_ID = "transactions"
    SCREEN_TITLE = "Transactions"

    def compose_content(self) -> ComposeResult:
        yield PlaceholderPanel(
            title="Transactions",
            description="Income, expenses and transfers will be recorded and reviewed here.",
            hint="Entry forms, history and filters are planned for later.",
        )
