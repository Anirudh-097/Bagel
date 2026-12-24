"""Categories screen placeholder."""

from textual.app import ComposeResult
from textual.widgets import Static

from screens.base import BaseScreen


class CategoriesScreen(BaseScreen):
    SCREEN_ID = "categories"
    SCREEN_TITLE = "Categories"

    def compose_content(self) -> ComposeResult:
        yield Static("Categories", classes="screen-heading")
