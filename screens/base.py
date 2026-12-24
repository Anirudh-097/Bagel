"""Shared base screen for Bagel's primary views."""

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.screen import Screen
from textual.widgets import Button, Footer

from widgets.header import BagelHeader
from widgets.navigation import NavigationBar


class BaseScreen(Screen):
    """Screen shell with header, primary navigation, content area and footer."""

    SCREEN_ID: str = ""
    SCREEN_TITLE: str = ""

    def compose(self) -> ComposeResult:
        yield BagelHeader()
        yield NavigationBar(active=self.SCREEN_ID, id="primary-navigation")
        with Vertical(id="screen-content"):
            yield from self.compose_content()
        yield Footer()

    def compose_content(self) -> ComposeResult:
        """Yield the screen-specific content."""
        yield from ()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id or ""
        if button_id.startswith("nav-"):
            event.stop()
            self.app.show_screen(button_id.removeprefix("nav-"))
