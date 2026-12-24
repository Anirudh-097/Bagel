"""Application entry point for Bagel."""

from textual.app import App, ComposeResult
from textual.widgets import Static


class BagelApp(App[None]):
    """Main Textual application for Bagel."""

    TITLE = "Bagel"

    def compose(self) -> ComposeResult:
        yield Static("Bagel - local-first expense tracker", id="welcome")


def main() -> None:
    """Start the Bagel application."""
    BagelApp().run()


if __name__ == "__main__":
    main()
