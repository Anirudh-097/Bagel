"""Application entry point for Bagel."""

from textual.app import App, ComposeResult
from textual.widgets import Footer, Header, Static


class BagelApp(App[None]):
    """Main Textual application for Bagel."""

    TITLE = "Bagel"
    SUB_TITLE = "Local-first expense tracker"

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield Static("Bagel - local-first expense tracker", id="welcome")
        yield Footer()


def main() -> None:
    """Start the Bagel application."""
    BagelApp().run()


if __name__ == "__main__":
    main()
