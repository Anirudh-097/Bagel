"""Dashboard screen with monthly navigation and analytics."""

from datetime import date

from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Static

from models import shift_month_key
from screens.base import BaseScreen


class DashboardScreen(BaseScreen):
    """Display monthly summaries, chart placeholders and recent activity."""

    SCREEN_ID = "dashboard"
    SCREEN_TITLE = "Dashboard"

    BINDINGS = [
        Binding("p", "previous_month", "Prev month"),
        Binding("n", "next_month", "Next month"),
    ]

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self._month = date.today().strftime("%Y-%m")

    def compose_content(self) -> ComposeResult:
        with Vertical(classes="panel dashboard-panel"):
            with Horizontal(id="dashboard-toolbar"):
                yield Static(
                    f"Dashboard — {self._month}",
                    id="dashboard-month-label",
                    classes="screen-heading",
                )
                yield Button("‹ Prev (P)", id="dashboard-prev-month", compact=True)
                yield Button("Next (N) ›", id="dashboard-next-month", compact=True)
            yield Static(
                "Summary cards and spending charts will appear here.",
                id="dashboard-placeholder",
                classes="panel-hint",
            )

    def on_mount(self) -> None:
        self._update_month_label()

    def on_screen_resume(self, event: events.ScreenResume) -> None:
        self._update_month_label()

    @property
    def month(self) -> str:
        """Return the calendar month currently displayed."""
        return self._month

    def _update_month_label(self) -> None:
        self.query_one("#dashboard-month-label", Static).update(
            f"Dashboard — {self._month}"
        )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id or ""
        if button_id == "dashboard-prev-month":
            event.stop()
            self.action_previous_month()
        elif button_id == "dashboard-next-month":
            event.stop()
            self.action_next_month()
        else:
            super().on_button_pressed(event)

    def action_previous_month(self) -> None:
        """Show the previous calendar month on the dashboard."""
        self._month = shift_month_key(self._month, -1)
        self._update_month_label()

    def action_next_month(self) -> None:
        """Show the next calendar month on the dashboard."""
        self._month = shift_month_key(self._month, 1)
        self._update_month_label()
