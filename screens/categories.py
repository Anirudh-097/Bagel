"""Categories screen placeholder."""

from textual.app import ComposeResult

from screens.base import BaseScreen
from widgets.placeholder_panel import PlaceholderPanel


class CategoriesScreen(BaseScreen):
    SCREEN_ID = "categories"
    SCREEN_TITLE = "Categories"

    def compose_content(self) -> ComposeResult:
        yield PlaceholderPanel(
            title="Categories",
            description="The category tree and must / need / want classification will be managed here.",
            hint="Category creation, editing and hierarchy are planned for later.",
        )
